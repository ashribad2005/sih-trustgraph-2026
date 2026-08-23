"""TrustGraph fraud-analysis orchestrator.

The production-facing pipeline combines explainable rules, a bounded Isolation
Forest baseline, and graph-derived risk. Scores are decision support for trained
investigators, not autonomous account closure.
"""

from __future__ import annotations

import logging
from typing import Any

from django.conf import settings

from .ml_engine import MLEngine
from .rule_engine_service import RuleEngineService

logger = logging.getLogger("trustgraph.ai_service")


def _determine_risk_tier(score: int) -> str:
    if score >= 90:
        return "CRITICAL"
    if score >= 75:
        return "HIGH"
    if score >= 50:
        return "MEDIUM"
    return "LOW"


def _determine_action(tier: str) -> str:
    return {
        "CRITICAL": "SIMULATED_HOLD_AND_INVESTIGATE",
        "HIGH": "FLAG_FOR_REVIEW",
        "MEDIUM": "MONITOR",
        "LOW": "ALLOW",
    }.get(tier, "ALLOW")


class TrustGraphAIService:
    """Run the full fraud-analysis pipeline with safe cold-start behavior."""

    def __init__(self) -> None:
        self.is_enabled = getattr(settings, "AI_ENGINE_ENABLED", True)
        if self.is_enabled:
            self._rule_engine = RuleEngineService()
            self._ml_engine = MLEngine()
            logger.info("[AIService] Real engine initialized (rules + ML + graph)")
        else:
            self._rule_engine = None
            self._ml_engine = None
            logger.info("[AIService] Running in deterministic mock mode")

    def analyze_transaction(self, transaction_payload: dict[str, Any]) -> dict[str, Any]:
        return self._real_analysis(transaction_payload) if self.is_enabled else self._mock_analysis(transaction_payload)

    def _real_analysis(self, payload: dict[str, Any]) -> dict[str, Any]:
        tx_id = payload.get("tx_id", "UNKNOWN")
        rule_result = self._rule_engine.evaluate(payload)
        ml_result = self._ml_engine.analyze(payload)

        rule_component = rule_result.rule_risk_score
        ml_component = ml_result.anomaly_score * 100
        graph_component = ml_result.graph_risk_score * 100
        composite = int(round(0.45 * rule_component + 0.30 * ml_component + 0.25 * graph_component))
        if rule_result.has_violations:
            # Preserve high-confidence deterministic signals during model warm-up.
            composite = max(composite, min(100, rule_component + int(ml_component * 0.35)))
        composite = max(0, min(100, composite))

        tier = _determine_risk_tier(composite)
        explanations = [f"[{detail['rule_id']}] {detail['reason']}" for detail in rule_result.details]
        if ml_result.anomaly_score >= 0.70:
            explanations.append(f"Isolation Forest anomaly score is elevated ({ml_result.anomaly_score:.2f}) relative to the bounded transaction baseline.")
        elif ml_result.anomaly_score >= 0.40:
            explanations.append(f"Isolation Forest detected moderate behavioral deviation ({ml_result.anomaly_score:.2f}); review with rule and graph evidence.")
        metrics = ml_result.graph_metrics
        if metrics.get("shared_device_count", 0) > 1:
            explanations.append(f"Sender is connected to {metrics['shared_device_count']} shared device node(s), indicating possible device reuse or laundering.")
        if metrics.get("shared_ip_count", 0) > 1:
            explanations.append(f"Sender is connected to {metrics['shared_ip_count']} shared IP node(s), indicating a possible coordinated cluster.")
        if metrics.get("betweenness_centrality", 0) > 0.20:
            explanations.append(f"Graph betweenness centrality is {metrics['betweenness_centrality']:.2f}; the account may bridge otherwise separate transaction clusters.")

        logger.info("[AIService] %s -> composite=%d tier=%s rules=%s", tx_id, composite, tier, rule_result.violations)
        return {
            "tx_id": tx_id,
            "composite_risk_score": composite,
            "risk_tier": tier,
            "rule_violations": rule_result.violations,
            "rule_details": rule_result.details,
            "ml_anomaly_score": ml_result.anomaly_score,
            "graph_metrics": ml_result.graph_metrics,
            "feature_snapshot": ml_result.feature_snapshot,
            "ai_explanations": explanations,
            "graph_data": ml_result.graph_data,
            "recommended_action": _determine_action(tier),
        }

    def _mock_analysis(self, payload: dict[str, Any]) -> dict[str, Any]:
        amount = float(payload.get("amount", 0))
        tx_id = payload.get("tx_id", "TXN_TEST")
        if amount > 5000:
            return {
                "tx_id": tx_id,
                "composite_risk_score": 93,
                "risk_tier": "CRITICAL",
                "rule_violations": ["RULE_01_VELOCITY_BURST", "RULE_02_MULE_FUNNEL"],
                "rule_details": [],
                "ml_anomaly_score": 0.89,
                "graph_metrics": {
                    "in_degree_centrality": 0.82,
                    "out_degree_centrality": 0.15,
                    "betweenness_centrality": 0.45,
                    "community_cluster_id": "CLUSTER_MULE_04",
                    "shared_device_count": 5,
                    "shared_ip_count": 0,
                    "graph_risk_score": 0.82,
                },
                "feature_snapshot": {"model_version": "mock-v2"},
                "ai_explanations": [
                    "[RULE_01_VELOCITY_BURST] High transaction velocity detected — deterministic mock mode.",
                    "[RULE_02_MULE_FUNNEL] Mule funnel pattern detected — deterministic mock mode.",
                    "ML anomaly score is highly elevated (0.89).",
                    "Sender shares 5 device(s) with previously observed accounts.",
                ],
                "graph_data": {
                    "nodes": [
                        {"id": payload.get("sender_account", "A"), "label": "Sender", "type": "account", "status": "critical"},
                        {"id": payload.get("receiver_account", "B"), "label": "Receiver", "type": "account", "status": "suspicious"},
                    ],
                    "edges": [{"source": payload.get("sender_account", "A"), "target": payload.get("receiver_account", "B"), "label": f"₹{amount:,.0f}", "type": "TRANSFER"}],
                },
                "recommended_action": "SIMULATED_HOLD_AND_INVESTIGATE",
            }
        return {
            "tx_id": tx_id,
            "composite_risk_score": 20,
            "risk_tier": "LOW",
            "rule_violations": [],
            "rule_details": [],
            "ml_anomaly_score": 0.10,
            "graph_metrics": {
                "in_degree_centrality": 0.0,
                "out_degree_centrality": 0.0,
                "betweenness_centrality": 0.0,
                "community_cluster_id": None,
                "shared_device_count": 0,
                "shared_ip_count": 0,
                "graph_risk_score": 0.0,
            },
            "feature_snapshot": {"model_version": "mock-v2"},
            "ai_explanations": [],
            "graph_data": {"nodes": [], "edges": []},
            "recommended_action": "ALLOW",
        }
