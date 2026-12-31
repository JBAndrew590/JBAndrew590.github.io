# Jonathan Benito Andrew · Cloud & Data Engineering

**V-Phone** is a synthetic phone store’s payment ledger and analytics companion. A shopper paid Rp 8,499,000 once. Three confirmations and a Rp 500,000 refund two days later must leave **Rp 7,999,000** in net sales. A message ID alone cannot prove this. Each operation needs a stable store ID.

[**Open the interactive portfolio**](https://jbandrew590.github.io/) · [Résumé](https://jbandrew590.github.io/Jonathan_Benito_Andrew.pdf) · [Ledger](platform_data/ledger.py) · [Tests](tests/test_pipeline.py) · [SQL](platform_data/analytics.sql) · [Measured run](docs/results.json) · [Cloud design](https://jbandrew590.github.io/reference.html) · [Release](RELEASE.md)

## Check the result in one minute

Select **Try V-Phone → Run full example**. Read the delivery log from the bottom up. Treating every confirmation as a new payment would put **Rp 24,997,000** on the report after one refund. The ledger shows **Rp 7,999,000**. The **Rp 16,998,000** difference comes from the two copies of the original payment. Reset to try individual deliveries, or send the refund first. The example button completes only the steps still missing.

In **Results**, select a model and drag the day slider or use the arrow keys to inspect daily orders and gross sales. The revenue reconciliation below the chart always covers all models and all 30 posting dates.

## Five-minute review

1. Open [V-Phone](https://jbandrew590.github.io/) or run the local server below. Click **Try V-Phone**, then **Replay payment** twice. One of three deliveries created revenue.
2. Click **Send late refund**, then **Replay refund**. Examine the stable P-1 and R-1 IDs in the log. **Change amount** and **Over-refund** should leave Rp 7,999,000 untouched.
3. Click **Fail a batch**. On its separate balance P-2 posts once and msg-B times out three times. **Recover** posts P-3 once. The original shopper's net is unchanged. Reset returns to the first recorded sale.
4. Open the code viewer. Find `BEGIN IMMEDIATE`, the database uniqueness constraints and `batch_response`. Compare the two-refund test with the deliberately wrong join in `test_sql_fanout_rejected`.
5. Compare the posting and cohort reports under **Results**. Toggle **AWS design** to inspect proposed failure handling. The browser is an in-memory simulation. The Python implementation and its measurements run locally. No real storefront, payment system or AWS account is connected.

## Reproduce

Use Python 3.12 in a fresh virtual environment. On Windows activate with `.venv\Scripts\Activate.ps1`. On macOS or Linux use `source .venv/bin/activate`. Each benchmark needs a new output directory. Allow 1 GB per full run. The recorded outputs occupied approximately 606 MiB.

```sh
python -m venv .venv
# Activate the environment before continuing.
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
python -m platform_data.run --rows 10000 --out runs/smoke
python -m platform_data.run --rows 1000000 --out runs/full
python build.py
python -m http.server 8000 --bind 127.0.0.1 --directory docs
```

Visit [the preview](http://127.0.0.1:8000/). The static build uses the checked-in report. A new measurement goes to `runs/full/results.json`. Compare financial controls and run settings before replacing the reviewed snapshot, then update the résumé and tables and rebuild. Timings change between runs.

### Outcomes on 30 December 2026

| Measure | Observed |
|---|---:|
| Synthetic paid orders | 1,000,000 |
| Refunds accepted | 40,000 |
| Delivery attempts including retries | 1,066,000 |
| Replays / duplicate effects | 20,000 / 0 |
| Missing fields / negative amounts / conflicts | 500 / 500 / 1,000 |
| Refunds received before payment / recovered / pending | 4,000 / 4,000 / 0 |
| Gross / refunds / net in IDR | 7,424,334,000,000 / 20,000,000,000 / 7,404,334,000,000 |
| Verified Parquet rows / added on unchanged export | 1,040,000 / 0 |
| Generation and ingestion only | 28.093 s |

[Generator](platform_data/run.py) uses seed 590, four handsets and a triangular distribution across July 1–28 in Asia/Jakarta. Every 25th sale has a Rp 500,000 refund two days later. Every 50th has another payment delivery. Every 250th sends the refund before the delayed payment and retries after it. Every 1,000th has a negative amount and a changed payload. Every 2,000th also omits currency, so shape validation fires first. Intervals overlap. The 4,000 successful retries are part of the 40,000 accepted refunds. Attempts count both failed and successful deliveries. Recreate any order by generating through its numeric suffix or querying the local raw records.

```sql
-- In runs/full/ledger.sqlite, one row per attempted delivery for a single order.
SELECT r.id, r.message_id, r.event_id, r.status, r.reason, raw.payload
FROM receipts r JOIN raw ON r.id=raw.receipt
WHERE r.event_id IN ('P-250','R-250') ORDER BY r.id;
```

### Identical query experiment

Linux x86-64, Python 3.12.16, PyArrow 25.0.1, SQLite 3.55.0. Two Arrow CPU threads and two I/O threads. Read three of nine fields from the same 1,040,000 verified facts, filter Orbit payments in memory and sum integer IDR. Each run returned Rp 2,124,716,004,000, matching SQL. One untimed warm-up each, then five pairs alternating which format goes first. OS caches remained warm.

| Layout | Stored bytes | Observations in ms | Median ms |
|---|---:|---|---:|
| One CSV | 95,433,907 | 127.284, 123.299, 101.939, 83.085, 77.666 | 101.939 |
| 21 Zstandard Parquet parts | 16,165,137 | 45.241, 41.430, 40.187, 41.226, 41.070 | 41.226 |

The workload includes file opening, parsing, filtering and aggregation. Compression and file count differ. File sizes measure storage. This experiment collected no bytes-scanned, Athena cost, cloud latency or SLA data.

## Data boundaries

```mermaid
flowchart TD
 A["Checkout adapter or seeded generator"] --> B["Validate and transact"]
 B --> C["Raw delivery and receipt"]
 B -->|Invalid or conflict| D["Quarantine"]
 B -->|Missing parent| E["Retry queue"]
 E -->|Parent arrives| B
 E -->|Attempt three fails| F["Isolate for repair"]
 B -->|First acceptance| G["Facts and balances"]
 G --> H["Posting and cohort SQL"]
 G --> I["Verified Parquet manifest"]
 I --> J["CSV and Parquet experiment"]
 H --> K["Reconciled summary"]
 J --> K
```

- **Event contract.** See the [JSON examples](docs/example.json) and [adapter](platform_data/checkout.py). Version 1 requires exactly ten fields. `event_id` identifies a store operation. `order_id` begins with O-. Keys use a capital letter, hyphen and 1–36 alphanumeric or hyphen characters starting with an alphanumeric. `event_type` is payment or refund. `amount_idr` is a positive integer up to one billion, `currency` is IDR, and `product` is a known SKU. UTC timestamps `occurred_at` and `received_at` use seconds and Z. `payment_id` is null for sales and the original payment key for refunds. Schema field `version` must equal integer 1. This build standardizes the earlier prototype’s kind field as event_type. Use a fresh ledger for this contract.
- **Checkout seam.** After payment confirmation, persist the operation and stable processor reference in a trusted checkout transaction with an outbox. Pass the stored values to the example adapter. A server publisher can retry with a new message ID and receipt time. Never mint a new business key on transport retry. The storefront and its cart and registration code are outside this project.
- **Atomicity.** SQLite serializes independent writers before reading existing keys. Unique event and order constraints, the nonnegative balance guard and row validation protect writes. One commit includes the event, remaining balance, raw input, receipt and any quarantine record. A replay may add receipts but must make zero ledger writes. A changed valid payload conflicts. One sale per order is assumed. Split tender needs an order-to-tenders relationship, per-tender refund caps and distinct order counts. Corrections append linked refunds.
- **Failure handling.** The five statuses are accepted, duplicate, conflict, invalid and retriable. The queue adapter commits each sibling before acknowledgement. Unknown exceptions fail the invocation. Pending refunds reserve their payload. The queue lab isolates the third failure for explicit redrive. The bulk runner commits up to 5,000 attempts at once and schedules one retry for each early refund. The local queue counters and DLQ are in memory. A process crash loses queue scheduling. Persisting retry and isolation state is the next improvement.
- **Time and serving.** For the supported years Jakarta uses UTC+7. [Daily](platform_data/daily.sql) and [product](platform_data/analytics.sql) reports use occurrence date. AOV is gross divided by paid orders rounded half up to whole IDR, null for no sales. [Cohorts](platform_data/cohorts.sql) sum refunds by payment before joining back to purchase date. One sale with two Rp 500,000 refunds yields Rp 7,499,000. Independent generator and balance checks prevent duplicated join rows from passing.
- **Data handling.** Use synthetic input only. Local raw and rejected data remain outside Git. Before admitting personal fields, minimize them at ingestion, restrict and encrypt retention and prohibit payload logging. Public summaries and Parquet use explicit fields. No raw input is published.

## Recovery and verification

[Export](platform_data/export.py) reads accepted sequence numbers. It replaces a temporary part, reads it back, checks equality, then commits the path and watermark. Use the committed manifest for the destination, never a directory glob. A crash can leave an unreferenced part. Retry `export(db, same_path)` against the same ledger and chunk size. Verify the prior watermark before resuming. A late fact with an older event date still receives a new sequence.

For a lost committed file or interrupted bulk job, rebuild in a new output directory with the same seed. Compare row counts, daily sums, product totals, cohort totals, replays, rejects and pending counts before switching readers. Preserve the previous output. For a backfill from the ledger use a fresh manifest path and regenerate affected reporting dates. File and database commits are separate. This model tests process interruption, without a guarantee against storage loss or power failure.

| Evidence | Tests in [test_pipeline.py](tests/test_pipeline.py) |
|---|---|
| 13 row checks and 7 cross-record rules | One negative fixture per entry in RULES |
| Durable idempotency and refund caps | test_concurrent_replays, test_concurrent_refunds, test_unique_index_stops_bypass |
| Ambiguous acknowledgement | test_before_commit_crash, test_after_commit_before_ack |
| Batch and isolation | test_sibling_survives_redrive, test_orphan_stays_isolated_without_parent, test_unhandled_batch_redelivers_committed_sibling |
| Watermark and reporting | test_checkpoint_survives_interrupted_second_part, test_corrupt_part_never_advances, test_late_refund_revises_reporting_dates, test_sql_fanout_rejected |

```sh
python -m pip install -r requirements-dev.txt
python -m playwright install chromium --only-shell
python tests/browser.py
cfn-lint reference/queues.yaml reference/storage.yaml
```

Playwright checks ten widths plus nested hosting. Set CHROMIUM_PATH for a local Chromium executable. To add automated accessibility scans point AXE_JS at axe-core 4.11.0’s local axe.min.js. These scans supplement manual keyboard and visual review. PyArrow replaces custom file readers at the cost of a native package and projection memory. Playwright replaces manual-only regression checks at the cost of installing a browser. cfn-lint checks schema and references offline without provisioning, at the cost of its local specification dependencies. Standard-library SQLite needs no database server but serializes writers. No web framework or hosted backend is required.

## AWS design and study

[Cloud path, official evidence and runbook](docs/reference.html) · [Queues](reference/queues.yaml) · [Private storage](reference/storage.yaml). Only local template lint was run. The optional event mapping starts disabled and needs an existing same-Region consumer and scoped permissions. The storage policies are unattached. No live authentication, IAM evaluation, integration, budget or alarms were exercised.

| DEA-C01 study area | Local evidence | Proposed application |
|---|---|---|
| Data Ingestion and Transformation | Contract and typed export | Gateway, SQS, Lambda and Glue |
| Data Store Management | Keys, balances and manifests | DynamoDB, S3 and Glue Data Catalog |
| Data Operations and Support | Failure injection and reconciliation | CloudWatch and Athena |
| Data Security and Governance | Synthetic data and template lint | Restricted principals, keys and auditing |

Study only. [AWS exam guide](https://docs.aws.amazon.com/aws-certification/latest/data-engineer-associate-01/data-engineer-associate-01.html) and [revisions](https://docs.aws.amazon.com/aws-certification/latest/data-engineer-associate-01/dea-01-revisions.html), version 1.2, checked 29 December 2026.

## Roadmap

- How does a real-time fraud threshold trade false-positive rate against detection delay on synthetic labels?
- Can a warehouse preserve historical facts through slowly changing dimension updates?
- Can document retrieval maintain recall while filtering unauthorized content?
- Which Jakarta transit areas and hours have gaps in a licensed public dataset?

[Release and rollback](RELEASE.md) · [One-minute walkthrough](DEMO.md). Fonts are self-hosted subsets of Inter, Space Grotesk and DM Mono. Their SIL Open Font Licenses accompany the assets.
