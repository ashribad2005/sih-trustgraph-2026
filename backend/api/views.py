"""Authenticated TrustGraph API views for bank investigation teams."""

from __future__ import annotations

import logging
import os
import tempfile


from django.conf import settings
from django.db import transaction
from django.db.models import Count, Sum
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.parsers import MultiPartParser, FormParser

from .models import Account, FraudCase, GovernmentObservation, Transaction
from .serializers import (
    FraudCaseListSerializer,
    FraudCaseSerializer,
    GovernmentObservationSerializer,
    InvestigatorActionSerializer,
    TransactionIngestSerializer,
)
from .services.ai_service import TrustGraphAIService
from .services.blockchain_service import BlockchainService
from .services.evidence_service import EvidenceService
from .services.government_data_service import DATASET_MANIFEST, import_observations, load_records_from_file, normalize_records

logger = logging.getLogger("trustgraph.views")

ai_service = TrustGraphAIService()
blockchain_service = BlockchainService()
RISK_THRESHOLD = getattr(settings, "RISK_THRESHOLD", 75)


class TransactionIngestView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        data = request.data
        transactions_data = data.get("transactions") if isinstance(data, dict) else None
        if not isinstance(transactions_data, list):
            transactions_data = [data]

        results: list[dict] = []
        errors: list[dict] = []
        for item in transactions_data:
            serializer = TransactionIngestSerializer(data=item)
            if not serializer.is_valid():
                errors.append({"tx_id": item.get("tx_id") if isinstance(item, dict) else None, "error": serializer.errors})
                continue
            try:
                results.append(self._process_transaction(serializer.validated_data))
            except Exception as exc:
                logger.exception("Failed to process transaction %s", item.get("tx_id"))
                errors.append({"tx_id": item.get("tx_id"), "error": str(exc)})

        if errors and not results:
            return Response({"error": {"code": "INVALID_TRANSACTION", "message": "All transactions failed validation", "details": errors}}, status=status.HTTP_400_BAD_REQUEST)
        return Response({"message": f"Successfully ingested {len(results)} transaction(s).", "results": results, "errors": errors}, status=status.HTTP_201_CREATED)

    def _process_transaction(self, valid_data):
        with transaction.atomic():
            if Transaction.objects.filter(tx_id=valid_data["tx_id"]).exists():
                raise ValueError("Transaction ID already exists.")

            sender, _ = Account.objects.get_or_create(account_id=valid_data["sender_account"])
            receiver, _ = Account.objects.get_or_create(account_id=valid_data["receiver_account"])
            txn = Transaction.objects.create(
                tx_id=valid_data["tx_id"],
                sender=sender,
                receiver=receiver,
                amount=valid_data["amount"],
                timestamp=valid_data["timestamp"],
                device_id=valid_data.get("device_id", ""),
                ip_address=valid_data.get("ip_address", "0.0.0.0"),
                channel=valid_data.get("channel", "UPI"),
                location=valid_data.get("location", ""),
                source_dataset=valid_data.get("source_dataset", "manual"),
                source_record_id=valid_data.get("source_record_id", ""),
                status=Transaction.StatusChoices.ALLOWED,
            )

            ai_payload = {
                "tx_id": txn.tx_id,
                "amount": float(txn.amount),
                "sender_account": sender.account_id,
                "receiver_account": receiver.account_id,
                "device_id": txn.device_id,
                "ip_address": txn.ip_address,
                "channel": txn.channel,
                "location": txn.location,
                "timestamp": txn.timestamp.isoformat(),
                "account_age_days": valid_data.get("account_age_days", 365),
            }
            ai_result = ai_service.analyze_transaction(ai_payload)
            risk_score = int(ai_result.get("composite_risk_score", 0))

            if risk_score < RISK_THRESHOLD:
                return {
                    "tx_id": txn.tx_id,
                    "status": txn.status,
                    "risk_score": risk_score,
                    "risk_tier": ai_result.get("risk_tier", "LOW"),
                    "data_source": txn.source_dataset,
                }

            txn.status = Transaction.StatusChoices.SIMULATED_HOLD
            txn.save(update_fields=["status"])
            case = FraudCase.objects.create(
                case_id=FraudCase.generate_case_id(),
                transaction=txn,
                risk_score=risk_score,
                risk_tier=ai_result.get("risk_tier", "HIGH"),
                triggered_rules=ai_result.get("rule_violations", []),
                ai_explanations=ai_result.get("ai_explanations", []),
                graph_payload={
                    **(ai_result.get("graph_data") or {"nodes": [], "edges": []}),
                    "metrics": ai_result.get("graph_metrics", {}),
                    "feature_snapshot": ai_result.get("feature_snapshot", {}),
                    "rule_details": ai_result.get("rule_details", []),
                },
            )

            evidence_dict = blockchain_service.build_evidence_payload(case)
            evidence_hash = EvidenceService.generate_evidence_hash(evidence_dict)
            case.evidence_hash = evidence_hash
            case.evidence_version = 2
            case.save(update_fields=["evidence_hash", "evidence_version"])

            blockchain_result = blockchain_service.anchor_if_high_risk(case)
            result = {
                "tx_id": txn.tx_id,
                "status": txn.status,
                "risk_score": risk_score,
                "risk_tier": ai_result.get("risk_tier"),
                "case_id": case.case_id,
                "evidence_hash": evidence_hash,
                "rule_violations": ai_result.get("rule_violations", []),
                "ai_explanations": ai_result.get("ai_explanations", []),
                "data_source": txn.source_dataset,
                "anchor_status": case.anchor_status,
            }
            if blockchain_result:
                result["blockchain"] = blockchain_result
            return result


class FraudCaseViewSet(viewsets.ReadOnlyModelViewSet):
    permission_classes = [IsAuthenticated]
    queryset = FraudCase.objects.select_related("transaction__sender", "transaction__receiver").all().order_by("-risk_score", "-created_at")

    def get_serializer_class(self):
        return FraudCaseListSerializer if self.action == "list" else FraudCaseSerializer

    @action(detail=True, methods=["post"], url_path="action")
    def investigator_action(self, request, pk=None):
        case = self.get_object()
        serializer = InvestigatorActionSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        action_type = serializer.validated_data["action"]
        case.status = {
            "DISMISS": FraudCase.StatusChoices.DISMISSED,
            "CONFIRM_FRAUD": FraudCase.StatusChoices.RESOLVED,
            "HOLD": FraudCase.StatusChoices.UNDER_REVIEW,
        }[action_type]
        case.save(update_fields=["status"])
        return Response(FraudCaseSerializer(case).data)

    @action(detail=True, methods=["get"], url_path="verify-integrity")
    def verify_integrity(self, request, pk=None):
        return Response(blockchain_service.verify_integrity(self.get_object()))

    @action(detail=True, methods=["get"], url_path="graph")
    def graph_data(self, request, pk=None):
        case = self.get_object()
        return Response({"case_id": case.case_id, "graph_data": case.graph_payload})


class DashboardMetricsView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        total_vol = Transaction.objects.aggregate(Sum("amount"))["amount__sum"] or 0
        active_cases = FraudCase.objects.filter(status__in=[FraudCase.StatusChoices.OPEN, FraudCase.StatusChoices.UNDER_REVIEW])
        total_screened = Transaction.objects.count()
        anchored_count = FraudCase.objects.exclude(blockchain_tx_hash__isnull=True).exclude(blockchain_tx_hash="").count()
        active_case_rows = list(active_cases.select_related("transaction__sender", "transaction__receiver"))
        accounts_under_watch = {account_id for case in active_case_rows for account_id in (case.transaction.sender_id, case.transaction.receiver_id)}
        shared_devices = Transaction.objects.values("device_id").annotate(sender_count=Count("sender", distinct=True)).filter(device_id__gt="", sender_count__gt=1).count()
        high_centrality_entities = Transaction.objects.values("receiver_id").annotate(incoming_count=Count("tx_id")).filter(incoming_count__gte=3).count()
        cluster_keys = {case.transaction.device_id for case in active_case_rows if case.transaction.device_id}
        observations_count = GovernmentObservation.objects.count()
        latest_observation = GovernmentObservation.objects.order_by("-imported_at").values_list("imported_at", flat=True).first()
        return Response({
            "total_monitored_volume_inr": float(total_vol),
            "total_screened_transactions": total_screened,
            "active_high_risk_cases": active_cases.count(),
            "network_interception_rate": round((anchored_count / total_screened) * 100, 1) if total_screened else 100.0,
            "active_fraud_clusters": len(cluster_keys) or (1 if active_case_rows else 0),
            "accounts_under_watch": len(accounts_under_watch),
            "shared_devices": shared_devices,
            "high_centrality_entities": high_centrality_entities,
            "largest_cluster": f"CLUSTER_{next(iter(sorted(cluster_keys)))}" if cluster_keys else "NO_ACTIVE_CLUSTERS",
            "blockchain_mode": getattr(settings, "BLOCKCHAIN_MODE", "MOCK"),
            "government_observations": observations_count,
            "government_data_last_imported_at": latest_observation.isoformat() if latest_observation else None,
        })


class GovernmentDataImportView(APIView):
    """Staff-only upload path for operator-downloaded official resources."""

    permission_classes = [IsAuthenticated]
    parser_classes = [MultiPartParser, FormParser]

    def post(self, request):
        if not request.user.is_staff:
            return Response({"detail": "Only staff investigators can import official resources."}, status=status.HTTP_403_FORBIDDEN)
        dataset = str(request.data.get("dataset", "")).strip()
        upload = request.FILES.get("file")
        if dataset not in DATASET_MANIFEST or upload is None:
            return Response({"detail": "Provide a supported dataset and a CSV/JSON file."}, status=status.HTTP_400_BAD_REQUEST)
        if upload.size > 5 * 1024 * 1024:
            return Response({"detail": "The official resource upload must be smaller than 5 MB."}, status=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE)
        suffix = ".json" if str(upload.name).lower().endswith(".json") else ".csv"
        temp_path = None
        try:
            with tempfile.NamedTemporaryFile(prefix="trustgraph-gov-", suffix=suffix, delete=False) as handle:
                for chunk in upload.chunks():
                    handle.write(chunk)
                temp_path = handle.name
            records = load_records_from_file(temp_path)
            observations = normalize_records(records, dataset)
            if not observations:
                return Response({"detail": "No supported aggregate observations were found in the uploaded resource."}, status=status.HTTP_422_UNPROCESSABLE_ENTITY)
            result = import_observations(observations)
            return Response({"dataset": dataset, "normalized": len(observations), **result}, status=status.HTTP_201_CREATED)
        except Exception as exc:
            logger.warning("Government resource import rejected: %s", exc)
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        finally:
            if temp_path:
                try:
                    os.unlink(temp_path)
                except OSError:
                    pass


class GovernmentBenchmarkView(APIView):
    """Read-only official benchmark panel for authenticated investigators."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        dataset = request.query_params.get("dataset")
        queryset = GovernmentObservation.objects.all().order_by("dataset_slug", "observation_period", "geography", "category", "metric_name")
        if dataset:
            queryset = queryset.filter(dataset_slug=dataset)
        rows = GovernmentObservationSerializer(queryset[:500], many=True).data
        catalog = [
            {"slug": slug, "title": metadata["title"], "resource_url": metadata["resource_url"], "publisher": metadata["publisher"]}
            for slug, metadata in DATASET_MANIFEST.items()
        ]
        return Response({"catalog": catalog, "observations": rows, "count": len(rows), "note": "Official government resources are aggregate benchmarks and are kept separate from customer-level transaction records."})
