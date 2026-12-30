"""Immutable, bounded Parquet parts indexed by an ingestion sequence."""
import os
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

SCHEMA = pa.schema([("seq", pa.int64()), ("event_id", pa.string()), ("order_id", pa.string()),
                    ("event_type", pa.string()), ("amount_idr", pa.int64()), ("product", pa.string()),
                    ("occurred_at", pa.string()), ("payment_id", pa.string()), ("day", pa.string())])


def export(db, target, chunk=50000, after_write=None):
    """Single local SQLite writer. Files are visible to readers via committed manifest only."""
    path = Path(target).resolve()
    path.mkdir(exist_ok=True, parents=True)
    if chunk < 1:
        raise ValueError("chunk must be positive")
    total = 0
    while True:
        with db:
            db.execute("BEGIN IMMEDIATE")
            hi, = db.execute("SELECT COALESCE(MAX(high),0) FROM exports WHERE path=?", (str(path),)).fetchone()
            rows = db.execute("SELECT " + ",".join(SCHEMA.names) +
                              " FROM events WHERE seq>? ORDER BY seq LIMIT ?", (hi, chunk)).fetchall()
            if not rows:
                return total
            new = rows[-1][0]
            out = path / f"part-{hi+1:09}-{new:09}.parquet"
            tmp = out.with_suffix(".tmp")
            table = pa.Table.from_arrays(list(zip(*rows)), schema=SCHEMA)
            pq.write_table(table, tmp, compression="zstd")
            os.replace(tmp, out)
            if after_write:
                after_write()
            if not pq.read_table(out).equals(table):
                raise ValueError("Parquet round trip failed")
            db.execute("INSERT INTO exports VALUES (?,?,?)", (str(out), new, str(path)))
            total += len(rows)
