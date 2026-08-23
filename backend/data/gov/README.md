# Official government benchmark imports

TrustGraph uses the following official Open Government Data Platform India resources as **aggregate benchmark/context data**. They are intentionally not inserted into `Transaction` rows because they do not contain customer-level transaction identities.

| Dataset slug | Official resource | Canonical observations |
|---|---|---|
| `rbi_bank_fraud` | https://www.data.gov.in/resource/year-wise-details-frauds-including-amount-involved-reported-banks-under-category | Year-wise count of bank-reported frauds above the stated amount band and total amount involved |
| `digital_payment_scale` | https://www.data.gov.in/resource/year-wise-details-digital-payments-transactions-including-transactions-through-unified | Year-wise digital-payment volume and value |
| `state_cyber_fraud` | https://www.data.gov.in/resource/stateut-wise-number-cases-registered-under-fraud-cyber-crimes-such-creditdebit-cards-atms | State/UT and category case counts |

## Import

Download an official CSV/JSON from the portal through the portal’s own operator flow, then run:

```bash
python manage.py import_government_data --dataset rbi_bank_fraud --file /path/to/official.csv
python manage.py import_government_data --dataset digital_payment_scale --file /path/to/official.csv
python manage.py import_government_data --dataset state_cyber_fraud --file /path/to/official.csv
```

For an approved API resource, supply the portal API key only through managed environment configuration and never commit it:

```bash
DATA_GOV_API_KEY=... python manage.py import_government_data --dataset rbi_bank_fraud --url 'https://api.data.gov.in/resource/<resource-uuid>'
```

The import is idempotent by dataset, period, geography, category, and metric. It preserves the resource URL, publisher, source record ID, raw record, and import timestamp. The authenticated endpoint `/api/v1/government/benchmarks/` exposes these observations to investigator dashboards.
