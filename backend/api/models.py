from django.db import models
from django.utils import timezone
from django.db import transaction


class Account(models.Model):
    account_id = models.CharField(max_length=255, primary_key=True)
    alias_name = models.CharField(max_length=255, blank=True, null=True)
    reputation_score = models.IntegerField(default=100)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.account_id} ({self.reputation_score})"


class Transaction(models.Model):
    class StatusChoices(models.TextChoices):
        ALLOWED = 'ALLOWED', 'Allowed'
        SIMULATED_HOLD = 'SIMULATED_HOLD', 'Simulated Hold'
        FLAGGED = 'FLAGGED', 'Flagged'

    tx_id = models.CharField(max_length=255, primary_key=True)
    sender = models.ForeignKey(Account, related_name='sent_transactions', on_delete=models.CASCADE)
    receiver = models.ForeignKey(Account, related_name='received_transactions', on_delete=models.CASCADE)
    amount = models.DecimalField(max_digits=20, decimal_places=2)
    timestamp = models.DateTimeField()
    device_id = models.CharField(max_length=255, blank=True, default='')
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    channel = models.CharField(max_length=50, blank=True, default='UPI')
    location = models.CharField(max_length=255, blank=True, default='')
    source_dataset = models.CharField(max_length=120, blank=True, default='')
    source_record_id = models.CharField(max_length=255, blank=True, default='')
    status = models.CharField(
        max_length=50,
        choices=StatusChoices.choices,
        default=StatusChoices.ALLOWED
    )

    class Meta:
        indexes = [
            models.Index(fields=['timestamp', 'sender']),
            models.Index(fields=['timestamp', 'receiver']),
            models.Index(fields=['device_id', 'timestamp']),
            models.Index(fields=['source_dataset', 'timestamp']),
        ]

    def __str__(self):
        return f"{self.tx_id}: {self.amount} ({self.status})"


class FraudCase(models.Model):
    class RiskTierChoices(models.TextChoices):
        LOW = 'LOW', 'Low'
        MEDIUM = 'MEDIUM', 'Medium'
        HIGH = 'HIGH', 'High'
        CRITICAL = 'CRITICAL', 'Critical'

    class StatusChoices(models.TextChoices):
        OPEN = 'OPEN', 'Open'
        UNDER_REVIEW = 'UNDER_REVIEW', 'Under Review'
        RESOLVED = 'RESOLVED', 'Resolved'
        DISMISSED = 'DISMISSED', 'Dismissed'

    class AnchorStatusChoices(models.TextChoices):
        NOT_REQUIRED = 'NOT_REQUIRED', 'Not Required'
        PENDING = 'PENDING', 'Pending'
        MOCK_VERIFIED = 'MOCK_VERIFIED', 'Mock Verified'
        LIVE_ANCHORED = 'LIVE_ANCHORED', 'Live Anchored'
        FAILED = 'FAILED', 'Failed'

    case_id = models.CharField(max_length=50, primary_key=True)
    transaction = models.ForeignKey(Transaction, on_delete=models.CASCADE, related_name='fraud_cases')
    risk_score = models.IntegerField()
    risk_tier = models.CharField(max_length=20, choices=RiskTierChoices.choices)
    triggered_rules = models.JSONField(default=list)
    ai_explanations = models.JSONField(default=list)
    graph_payload = models.JSONField(default=dict)
    evidence_hash = models.CharField(max_length=64, blank=True, null=True)
    blockchain_tx_hash = models.CharField(max_length=100, blank=True, null=True)
    anchor_status = models.CharField(
        max_length=20,
        choices=AnchorStatusChoices.choices,
        default=AnchorStatusChoices.PENDING,
    )
    anchor_attempts = models.PositiveSmallIntegerField(default=0)
    anchored_at = models.DateTimeField(blank=True, null=True)
    evidence_version = models.PositiveSmallIntegerField(default=2)
    status = models.CharField(
        max_length=20,
        choices=StatusChoices.choices,
        default=StatusChoices.OPEN
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [
            models.Index(fields=['status', '-risk_score']),
            models.Index(fields=['anchor_status', '-created_at']),
        ]

    def __str__(self):
        return f"{self.case_id} - Risk: {self.risk_score} ({self.status})"

    @classmethod
    def generate_case_id(cls):
        year = timezone.now().year
        prefix = f"TG-{year}-"

        with transaction.atomic():
            last_case = cls.objects.filter(case_id__startswith=prefix).select_for_update().order_by('-case_id').first()
            if last_case:
                last_number = int(last_case.case_id.split('-')[-1])
                new_number = last_number + 1
            else:
                new_number = 1

            return f"{prefix}{new_number:05d}"


class GovernmentObservation(models.Model):
    """Aggregate, provenance-preserving observations imported from data.gov.in.

    These are deliberately separate from Transaction: official open-government
    resources currently available for this use case are aggregate benchmarks,
    not customer-level transaction feeds. Keeping them separate prevents
    accidentally fabricating transaction rows or training labels.
    """

    dataset_slug = models.CharField(max_length=120)
    resource_url = models.URLField(max_length=500)
    publisher = models.CharField(max_length=255, default='Open Government Data Platform India')
    observation_period = models.CharField(max_length=80)
    geography = models.CharField(max_length=160, blank=True, default='India')
    category = models.CharField(max_length=160, blank=True, default='')
    metric_name = models.CharField(max_length=160)
    metric_value = models.DecimalField(max_digits=24, decimal_places=4)
    metric_unit = models.CharField(max_length=80, blank=True, default='')
    source_record_id = models.CharField(max_length=255, blank=True, default='')
    source_updated_at = models.DateTimeField(blank=True, null=True)
    raw_record = models.JSONField(default=dict)
    imported_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['dataset_slug', 'observation_period', 'geography', 'category', 'metric_name'],
                name='unique_government_observation',
            )
        ]
        indexes = [
            models.Index(fields=['dataset_slug', 'observation_period']),
            models.Index(fields=['geography', 'category']),
        ]

    def __str__(self):
        return f"{self.dataset_slug}:{self.observation_period}:{self.metric_name}={self.metric_value}"
