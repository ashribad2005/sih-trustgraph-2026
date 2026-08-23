from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase
from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile

from api.models import GovernmentObservation
from api.services.government_data_service import import_observations, normalize_records


class GovernmentDataAdapterTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="gov-user", password="testpassword")
        token_response = self.client.post(reverse("token_obtain_pair"), {"username": "gov-user", "password": "testpassword"})
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token_response.data['access']}")

    def test_bank_fraud_records_are_normalized_as_aggregate_observations(self):
        rows = normalize_records([
            {
                "Year-wise": "2023-24",
                "Number of Frauds (Amount Involved Rs. 1 Lakh and Above)": "1,234",
                "Total Amount Involved in Rs. Crore": "567.89",
            }
        ], "rbi_bank_fraud")
        self.assertEqual({row["metric_name"] for row in rows}, {"fraud_count_amount_ge_1_lakh", "fraud_amount_involved"})
        result = import_observations(rows)
        self.assertEqual(result["created"], 2)
        self.assertEqual(GovernmentObservation.objects.count(), 2)

    def test_state_rows_expand_year_and_category_columns(self):
        rows = normalize_records([
            {"State/UT": "Odisha", "2018 - A": "12", "2018 - C": "7", "2022 - D": "3"}
        ], "state_cyber_fraud")
        self.assertEqual(len(rows), 3)
        self.assertEqual({row["category"] for row in rows}, {"Credit/Debit Cards", "Online Banking", "OTP"})

    def test_staff_upload_endpoint_imports_official_format(self):
        staff = User.objects.create_user(username="staff-user", password="testpassword", is_staff=True)
        token_response = self.client.post(reverse("token_obtain_pair"), {"username": "staff-user", "password": "testpassword"})
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token_response.data['access']}")
        csv_file = SimpleUploadedFile(
            "official-fraud.csv",
            b"Year-wise,Number of Frauds,Total Amount Involved\n2023-24,10,20\n",
            content_type="text/csv",
        )
        response = self.client.post(reverse("government_import"), {"dataset": "rbi_bank_fraud", "file": csv_file}, format="multipart")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["normalized"], 2)

    def test_benchmark_endpoint_is_authenticated_and_readable(self):
        import_observations(normalize_records([
            {"Year-wise": "2023-24", "Number of Frauds": "10", "Total Amount Involved": "20"}
        ], "rbi_bank_fraud"))
        response = self.client.get(reverse("government_benchmarks"))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["count"], 2)
        self.assertIn("catalog", response.data)
