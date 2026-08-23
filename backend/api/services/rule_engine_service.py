"""Layer-1 deterministic fraud rules for banking investigation workflows.

The rule engine is intentionally explainable and bounded. It keeps short rolling
windows in memory for the current worker; a production multi-worker deployment
should move these windows to a shared stream/state store.
"""

from __future__ import annotations

import logging
from collections import defaultdict, deque
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any

logger = logging.getLogger("trustgraph.rule_engine")

VELOCITY_WINDOW_MINUTES = 5
VELOCITY_THRESHOLD = 8
OUTFLOW_WINDOW_MINUTES = 10
OUTFLOW_RATIO_THRESHOLD = 0.90
NEW_ACCOUNT_DAYS = 7
HIGH_AMOUNT_THRESHOLD = 100_000
STRUCTURING_WINDOW_MINUTES = 10
STRUCTURING_MIN_TRANSACTIONS = 3
STRUCTURING_MIN_AMOUNT = 9_000
STRUCTURING_MAX_AMOUNT = 9_999.99
SHARED_DEVICE_WINDOW_MINUTES = 60
SHARED_DEVICE_THRESHOLD = 2
SHARED_IP_WINDOW_MINUTES = 60
SHARED_IP_THRESHOLD = 3

RULE_SCORES = {
    "RULE_01_VELOCITY_BURST": 35,
    "RULE_02_MULE_FUNNEL": 45,
    "RULE_03_NEW_ACCOUNT_HIGH_VALUE": 30,
    "RULE_04_STRUCTURING": 25,
    "RULE_05_SHARED_DEVICE_BURST": 25,
    "RULE_06_SHARED_IP_BURST": 20,
}


@dataclass
class RuleViolation:
    rule_id: str
    reason: str
    score: int
    details: dict[str, Any] = field(default_factory=dict)


@dataclass
class RuleResult:
    violations: list[str]
    rule_risk_score: int
    details: list[dict[str, Any]]

    @property
    def has_violations(self) -> bool:
        return bool(self.violations)


class RuleEngineService:
    """Evaluate streaming transactions with auditable rolling-window rules."""

    def __init__(self) -> None:
        self._sender_history: dict[str, deque[tuple[datetime, float, str]]] = defaultdict(
            lambda: deque(maxlen=500)
        )
        self._receiver_history: dict[str, deque[tuple[datetime, float, str]]] = defaultdict(
            lambda: deque(maxlen=500)
        )
        self._device_history: dict[str, deque[tuple[datetime, str]]] = defaultdict(
            lambda: deque(maxlen=500)
        )
        self._ip_history: dict[str, deque[tuple[datetime, str]]] = defaultdict(
            lambda: deque(maxlen=500)
        )

    def evaluate(self, transaction: dict[str, Any]) -> RuleResult:
        sender = str(transaction["sender_account"])
        receiver = str(transaction["receiver_account"])
        amount = float(transaction["amount"])
        timestamp = self._parse_timestamp(transaction["timestamp"])
        account_age_days = int(transaction.get("account_age_days", 365))
        device_id = str(transaction.get("device_id", "") or "")
        ip_address = str(transaction.get("ip_address", "") or "")

        self._sender_history[sender].append((timestamp, amount, receiver))
        self._receiver_history[receiver].append((timestamp, amount, sender))
        if device_id:
            self._device_history[device_id].append((timestamp, sender))
        if ip_address and ip_address != "0.0.0.0":
            self._ip_history[ip_address].append((timestamp, sender))

        violations: list[RuleViolation] = []
        for violation in (
            self._check_velocity(sender, timestamp),
            self._check_mule_outflow(sender, amount, timestamp),
            self._check_new_account(amount, account_age_days),
            self._check_structuring(sender, timestamp),
            self._check_shared_device(device_id, sender, timestamp),
            self._check_shared_ip(ip_address, sender, timestamp),
        ):
            if violation:
                violations.append(violation)

        total_score = min(sum(item.score for item in violations), 100)
        for violation in violations:
            logger.info("[RULE] %s — %s", violation.rule_id, violation.reason)
        return RuleResult(
            violations=[item.rule_id for item in violations],
            rule_risk_score=total_score,
            details=[
                {"rule_id": item.rule_id, "reason": item.reason, "score": item.score, **item.details}
                for item in violations
            ],
        )

    def _check_velocity(self, sender: str, timestamp: datetime) -> RuleViolation | None:
        start = timestamp - timedelta(minutes=VELOCITY_WINDOW_MINUTES)
        recent = [row for row in self._sender_history[sender] if row[0] >= start]
        if len(recent) <= VELOCITY_THRESHOLD:
            return None
        return RuleViolation(
            "RULE_01_VELOCITY_BURST",
            f"Sender {sender[:20]}… sent {len(recent)} transactions within {VELOCITY_WINDOW_MINUTES} minutes (threshold: {VELOCITY_THRESHOLD})",
            RULE_SCORES["RULE_01_VELOCITY_BURST"],
            {"transaction_count": len(recent), "window_minutes": VELOCITY_WINDOW_MINUTES},
        )

    def _check_mule_outflow(self, sender: str, outflow_amount: float, timestamp: datetime) -> RuleViolation | None:
        start = timestamp - timedelta(minutes=OUTFLOW_WINDOW_MINUTES)
        inflows = [row for row in self._receiver_history.get(sender, ()) if start <= row[0] < timestamp]
        if len(inflows) < 3:
            return None
        total_inflow = sum(row[1] for row in inflows)
        if total_inflow <= 0:
            return None
        outflow_ratio = outflow_amount / total_inflow
        distinct_senders = len({row[2] for row in inflows})
        if outflow_ratio <= OUTFLOW_RATIO_THRESHOLD or distinct_senders < 3:
            return None
        return RuleViolation(
            "RULE_02_MULE_FUNNEL",
            f"Mule pattern: {distinct_senders} incoming transfers (₹{total_inflow:,.2f}) followed by outflow of ₹{outflow_amount:,.2f} ({outflow_ratio:.1%}) within {OUTFLOW_WINDOW_MINUTES} minutes",
            RULE_SCORES["RULE_02_MULE_FUNNEL"],
            {
                "inflow_total": round(total_inflow, 2),
                "outflow_amount": round(outflow_amount, 2),
                "outflow_ratio": round(outflow_ratio, 4),
                "distinct_senders": distinct_senders,
                "inflow_count": len(inflows),
            },
        )

    def _check_new_account(self, amount: float, account_age_days: int) -> RuleViolation | None:
        if amount <= HIGH_AMOUNT_THRESHOLD or account_age_days >= NEW_ACCOUNT_DAYS:
            return None
        return RuleViolation(
            "RULE_03_NEW_ACCOUNT_HIGH_VALUE",
            f"High-value transaction (₹{amount:,.2f}) from an account less than {NEW_ACCOUNT_DAYS} days old (age: {account_age_days}d)",
            RULE_SCORES["RULE_03_NEW_ACCOUNT_HIGH_VALUE"],
            {"amount": amount, "account_age_days": account_age_days, "threshold": HIGH_AMOUNT_THRESHOLD},
        )

    def _check_structuring(self, sender: str, timestamp: datetime) -> RuleViolation | None:
        start = timestamp - timedelta(minutes=STRUCTURING_WINDOW_MINUTES)
        recent = [
            row for row in self._sender_history[sender]
            if start <= row[0] <= timestamp and STRUCTURING_MIN_AMOUNT <= row[1] <= STRUCTURING_MAX_AMOUNT
        ]
        if len(recent) < STRUCTURING_MIN_TRANSACTIONS:
            return None
        return RuleViolation(
            "RULE_04_STRUCTURING",
            f"{len(recent)} transactions just below the ₹10,000 reporting band were observed from the same sender within {STRUCTURING_WINDOW_MINUTES} minutes",
            RULE_SCORES["RULE_04_STRUCTURING"],
            {"transaction_count": len(recent), "window_minutes": STRUCTURING_WINDOW_MINUTES, "amount_band": "₹9,000–₹9,999.99"},
        )

    def _check_shared_device(self, device_id: str, sender: str, timestamp: datetime) -> RuleViolation | None:
        if not device_id:
            return None
        start = timestamp - timedelta(minutes=SHARED_DEVICE_WINDOW_MINUTES)
        accounts = {account for ts, account in self._device_history[device_id] if ts >= start}
        if len(accounts) <= SHARED_DEVICE_THRESHOLD:
            return None
        return RuleViolation(
            "RULE_05_SHARED_DEVICE_BURST",
            f"Device {device_id[:18]}… was used by {len(accounts)} distinct accounts within {SHARED_DEVICE_WINDOW_MINUTES} minutes",
            RULE_SCORES["RULE_05_SHARED_DEVICE_BURST"],
            {"device_id": device_id, "distinct_accounts": len(accounts), "window_minutes": SHARED_DEVICE_WINDOW_MINUTES},
        )

    def _check_shared_ip(self, ip_address: str, sender: str, timestamp: datetime) -> RuleViolation | None:
        if not ip_address or ip_address == "0.0.0.0":
            return None
        start = timestamp - timedelta(minutes=SHARED_IP_WINDOW_MINUTES)
        accounts = {account for ts, account in self._ip_history[ip_address] if ts >= start}
        if len(accounts) <= SHARED_IP_THRESHOLD:
            return None
        return RuleViolation(
            "RULE_06_SHARED_IP_BURST",
            f"IP address {ip_address} was associated with {len(accounts)} distinct accounts within {SHARED_IP_WINDOW_MINUTES} minutes",
            RULE_SCORES["RULE_06_SHARED_IP_BURST"],
            {"ip_address": ip_address, "distinct_accounts": len(accounts), "window_minutes": SHARED_IP_WINDOW_MINUTES},
        )

    @staticmethod
    def _parse_timestamp(value: Any) -> datetime:
        if isinstance(value, datetime):
            parsed = value
        else:
            text = str(value).strip()
            if text.endswith("Z"):
                text = text[:-1] + "+00:00"
            parsed = datetime.fromisoformat(text)
        return parsed.replace(tzinfo=timezone.utc) if parsed.tzinfo is None else parsed
