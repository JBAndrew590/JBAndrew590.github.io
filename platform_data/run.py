"""Reproduce the evidence with python -m platform_data.run --rows 1000000."""
import argparse
from collections import Counter
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import platform
import random
import sqlite3
import statistics
from time import perf_counter

import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.csv as csv
import pyarrow.parquet as pq

from .export import export
from .ledger import connect, ingest, PRODUCTS, RULES

BASE = Path(__file__).parent
PRICES = (8_499_000, 6_299_000, 4_899_000, 9_999_000)
SEED = 590


def generate(n, control):
    rng = random.Random(SEED)
    origin = datetime(2026, 6, 30, 17)
    for i in range(1, n+1):
        idx = rng.randrange(len(PRODUCTS))
        day = int(rng.triangular(0, 28, 18))
        at = origin + timedelta(days=min(27, day), seconds=rng.randrange(86400))
        stamp = at.isoformat() + "Z"
        e = dict(event_id=f"P-{i}", order_id=f"O-{i}", event_type="payment",
                 amount_idr=PRICES[idx], currency="IDR", product=PRODUCTS[idx],
                 occurred_at=stamp, received_at=stamp, payment_id=None, version=1)
        control["gross"] += PRICES[idx]
        late = i % 250 == 0
        if i % 25 == 0:
            t = (at + timedelta(days=2)).isoformat() + "Z"
            refund = dict(e, event_type="refund", event_id=f"R-{i}", payment_id=e["event_id"],
                          amount_idr=500000, occurred_at=t, received_at=t)
            control["returned"] += refund["amount_idr"]
            if late:
                yield f"refund-{i}", refund
                e["received_at"] = (at+timedelta(days=2, seconds=1)).isoformat()+"Z"
                refund = dict(refund, received_at=(at+timedelta(days=2, seconds=5)).isoformat()+"Z")
        yield f"sale-{i}", e
        if i % 50 == 0:
            arrival = datetime.fromisoformat(e["received_at"][:-1])+timedelta(seconds=3)
            yield f"again-{i}", dict(e, received_at=arrival.isoformat()+"Z")
        if i % 25 == 0:
            yield f"refund-{i}", refund
        if i % 1000 == 0:
            bad = dict(e, amount_idr=-1)
            if i % 2000 == 0:
                del bad["currency"]
            yield f"bad-{i}", bad
            yield f"conflict-{i}", dict(e, amount_idr=100)


def report(db, name):
    cursor = db.execute((BASE/(name+".sql")).read_text())
    columns = [v[0] for v in cursor.description]
    return [dict(zip(columns, row)) for row in cursor]


def reconcile(rows, n, control):
    expected = [n, control["gross"], control["returned"], control["gross"]-control["returned"]]
    actual = [sum(r[k] for r in rows) for k in ("orders", "gross_idr", "refunds_idr", "net_idr")]
    if actual != expected:
        raise RuntimeError("Independent control mismatch")


def benchmark(parts, root):
    # Scan an identical projection. Explicit CSV types avoid inference skew.
    raw = root / "facts.csv"
    with csv.CSVWriter(raw, pq.read_schema(parts[0])) as writer:
        for p in parts:
            writer.write_table(pq.read_table(p))
    projection = ["product", "event_type", "amount_idr"]
    options = csv.ConvertOptions(include_columns=projection, column_types={
        "product": pa.string(), "event_type": pa.string(), "amount_idr": pa.int64()})
    def query(fmt):
        table = (csv.read_csv(raw, convert_options=options) if fmt == "csv"
                 else pq.read_table(parts, columns=projection))
        mask = pc.and_(pc.equal(table["product"], "Orbit"), pc.equal(table["event_type"], "payment"))
        return pc.sum(pc.filter(table["amount_idr"], mask)).as_py() or 0
    expected = query("csv")
    if query("parquet") != expected:
        raise RuntimeError("Warm-up totals differ")
    out = {"csv": {"bytes": raw.stat().st_size, "ms": []},
           "parquet": {"bytes": sum(p.stat().st_size for p in parts), "ms": []}}
    for i in range(5):
        for fmt in (("csv", "parquet") if i%2 == 0 else ("parquet", "csv")):
            start = perf_counter()
            result = query(fmt)
            elapsed = perf_counter() - start
            if result != expected:
                raise RuntimeError("Query totals differ")
            out[fmt]["ms"].append(round(elapsed*1000, 3))
    for m in out.values():
        m["median_ms"] = statistics.median(m["ms"])
    out["equal_results"] = True
    out["orbit_payment_sum_idr"] = expected
    out["method"] = ("Local PyArrow, one warm-up per format, five alternating timed reads per format. "
                     "Project product, event_type and amount_idr. Filter Orbit payments in memory and sum IDR. "
                     "One CSV vs Zstandard Parquet parts. OS caches not cleared. Sizes are stored bytes.")
    return out


def run(n, root):
    if n < 1:
        raise ValueError("Positive payment count required")
    root.mkdir(exist_ok=False, parents=True)
    pa.set_cpu_count(2)
    pa.set_io_thread_count(2)
    db = connect(root / "ledger.sqlite")
    control, statuses = Counter(), Counter()
    batch = []
    start = perf_counter()
    for msg in generate(n, control):
        batch.append(msg)
        if len(batch) == 5000:
            statuses.update(x[0] for x in ingest(db, batch))
            batch.clear()
    if batch:
        statuses.update(x[0] for x in ingest(db, batch))
    seconds = round(perf_counter()-start, 3)
    print("Ingest", seconds, statuses, flush=True)
    expected = Counter(accepted=n+n//25, duplicate=n//50, invalid=n//1000,
                       conflict=n//1000, retriable=n//250)
    if statuses != expected:
        raise RuntimeError("Delivery count mismatch")
    pending = db.execute("SELECT COUNT(*) FROM pending").fetchone()[0]
    recovered = db.execute("""
      SELECT COUNT(*) FROM receipts r JOIN events e ON e.event_id=r.event_id
      WHERE r.status='retriable' AND e.received_at > e.occurred_at
    """).fetchone()[0]
    failures = dict(db.execute("SELECT reason, COUNT(*) FROM receipts WHERE reason IS NOT NULL GROUP BY reason"))
    raw_count = db.execute("SELECT COUNT(*) FROM raw").fetchone()[0]
    unique_orders = db.execute("SELECT COUNT(*) FROM balances").fetchone()[0]
    if (pending, recovered, raw_count, unique_orders) != (0, n//250, statuses.total(), n):
        raise RuntimeError("Unresolved deliveries or missing payments")
    rows, daily, cohorts = (report(db, model) for model in ("analytics", "daily", "cohorts"))
    net = control["gross"] - control["returned"]
    for view in (rows, daily, cohorts):
        reconcile(view, n, control)
    if db.execute("SELECT SUM(remaining) FROM balances").fetchone()[0] != net:
        raise RuntimeError("Balance mismatch")
    duplicates, = db.execute("SELECT COUNT(*) - COUNT(DISTINCT event_id) FROM events").fetchone()
    count = export(db, root/"curated")
    replay = export(db, root/"curated")
    if count != statuses["accepted"] or replay != 0 or duplicates != 0:
        raise RuntimeError("Unexpected export or repeated business key")
    parts = [Path(r[0]) for r in db.execute("SELECT name FROM exports ORDER BY high")]
    db.close()
    result = dict(run_utc=datetime.now(timezone.utc).isoformat(timespec="seconds"),
                  environment=dict(python=platform.python_version(), pyarrow=pa.__version__,
                                   sqlite=sqlite3.sqlite_version, machine=platform.machine(),
                                   os=platform.system(), arrow_threads=2),
                  seed=SEED, payments=unique_orders, refunds=statuses["accepted"]-unique_orders,
                  config=dict(batch=5000, export_chunk=50000, timezone="Asia/Jakarta",
                              prices_idr=dict(zip(PRODUCTS, PRICES)), refund_every=25, refund_idr=500000,
                              replay_every=50, early_refund_every=250, invalid_and_conflict_every=1000,
                              missing_currency_every=2000, days=28, peak_day_offset=18),
                  failures=failures, pending=pending, recovered=recovered, out_of_order=statuses["retriable"],
                  raw_count=raw_count, daily=daily, cohorts=cohorts, arrivals=statuses.total(), statuses=dict(statuses),
                  duplicate_facts=duplicates, duplicate_economic_effects=duplicates, controls=dict(control), gross_idr=control["gross"], refunds_idr=control["returned"],
                  net_idr=net, generation_and_ingest_seconds=seconds, check_count=len(RULES),
                  exported=count, unchanged_export=replay, parts=len(parts),
                  benchmark=benchmark(parts, root), daily_product=rows)
    if result["benchmark"]["orbit_payment_sum_idr"] != sum(r["gross_idr"] for r in rows if r["product"]=="Orbit"):
        raise RuntimeError("Benchmark SQL mismatch")
    (root/"results.json").write_text(json.dumps(result, indent=2)+"\n")
    print(json.dumps({k: v for k, v in result.items() if k not in {"daily_product","daily","cohorts"}}, indent=2))
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--rows", type=int, default=10000)
    parser.add_argument("--out", type=Path, default=Path("runs/smoke"))
    args = parser.parse_args()
    run(args.rows, args.out)
