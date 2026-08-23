import json
from datetime import datetime, timezone

from django.test import TestCase

from api.models import Account, FraudCase, Transaction
from api.services.blockchain_service import BlockchainService


class BlockchainSafetyTests(TestCase):
    def test_v2_evidence_payload_minimizes_identifiers(self):
        sender = Account.objects.create(account_id="CUSTOMER-PRIVATE-001")
        receiver = Account.objects.create(account_id="MERCHANT-PRIVATE-002")
        transaction = Transaction.objects.create(
            tx_id="TXN-PII-SAFETY-001",
            sender=sender,
            receiver=receiver,
            amount="12345.67",
            timestamp=datetime(2026, 8, 23, tzinfo=timezone.utc),
            device_id="DEVICE-PRIVATE-001",
            ip_address="198.51.100.20",
            channel="UPI",
        )
        case = FraudCase.objects.create(
            case_id="TG-2026-99123",
            transaction=transaction,
            risk_score=88,
            risk_tier="HIGH",
            triggered_rules=["RULE_01_VELOCITY_BURST"],
            graph_payload={"metrics": {"graph_risk_score": 0.8}, "feature_snapshot": {"model_version": "test"}},
        )
        payload = BlockchainService().build_evidence_payload(case)
        serialized = json.dumps(payload)
        self.assertNotIn(sender.account_id, serialized)
        self.assertNotIn(receiver.account_id, serialized)
        self.assertNotIn(transaction.device_id, serialized)
        self.assertTrue(payload["sender_ref"])
        self.assertTrue(payload["receiver_ref"])
        self.assertEqual(payload["evidence_version"], 2)
