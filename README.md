# SwiftShip Operations

A PostgreSQL and Streamlit take-home project for AntBox. It imports a simulated ERP export, carrier tracking batch, and invoice ledger. PostgreSQL matches orders, flags exceptions and calculates USD impact. Streamlit shows the results and source records.

## Run locally

Use Python 3.12 and a PostgreSQL database you can create tables in. Create a dedicated `swiftship` database through pgAdmin or `createdb`. Run these commands in PowerShell from the project folder.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
$env:DATABASE_URL = 'postgresql://USER:PASSWORD@localhost:5432/swiftship'
.\.venv\Scripts\python.exe seed.py
.\.venv\Scripts\python.exe load.py
.\.venv\Scripts\python.exe load.py
.\.venv\Scripts\python.exe -m streamlit run app.py
```

Replace the username and password with your database credentials. URL-encode reserved characters in the password. The second load should return the same counts as the first. The seed files are included and can be regenerated. To load a different batch of the same format, run `load.py --data-dir PATH`.

## Inspect the pipeline

- `seed.py` creates 62 ERP rows, 178 tracking events, and 64 invoice rows, including repeated records and deliberately invalid inputs.
- `load.py` validates those inputs, saves rejected records with an exact reason, and detects conflicting reuse of source IDs. It reads tracking as a batch of webhook payloads.
- `schema.sql` defines PostgreSQL tables and the reconciliation views. The `exceptions` view is the source of truth for the dashboard.
- `app.py` displays four KPIs, the three recommended fixes by dollar impact, breakdowns by carrier and exception type, quarantine reasons, and selectable exception evidence.

Select either `ORD-017` row in the exception table. Its invoice is $130 against a $100 contract and the delivery was 18 hours late. The two exceptions total $55. Open the evidence to trace the numbers and timestamps.

See [DIAGNOSIS_AND_EMAILS.md](DIAGNOSIS_AND_EMAILS.md) for three diagnoses and two email drafts based on the sample records.

## Expected sample results

| Metric | Expected result |
|---|---:|
| Unique accepted ERP orders | 60 |
| Unique accepted tracking events | 176 |
| Unique accepted invoices | 62 |
| Quarantined records | 3 |
| SLA breaches | 6 |
| Billing overcharges | 6 |
| Stalled shipments | 3 |
| Orphan or conflict exceptions | 4 |
| Quantified exposure | $504.00 |

The quantified exposure is $393.00 in disputed charges and $111.00 in sample SLA penalties. These figures describe the generated December dataset.

## Reconciliation assumptions

| Item | Demo rule |
|---|---|
| Reporting period | The generated feeds contain December 2026 data. The report uses the fixed cutoff of 30 December 2026 at 12:00 UTC. |
| Dates and events | A timestamp with no offset is interpreted as UTC. Tracking is ordered by event time, with event ID as the tie-breaker. The earliest Delivered event is the delivery timestamp. |
| SLA | Active orders incur their synthetic contract penalty when delivered late or overdue and undelivered. The rate denominator includes active orders delivered by the snapshot or whose promise has passed. |
| Billing | The first invoice for an active shipment is checked against the contracted rate. The $2.00 tolerance determines whether to flag it. A flagged excess counts in full. The sample assumes one carrier invoice per order. Further invoices and invoices for inactive shipments count at their full billed amount. Each invoice gets at most one billing exception. |
| Currency | USD amounts are unchanged. EUR uses a fixed synthetic rate of 1.10 USD per EUR. The conversion rounds half up to USD cents. |
| Stalls and conflicts | Stalls, orphan records and tracking conflicts are flagged with unquantified impact. Any independently computed SLA or billing impact remains visible. |
| Missing carrier | The ERP carrier is preferred for shipment findings, then the latest tracking carrier is used if available. Billing exceptions use the invoicing carrier. |

## Publish

1. Create a hosted PostgreSQL database and run the loader against it once using the provider's connection URL.
2. Push the project to a public GitHub repository. Deploy `app.py` to a public Streamlit host with `DATABASE_URL` configured as a private app secret.
3. Open both links in a private browser window. Select an exception and confirm its source records load. Keep credentials out of Git. Use a PostgreSQL account with read access for the dashboard when deploying.

Use the simulated results in `CUSTOMER_HANDOVER.md` and write that document yourself, as the brief requires. Include the observed month’s savings opportunity, Day 1 coverage, Weeks 2–4 dependencies, the Ops runbook, and 30-day KPIs.
