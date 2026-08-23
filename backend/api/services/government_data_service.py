"""Safe adapters for official Open Government Data observations.

The public resources identified for TrustGraph are aggregate statistics. They are
useful for institutional context, benchmark panels, and calibration metadata,
but they are not customer-level transaction feeds. This module keeps them
separate from operational Transaction rows and preserves source provenance.
"""

from __future__ import annotations

import csv
import io
import json
import os
import re
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any, Iterable
from urllib.parse import urlparse

import requests
from django.db import transaction

from ..models import GovernmentObservation

DATASET_MANIFEST: dict[str, dict[str, str]] = {
    "rbi_bank_fraud": {
        "title": "Year-wise bank-reported card/internet/digital-payment frauds",
        "resource_url": "https://www.data.gov.in/resource/year-wise-details-frauds-including-amount-involved-reported-banks-under-category",
        "publisher": "Reserve Bank of India via Open Government Data Platform India",
    },
    "digital_payment_scale": {
        "title": "Year-wise digital-payment transaction volume and value",
        "resource_url": "https://www.data.gov.in/resource/year-wise-details-digital-payments-transactions-including-transactions-through-unified",
        "publisher": "Open Government Data Platform India",
    },
    "state_cyber_fraud": {
        "title": "State/UT cyber-fraud case counts by category",
        "resource_url": "https://www.data.gov.in/resource/stateut-wise-number-cases-registered-under-fraud-cyber-crimes-such-creditdebit-cards-atms",
        "publisher": "NCRB via Open Government Data Platform India",
    },
}

_ALLOWED_HOSTS = {"data.gov.in", "www.data.gov.in", "api.data.gov.in"}


def _clean_key(value: Any) -> str:
    return re.sub(r"[^a-z0-9]+", "", str(value).lower())


def _safe_decimal(value: Any) -> Decimal | None:
    if value is None:
        return None
    text = str(value).strip().replace(",", "").replace("₹", "")
    if not text or text.upper() in {"NA", "N/A", "NULL", "-", "—"}:
        return None
    match = re.search(r"-?\d+(?:\.\d+)?", text)
    if not match:
        return None
    try:
        return Decimal(match.group(0))
    except InvalidOperation:
        return None


def _record_period(record: dict[str, Any]) -> str:
    for key, value in record.items():
        clean = _clean_key(key)
        if clean in {"year", "yearwise", "period", "financialyear", "fy"}:
            return str(value).strip()
    return "Unknown"


def _find_value(record: dict[str, Any], patterns: tuple[str, ...]) -> Any:
    for key, value in record.items():
        clean = _clean_key(key)
        if any(pattern in clean for pattern in patterns):
            return value
    return None


def _normalise_bank_fraud(record: dict[str, Any], resource_url: str) -> list[dict[str, Any]]:
    period = _record_period(record)
    fraud_count = _find_value(record, ("numberoffrauds", "fraudscount", "numberoffraud"))
    amount = _find_value(record, ("totalamountinvolved", "amountinvolved"))
    rows: list[dict[str, Any]] = []
    for metric_name, value, unit in (
        ("fraud_count_amount_ge_1_lakh", fraud_count, "count"),
        ("fraud_amount_involved", amount, "INR crore"),
    ):
        metric_value = _safe_decimal(value)
        if metric_value is not None:
            rows.append({
                "dataset_slug": "rbi_bank_fraud",
                "resource_url": resource_url,
                "publisher": DATASET_MANIFEST["rbi_bank_fraud"]["publisher"],
                "observation_period": period,
                "geography": "India",
                "category": "Card/Internet/Digital Payments",
                "metric_name": metric_name,
                "metric_value": metric_value,
                "metric_unit": unit,
                "source_record_id": period,
                "raw_record": record,
            })
    return rows


def _normalise_payment_scale(record: dict[str, Any], resource_url: str) -> list[dict[str, Any]]:
    period = _record_period(record)
    volume = _find_value(record, ("totaldigitalpaymentstransactionsvolume", "transactionvolume", "volumeincrore"))
    value = _find_value(record, ("totaldigitalpaymentstransactionsvalue", "transactionvalue", "valueinlakhcrore"))
    rows: list[dict[str, Any]] = []
    for metric_name, metric_value_raw, unit in (
        ("digital_payment_transaction_volume", volume, "crore transactions"),
        ("digital_payment_transaction_value", value, "INR lakh crore"),
    ):
        metric_value = _safe_decimal(metric_value_raw)
        if metric_value is not None:
            rows.append({
                "dataset_slug": "digital_payment_scale",
                "resource_url": resource_url,
                "publisher": DATASET_MANIFEST["digital_payment_scale"]["publisher"],
                "observation_period": period,
                "geography": "India",
                "category": "All Digital Payments",
                "metric_name": metric_name,
                "metric_value": metric_value,
                "metric_unit": unit,
                "source_record_id": period,
                "raw_record": record,
            })
    return rows


def _normalise_state_cyber_fraud(record: dict[str, Any], resource_url: str) -> list[dict[str, Any]]:
    geography = str(_find_value(record, ("stateut", "state", "unionterritory")) or "Unknown").strip()
    rows: list[dict[str, Any]] = []
    for key, value in record.items():
        clean = _clean_key(key)
        match = re.search(r"(20\d\d)([abcde])$", clean)
        if not match:
            continue
        metric_value = _safe_decimal(value)
        if metric_value is None:
            continue
        category_code = match.group(2).upper()
        category = {
            "A": "Credit/Debit Cards",
            "B": "ATMs",
            "C": "Online Banking",
            "D": "OTP",
            "E": "Other",
        }.get(category_code, category_code)
        period = match.group(1)
        rows.append({
            "dataset_slug": "state_cyber_fraud",
            "resource_url": resource_url,
            "publisher": DATASET_MANIFEST["state_cyber_fraud"]["publisher"],
            "observation_period": period,
            "geography": geography,
            "category": category,
            "metric_name": "registered_cyber_fraud_cases",
            "metric_value": metric_value,
            "metric_unit": "cases",
            "source_record_id": f"{geography}:{period}:{category_code}",
            "raw_record": record,
        })
    return rows


def normalize_records(records: Iterable[dict[str, Any]], dataset_slug: str, resource_url: str | None = None) -> list[dict[str, Any]]:
    """Convert a portal download/API payload into canonical observations."""
    if dataset_slug not in DATASET_MANIFEST:
        raise ValueError(f"Unsupported government dataset: {dataset_slug}")
    resource_url = resource_url or DATASET_MANIFEST[dataset_slug]["resource_url"]
    normalized: list[dict[str, Any]] = []
    for record in records:
        if not isinstance(record, dict):
            continue
        if dataset_slug == "rbi_bank_fraud":
            normalized.extend(_normalise_bank_fraud(record, resource_url))
        elif dataset_slug == "digital_payment_scale":
            normalized.extend(_normalise_payment_scale(record, resource_url))
        else:
            normalized.extend(_normalise_state_cyber_fraud(record, resource_url))
    return normalized


def load_records_from_file(path: str | Path) -> list[dict[str, Any]]:
    file_path = Path(path)
    if not file_path.exists() or not file_path.is_file():
        raise FileNotFoundError(f"Government data file not found: {file_path}")
    if file_path.suffix.lower() == ".csv":
        with file_path.open("r", encoding="utf-8-sig", newline="") as handle:
            return list(csv.DictReader(handle))
    payload = json.loads(file_path.read_text(encoding="utf-8"))
    if isinstance(payload, list):
        return payload
    if isinstance(payload, dict):
        for key in ("records", "data", "results", "rows"):
            if isinstance(payload.get(key), list):
                return payload[key]
    raise ValueError("Expected a list of records or a JSON object containing records/data/results/rows")


def _validate_url(url: str) -> None:
    parsed = urlparse(url)
    if parsed.scheme != "https" or parsed.hostname not in _ALLOWED_HOSTS:
        raise ValueError("Only HTTPS data.gov.in or api.data.gov.in URLs are allowed")


def fetch_records_from_api(url: str, api_key: str | None = None, timeout: int = 30) -> list[dict[str, Any]]:
    """Fetch a data.gov.in JSON resource with an operator-provided API key."""
    _validate_url(url)
    key = (api_key or os.environ.get("DATA_GOV_API_KEY", "")).strip()
    if not key:
        raise RuntimeError("DATA_GOV_API_KEY must be supplied for API fetches")
    response = requests.get(url, params={"api-key": key, "format": "json", "limit": 10000}, timeout=timeout)
    response.raise_for_status()
    payload = response.json()
    if isinstance(payload, dict) and isinstance(payload.get("records"), list):
        return payload["records"]
    if isinstance(payload, list):
        return payload
    raise ValueError("Government API response did not contain a records list")


@transaction.atomic
def import_observations(observations: Iterable[dict[str, Any]]) -> dict[str, int]:
    created = updated = skipped = 0
    for observation in observations:
        required = {"dataset_slug", "resource_url", "observation_period", "metric_name", "metric_value"}
        if not required.issubset(observation):
            skipped += 1
            continue
        lookup = {
            "dataset_slug": observation["dataset_slug"],
            "observation_period": observation["observation_period"],
            "geography": observation.get("geography", "India"),
            "category": observation.get("category", ""),
            "metric_name": observation["metric_name"],
        }
        defaults = {key: value for key, value in observation.items() if key not in lookup}
        _, was_created = GovernmentObservation.objects.update_or_create(defaults=defaults, **lookup)
        if was_created:
            created += 1
        else:
            updated += 1
    return {"created": created, "updated": updated, "skipped": skipped}
