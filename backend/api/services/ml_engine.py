"""Layer-2 anomaly and graph intelligence for TrustGraph.

The engine is designed for an investigator workflow: bounded memory, stable
features, explainable metrics, and a Cytoscape-compatible graph payload. It is
not a substitute for a trained bank-specific model; it is a strong cold-start
baseline that can be calibrated with approved institution data.
"""

from __future__ import annotations

import logging
import math
from collections import deque
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any

import networkx as nx
import numpy as np
from sklearn.ensemble import IsolationForest

logger = logging.getLogger("trustgraph.ml_engine")

MIN_TRAINING_SAMPLES = 40
MAX_TRAINING_SAMPLES = 5000
RETRAIN_EVERY = 250


@dataclass
class MLResult:
    anomaly_score: float
    graph_metrics: dict[str, Any]
    graph_data: dict[str, list]
    feature_snapshot: dict[str, Any]
    graph_risk_score: float


class IsolationForestScorer:
    """Bounded incremental-style Isolation Forest with deterministic cold start."""

    def __init__(self, retrain_every: int = RETRAIN_EVERY) -> None:
        self._model = IsolationForest(
            n_estimators=160,
            contamination=0.03,
            random_state=42,
            n_jobs=-1,
        )
        self._features: deque[list[float]] = deque(maxlen=MAX_TRAINING_SAMPLES)
        self._retrain_every = retrain_every
        self._is_fitted = False
        self._samples_since_train = 0
        self.model_version = "iforest-v2-contamination-0.03"

    def add_and_score(self, features: list[float]) -> float:
        vector = [float(value) for value in features]
        self._features.append(vector)
        self._samples_since_train += 1
        if len(self._features) >= MIN_TRAINING_SAMPLES and (
            not self._is_fitted or self._samples_since_train >= self._retrain_every
        ):
            self._train()
        if not self._is_fitted:
            return self._heuristic_score(vector)
        raw = float(self._model.decision_function(np.asarray([vector]))[0])
        return round(float(np.clip(0.5 - raw, 0.0, 1.0)), 4)

    def _train(self) -> None:
        try:
            self._model.fit(np.asarray(self._features, dtype=float))
            self._is_fitted = True
            self._samples_since_train = 0
            logger.info("[ML] Isolation Forest trained on %d bounded samples", len(self._features))
        except (ValueError, TypeError) as exc:
            logger.warning("[ML] Training skipped: %s", exc)

    @staticmethod
    def _heuristic_score(features: list[float]) -> float:
        """Cold-start baseline from log amount and behavioral features."""
        amount_log, velocity, deviation, fan_in, fan_out, age, new_beneficiary, shared_device, shared_ip = (
            features + [0.0] * 9
        )[:9]
        score = 0.0
        score += min(0.25, max(0.0, (amount_log - math.log1p(10_000)) / 10))
        score += min(0.25, max(0.0, (velocity - 5) / 20))
        score += min(0.15, max(0.0, deviation / 8))
        score += min(0.15, fan_in / 20)
        score += min(0.10, fan_out / 20)
        score += 0.10 if age < 7 else 0.0
        score += 0.10 if new_beneficiary else 0.0
        score += min(0.10, shared_device / 10)
        score += min(0.10, shared_ip / 10)
        return round(min(score, 1.0), 4)


class FraudGraphBuilder:
    """Maintain account, device, IP, and transfer relationships in a bounded graph."""

    def __init__(self) -> None:
        self._graph = nx.MultiDiGraph()
        self._events: deque[dict[str, Any]] = deque(maxlen=5000)
        self._community_cache: dict[str, str] = {}
        self._community_refresh_at = 0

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

    def add_transaction(self, transaction: dict[str, Any]) -> dict[str, Any]:
        sender = str(transaction["sender_account"])
        receiver = str(transaction["receiver_account"])
        amount = float(transaction["amount"])
        timestamp = self._parse_timestamp(transaction.get("timestamp"))
        device_id = str(transaction.get("device_id", "") or "")
        ip_address = str(transaction.get("ip_address", "") or "")

        self._ensure_node(sender, "account")
        self._ensure_node(receiver, "account")
        self._graph.nodes[sender]["tx_count"] += 1
        self._graph.nodes[sender]["total_amount"] += amount
        self._graph.nodes[receiver]["received_count"] += 1
        self._graph.nodes[receiver]["received_amount"] += amount

        transfer_id = str(transaction.get("tx_id", f"edge-{len(self._events)}"))
        self._graph.add_edge(
            sender,
            receiver,
            key=transfer_id,
            id=transfer_id,
            type="TRANSFER",
            label=f"₹{amount:,.0f}",
            amount=amount,
            timestamp=timestamp.isoformat(),
            is_flagged=False,
        )
        if device_id:
            device_node = self._ensure_node(device_id, "device")
            self._graph.add_edge(sender, device_node, key=f"device-{transfer_id}", type="SHARED_DEVICE", label="DEVICE", is_flagged=False)
        if ip_address and ip_address != "0.0.0.0":
            ip_node = self._ensure_node(ip_address, "ip")
            self._graph.add_edge(sender, ip_node, key=f"ip-{transfer_id}", type="SHARED_IP", label="IP", is_flagged=False)

        event = {
            "timestamp": timestamp,
            "sender": sender,
            "receiver": receiver,
            "amount": amount,
            "device_id": device_id,
            "ip_address": ip_address,
        }
        self._events.append(event)
        self._community_cache = {}
        return self._behavioral_features(event)

    def _ensure_node(self, node_id: str, node_type: str) -> str:
        if not self._graph.has_node(node_id):
            self._graph.add_node(
                node_id,
                type=node_type,
                status="normal",
                tx_count=0,
                total_amount=0.0,
                received_count=0,
                received_amount=0.0,
            )
        return node_id

    def _behavioral_features(self, current: dict[str, Any]) -> dict[str, Any]:
        now = current["timestamp"]
        sender = current["sender"]
        receiver = current["receiver"]
        ten_minutes = now - timedelta(minutes=10)
        fifteen_minutes = now - timedelta(minutes=15)
        hour = now - timedelta(hours=1)
        sender_recent = [row for row in self._events if row["sender"] == sender and row["timestamp"] >= ten_minutes]
        receiver_recent = [row for row in self._events if row["receiver"] == receiver and row["timestamp"] >= fifteen_minutes]
        prior_sender_amounts = [row["amount"] for row in self._events if row["sender"] == sender and row is not current][-100:]
        incoming = sum(row["amount"] for row in receiver_recent if row["receiver"] == receiver)
        outgoing = sum(row["amount"] for row in self._events if row["sender"] == receiver and row["timestamp"] >= fifteen_minutes)
        device_accounts = {
            row["sender"] for row in self._events
            if current["device_id"] and row["device_id"] == current["device_id"] and row["timestamp"] >= hour
        }
        ip_accounts = {
            row["sender"] for row in self._events
            if current["ip_address"] and row["ip_address"] == current["ip_address"] and row["timestamp"] >= hour
        }
        if prior_sender_amounts:
            mean = float(np.mean(prior_sender_amounts))
            std = float(np.std(prior_sender_amounts)) or 1.0
            deviation = abs(current["amount"] - mean) / std
        else:
            deviation = 0.0
        return {
            "velocity_10m": len(sender_recent),
            "amount_deviation_score": round(min(deviation, 20.0), 4),
            "fan_in_15m": len({row["sender"] for row in receiver_recent}),
            "fan_out_15m": len({row["receiver"] for row in self._events if row["sender"] == sender and row["timestamp"] >= fifteen_minutes}),
            "fan_in_out_ratio": round(incoming / outgoing, 4) if outgoing else round(incoming, 4),
            "new_beneficiary_flag": int(not any(row["receiver"] == receiver and row["timestamp"] < now - timedelta(days=30) for row in self._events if row["sender"] == sender)),
            "shared_device_accounts": len(device_accounts),
            "shared_ip_accounts": len(ip_accounts),
        }

    def get_metrics(self, account_id: str) -> dict[str, Any]:
        if not self._graph.has_node(account_id):
            return self._empty_metrics()
        n = max(self._graph.number_of_nodes() - 1, 1)
        in_degree = self._graph.in_degree(account_id) / n
        out_degree = self._graph.out_degree(account_id) / n
        neighborhood = self._get_neighborhood_subgraph(account_id, radius=2)
        try:
            betweenness = nx.betweenness_centrality(neighborhood).get(account_id, 0.0)
        except (nx.NetworkXError, ValueError):
            betweenness = 0.0
        cluster = self._detect_community(account_id)
        shared_devices = [node for node, data in self._graph.nodes(data=True) if data.get("type") == "device" and self._graph.has_edge(account_id, node)]
        shared_ips = [node for node, data in self._graph.nodes(data=True) if data.get("type") == "ip" and self._graph.has_edge(account_id, node)]
        graph_risk = min(1.0, 0.35 * in_degree + 0.25 * out_degree + 0.25 * betweenness + 0.10 * min(len(shared_devices) / 3, 1) + 0.05 * min(len(shared_ips) / 3, 1))
        return {
            "in_degree_centrality": round(in_degree, 4),
            "out_degree_centrality": round(out_degree, 4),
            "betweenness_centrality": round(betweenness, 4),
            "community_cluster_id": cluster,
            "shared_device_count": len(shared_devices),
            "shared_ip_count": len(shared_ips),
            "graph_risk_score": round(graph_risk, 4),
        }

    @staticmethod
    def _empty_metrics() -> dict[str, Any]:
        return {
            "in_degree_centrality": 0.0,
            "out_degree_centrality": 0.0,
            "betweenness_centrality": 0.0,
            "community_cluster_id": None,
            "shared_device_count": 0,
            "shared_ip_count": 0,
            "graph_risk_score": 0.0,
        }

    def get_subgraph_data(self, account_id: str, radius: int = 2, risk_score: int = 0) -> dict[str, list]:
        subgraph = self._get_neighborhood_subgraph(account_id, radius)
        nodes: list[dict[str, Any]] = []
        for node_id, data in subgraph.nodes(data=True):
            node_type = data.get("type", "account")
            degree = subgraph.degree(node_id)
            node_risk = risk_score if node_id == account_id else min(100, degree * 12)
            status = "critical" if node_risk >= 90 else "flagged" if node_risk >= 75 else "suspicious" if node_risk >= 40 else "normal"
            label = node_id if len(str(node_id)) <= 18 else f"{str(node_id)[:7]}…{str(node_id)[-7:]}"
            nodes.append({
                "id": str(node_id),
                "label": label,
                "type": node_type,
                "status": status,
                "metadata": {
                    "risk_score": node_risk,
                    "tx_count": data.get("tx_count", 0),
                    "total_amount": round(data.get("total_amount", 0.0), 2),
                    "received_count": data.get("received_count", 0),
                    "shared_device": node_type == "device",
                    "shared_ip": node_type == "ip",
                },
            })
        edges: list[dict[str, Any]] = []
        for source, target, key, edge_data in subgraph.edges(keys=True, data=True):
            edge_type = edge_data.get("type", "TRANSFER")
            amount = edge_data.get("amount")
            edges.append({
                "id": str(edge_data.get("id", key)),
                "source": str(source),
                "target": str(target),
                "label": edge_data.get("label", f"₹{amount:,.0f}" if amount else edge_type),
                "type": edge_type,
                "metadata": {
                    "amount": amount,
                    "timestamp": edge_data.get("timestamp"),
                    "is_flagged": edge_data.get("is_flagged", False),
                },
            })
        return {"nodes": nodes, "edges": edges}

    def _get_neighborhood_subgraph(self, account_id: str, radius: int) -> nx.MultiDiGraph:
        if not self._graph.has_node(account_id):
            return nx.MultiDiGraph()
        neighborhood = nx.ego_graph(self._graph.to_undirected(), account_id, radius=radius)
        return self._graph.subgraph(neighborhood.nodes()).copy()

    def _detect_community(self, account_id: str) -> str | None:
        if account_id in self._community_cache:
            return self._community_cache[account_id]
        try:
            communities = nx.community.greedy_modularity_communities(self._graph.to_undirected())
            for index, community in enumerate(communities):
                cluster = f"CLUSTER_{index:03d}"
                for node_id in community:
                    self._community_cache[str(node_id)] = cluster
            return self._community_cache.get(account_id)
        except (nx.NetworkXError, ValueError):
            return None


class MLEngine:
    """Unify behavior features, anomaly scoring, and graph-derived risk."""

    def __init__(self) -> None:
        self.scorer = IsolationForestScorer()
        self.graph_builder = FraudGraphBuilder()

    def analyze(self, transaction: dict[str, Any]) -> MLResult:
        behavior = self.graph_builder.add_transaction(transaction)
        sender = str(transaction["sender_account"])
        amount = float(transaction["amount"])
        account_age = int(transaction.get("account_age_days", 365))
        feature_values = [
            math.log1p(amount),
            behavior["velocity_10m"],
            behavior["amount_deviation_score"],
            behavior["fan_in_15m"],
            behavior["fan_out_15m"],
            account_age,
            behavior["new_beneficiary_flag"],
            behavior["shared_device_accounts"],
            behavior["shared_ip_accounts"],
        ]
        anomaly_score = self.scorer.add_and_score(feature_values)
        graph_metrics = self.graph_builder.get_metrics(sender)
        graph_risk = float(graph_metrics.get("graph_risk_score", 0.0))
        graph_data = self.graph_builder.get_subgraph_data(sender, radius=2)
        return MLResult(
            anomaly_score=round(anomaly_score, 4),
            graph_metrics=graph_metrics,
            graph_data=graph_data,
            feature_snapshot={
                "model_version": self.scorer.model_version,
                "features": {
                    "amount_log1p": round(feature_values[0], 4),
                    **behavior,
                    "account_age_days": account_age,
                },
            },
            graph_risk_score=round(graph_risk, 4),
        )
