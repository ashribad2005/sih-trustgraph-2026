from django.contrib import admin

from .models import Account, FraudCase, GovernmentObservation, Transaction


@admin.register(Account)
class AccountAdmin(admin.ModelAdmin):
    list_display = ("account_id", "alias_name", "reputation_score", "created_at")
    search_fields = ("account_id", "alias_name")


@admin.register(Transaction)
class TransactionAdmin(admin.ModelAdmin):
    list_display = ("tx_id", "sender", "receiver", "amount", "channel", "source_dataset", "status", "timestamp")
    list_filter = ("status", "channel", "source_dataset")
    search_fields = ("tx_id", "sender__account_id", "receiver__account_id", "source_record_id")


@admin.register(FraudCase)
class FraudCaseAdmin(admin.ModelAdmin):
    list_display = ("case_id", "transaction", "risk_score", "risk_tier", "anchor_status", "status", "created_at")
    list_filter = ("status", "risk_tier", "anchor_status")
    search_fields = ("case_id", "transaction__tx_id")


@admin.register(GovernmentObservation)
class GovernmentObservationAdmin(admin.ModelAdmin):
    list_display = ("dataset_slug", "observation_period", "geography", "category", "metric_name", "metric_value", "metric_unit", "imported_at")
    list_filter = ("dataset_slug", "metric_name", "metric_unit")
    search_fields = ("observation_period", "geography", "category", "source_record_id")
    readonly_fields = ("imported_at",)
