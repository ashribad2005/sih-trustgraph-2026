"""Django-aware blockchain evidence adapter.

The adapter is deliberately lazy: no RPC client is created while Django imports
URLs. Evidence is canonicalized without raw account/device/IP identifiers, and
anchors are reused when a case has already been recorded.
"""

from __future__ import annotations

import hashlib
import logging
import os
import sys
import threading
from typing import TYPE_CHECKING, Any

from django.conf import settings
from django.utils import timezone

from .evidence_service import EvidenceService

logger = logging.getLogger("trustgraph.blockchain_service")
_backend_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if _backend_dir not in sys.path:
    sys.path.insert(0, _backend_dir)

if TYPE_CHECKING:
    from audit_service import AnchorResult, AuditService, VerifyResult


def _stable_ref(value: Any, namespace: str) -> str:
    """Create a non-reversible, stable reference for an evidence snapshot."""
    normalized = str(value or "").strip().lower()
    if not normalized:
        return ""
    return hashlib.sha256(f"trustgraph:{namespace}:{normalized}".encode("utf-8")).hexdigest()


def _build_case_data(case) -> dict[str, Any]:
    """Build the v2 PII-minimized evidence snapshot used for new anchors."""
    transaction = case.transaction
    graph_payload = case.graph_payload or {}
    return {
        "evidence_version": 2,
        "case_id": case.case_id,
        "tx_id": transaction.tx_id,
        "sender_ref": _stable_ref(transaction.sender.account_id, "account"),
        "receiver_ref": _stable_ref(transaction.receiver.account_id, "account"),
        "device_ref": _stable_ref(transaction.device_id, "device") if transaction.device_id else "",
        "amount": f"{float(transaction.amount):.2f}",
        "channel": transaction.channel,
        "risk_score": case.risk_score,
        "risk_tier": case.risk_tier,
        "rules": case.triggered_rules,
        "rule_details": graph_payload.get("rule_details", []),
        "graph_metrics": graph_payload.get("metrics", {}),
        "model_version": (graph_payload.get("feature_snapshot") or {}).get("model_version", "unknown"),
    }


def _build_legacy_case_data(case) -> dict[str, Any]:
    """Compatibility payload for hashes created before evidence version 2."""
    transaction = case.transaction
    return {
        "case_id": case.case_id,
        "tx_id": transaction.tx_id,
        "sender": transaction.sender.account_id,
        "receiver": transaction.receiver.account_id,
        "amount": f"{float(transaction.amount):.2f}",
        "risk_score": case.risk_score,
        "rules": case.triggered_rules,
    }


class BlockchainService:
    def __init__(self) -> None:
        self._audit_service: "AuditService | None" = None
        self._audit_service_lock = threading.Lock()
        self._risk_threshold = int(getattr(settings, "RISK_THRESHOLD", 75))

    def build_evidence_payload(self, case) -> dict[str, Any]:
        return _build_case_data(case)

    def _get_audit_service(self) -> "AuditService":
        if self._audit_service is None:
            with self._audit_service_lock:
                if self._audit_service is None:
                    from audit_service import AuditService
                    self._audit_service = AuditService()
                    logger.info(
                        "[BlockchainService] Initialized mode=%s threshold=%d",
                        "MOCK" if self._audit_service._mock_mode else "LIVE",
                        self._risk_threshold,
                    )
        return self._audit_service

    def anchor_if_high_risk(self, case) -> dict[str, Any] | None:
        if case.risk_score < self._risk_threshold:
            return None
        if case.blockchain_tx_hash and case.anchor_status in {"MOCK_VERIFIED", "LIVE_ANCHORED"}:
            return {
                "anchored": True,
                "cached": True,
                "tx_hash": case.blockchain_tx_hash,
                "evidence_hash": case.evidence_hash,
                "anchor_status": case.anchor_status,
            }

        case.anchor_attempts = (case.anchor_attempts or 0) + 1
        case.anchor_status = "PENDING"
        case.save(update_fields=["anchor_attempts", "anchor_status"])
        action = {
            "CRITICAL": "SIMULATED_HOLD_AND_INVESTIGATE",
            "HIGH": "FLAG_FOR_REVIEW",
            "MEDIUM": "MONITOR",
            "LOW": "ALLOW",
        }.get(case.risk_tier, "FLAG_FOR_REVIEW")
        try:
            audit_service = self._get_audit_service()
            result: AnchorResult = audit_service.anchor_case_on_chain(
                case_id=case.case_id,
                case_data=_build_case_data(case),
                risk_score=case.risk_score,
                action=action,
            )
            mode = "LIVE_ANCHORED" if getattr(settings, "BLOCKCHAIN_MODE", "MOCK") == "LIVE" else "MOCK_VERIFIED"
            case.blockchain_tx_hash = result.tx_hash
            case.anchor_status = mode
            case.anchored_at = timezone.now()
            case.save(update_fields=["blockchain_tx_hash", "anchor_status", "anchored_at"])
            return {
                "anchored": True,
                "cached": False,
                "tx_hash": result.tx_hash,
                "evidence_hash": result.evidence_hash,
                "explorer_url": result.explorer_url,
                "block_number": result.block_number,
                "anchor_status": mode,
            }
        except Exception as exc:
            case.anchor_status = "FAILED"
            case.save(update_fields=["anchor_status"])
            logger.error("[BlockchainService] Anchor failed for %s: %s", case.case_id, exc)
            return {"anchored": False, "anchor_status": "FAILED", "error": str(exc)}

    def verify_integrity(self, case) -> dict[str, Any]:
        current_payload = _build_case_data(case)
        local_hash = EvidenceService.generate_evidence_hash(current_payload)
        legacy_hash = EvidenceService.generate_evidence_hash(_build_legacy_case_data(case))
        stored_hash = (case.evidence_hash or "").lower()
        local_matches = bool(stored_hash) and stored_hash in {local_hash.lower(), legacy_hash.lower()}
        mock_mode = getattr(settings, "BLOCKCHAIN_MODE", "MOCK") == "MOCK"

        if not case.blockchain_tx_hash or mock_mode:
            if local_matches:
                verdict = "MOCK_VERIFIED" if mock_mode else "LOCAL_VERIFIED"
            else:
                verdict = "TAMPER_DETECTED" if stored_hash else "NOT_ANCHORED"
            return {
                "case_id": case.case_id,
                "is_tampered": verdict == "TAMPER_DETECTED",
                "verdict": verdict,
                "on_chain_hash": None,
                "local_hash": local_hash,
                "legacy_hash_match": stored_hash == legacy_hash.lower() if stored_hash else False,
                "hashes_match": local_matches,
                "on_chain_risk_score": case.risk_score,
                "timestamp": int(case.created_at.timestamp()),
                "logged_by": "mock" if mock_mode else "",
                "verification_available": local_matches,
            }

        try:
            result: VerifyResult = self._get_audit_service().verify_case_integrity(
                case_id=case.case_id,
                local_case_data=current_payload,
            )
            return {
                "case_id": result.case_id,
                "is_tampered": result.verdict == "TAMPER_DETECTED",
                "verdict": result.verdict,
                "on_chain_hash": result.on_chain_hash,
                "local_hash": result.computed_local_hash,
                "hashes_match": result.hashes_match,
                "on_chain_risk_score": result.on_chain_risk_score,
                "timestamp": result.timestamp,
                "logged_by": result.logged_by,
                "verification_available": result.verdict not in {"CASE_NOT_FOUND", "CHAIN_ERROR"},
            }
        except Exception as exc:
            logger.error("[BlockchainService] Verification failed for %s: %s", case.case_id, exc)
            return {
                "case_id": case.case_id,
                "is_tampered": False,
                "verdict": "CHAIN_ERROR",
                "on_chain_hash": None,
                "local_hash": local_hash,
                "hashes_match": False,
                "on_chain_risk_score": 0,
                "timestamp": 0,
                "logged_by": "",
                "verification_available": False,
                "error": str(exc),
            }
