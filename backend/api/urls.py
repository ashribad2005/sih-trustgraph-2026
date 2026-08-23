from django.http import JsonResponse
from django.urls import path, include
from rest_framework.routers import DefaultRouter
from rest_framework_simplejwt.views import (
    TokenObtainPairView,
    TokenRefreshView,
)

def health_check(request):
    return JsonResponse({"status": "ok"})


from .views import (
    TransactionIngestView,
    FraudCaseViewSet,
    DashboardMetricsView,
    GovernmentBenchmarkView,
    GovernmentDataImportView,
)

router = DefaultRouter()
router.register(r'cases', FraudCaseViewSet, basename='fraudcase')

urlpatterns = [
    path('health/', health_check, name='api-health'),

    # Auth
    path('auth/token/', TokenObtainPairView.as_view(), name='token_obtain_pair'),
    path('auth/token/refresh/', TokenRefreshView.as_view(), name='token_refresh'),

    # Transaction ingestion
    path('transactions/ingest/', TransactionIngestView.as_view(), name='transaction_ingest'),

    # Dashboard
    path('dashboard/metrics/', DashboardMetricsView.as_view(), name='dashboard_metrics'),

    # Official aggregate benchmarks imported from data.gov.in
    path('government/benchmarks/', GovernmentBenchmarkView.as_view(), name='government_benchmarks'),
    path('government/import/', GovernmentDataImportView.as_view(), name='government_import'),

    # Cases (ViewSet routes: list, retrieve, action, verify-integrity, graph)
    path('', include(router.urls)),
]
