"""V-Phone. One successful tender per order. Amounts are positive integer IDR."""
import json
import re
import sqlite3
from datetime import datetime, timedelta

PRODUCTS = ("Orbit", "Lumen", "Nova", "Atlas")
COLUMNS = ("event_id", "order_id", "event_type", "amount_idr", "currency", "product",
           "occurred_at", "payment_id", "version")
SHAPE = set(COLUMNS) | {"received_at"}
KEY = re.compile(r"[A-Z]-[A-Za-z0-9][A-Za-z0-9-]{0,35}")
STAMP = re.compile(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ")
RULES = {
    "schema": "All contract fields, no extras",
    "version": "Integer schema version 1",
    "event_id": "Stable event identifier",
    "order_id": "Order identifier begins with O-",
    "event_type": "Payment or refund",
    "amount_type": "Whole rupiah, no booleans",
    "amount_range": "Positive, at most one billion IDR",
    "currency": "IDR only",
    "product": "Known product",
    "occurred_at": "Valid UTC event timestamp, seconds, years 2000–2099",
    "received_at": "Valid UTC receipt timestamp, seconds, years 2000–2099",
    "clock": "Receipt no earlier than occurrence",
    "payment_reference": "Only refunds reference a different payment",
    "conflict": "An event key cannot change its economic payload",
    "second_payment": "One tender per order",
    "missing_payment": "Refund requires an existing payment",
    "order_mismatch": "Refund order matches original",
    "product_mismatch": "Refund product matches original",
    "refund_clock": "Refund occurrence follows or equals sale",
    "over_refund": "Total refunds cannot exceed paid amount",
}
SCHEMA = """
CREATE TABLE IF NOT EXISTS events(
 seq INTEGER PRIMARY KEY, event_id TEXT NOT NULL UNIQUE, order_id TEXT NOT NULL,
 event_type TEXT NOT NULL, amount_idr INTEGER NOT NULL, currency TEXT NOT NULL,
 product TEXT NOT NULL, occurred_at TEXT NOT NULL, payment_id TEXT,
 version INTEGER NOT NULL, received_at TEXT NOT NULL, day TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS balances(
 payment_id TEXT PRIMARY KEY, order_id TEXT UNIQUE, product TEXT,
 occurred_at TEXT, remaining INTEGER NOT NULL CHECK(remaining >= 0)
);
CREATE TABLE IF NOT EXISTS receipts(
 id INTEGER PRIMARY KEY, message_id TEXT, event_id TEXT, status TEXT, reason TEXT
);
CREATE TABLE IF NOT EXISTS pending(
 event_id TEXT PRIMARY KEY, economic_fields TEXT NOT NULL, attempts INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS raw(
 receipt INTEGER PRIMARY KEY, payload TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS rejects(
 receipt INTEGER PRIMARY KEY, payload TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS exports(
 name TEXT PRIMARY KEY, high INTEGER NOT NULL, path TEXT NOT NULL
);
"""
INSERT = "INSERT INTO events (" + ",".join(COLUMNS) + ",received_at,day) VALUES (?,?,?,?,?,?,?,?,?,?,?)"
FIND = "SELECT " + ",".join(COLUMNS) + " FROM events WHERE event_id=?"
WIB = timedelta(hours=7)


def connect(path=":memory:"):
    conn = sqlite3.connect(path, timeout=20)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.executescript(SCHEMA)
    return conn


def is_key(value):
    return isinstance(value, str) and KEY.fullmatch(value)


def validate(e):
    if not isinstance(e, dict) or e.keys() != SHAPE:
        return "schema"
    if type(e["version"]) is not int or e["version"] != 1:
        return "version"
    if not is_key(e["event_id"]):
        return "event_id"
    if not is_key(e["order_id"]) or not e["order_id"].startswith("O-"):
        return "order_id"
    if e["event_type"] not in ("payment", "refund"):
        return "event_type"
    if type(e["amount_idr"]) is not int:
        return "amount_type"
    if not 0 < e["amount_idr"] <= 1_000_000_000:
        return "amount_range"
    if e["currency"] != "IDR":
        return "currency"
    if e["product"] not in PRODUCTS:
        return "product"
    for k in ("occurred_at", "received_at"):
        v = e[k]
        if not isinstance(v, str) or not STAMP.fullmatch(v) or not v.startswith("20"):
            return k
        try:
            datetime.fromisoformat(v)
        except ValueError:
            return k
    if e["received_at"] < e["occurred_at"]:
        return "clock"
    ref = e["payment_id"]
    if e["event_type"] == "payment":
        if ref is not None:
            return "payment_reference"
    elif not is_key(ref) or ref == e["event_id"]:
        return "payment_reference"
    return None


def apply_event(db, e):
    """Requires a write transaction. A transient database error rolls back the caller."""
    error = validate(e)
    if error:
        return "invalid", error
    payload = tuple(e[k] for k in COLUMNS)
    old = db.execute(FIND, (e["event_id"],)).fetchone()
    if old:
        return ("duplicate", None) if old == payload else ("conflict", "conflict")
    # A refund awaiting a parent must also preserve its original economic fields.
    pending = db.execute("SELECT economic_fields FROM pending WHERE event_id=?",
                         (e["event_id"],)).fetchone()
    if pending and pending[0] != json.dumps(payload):
        return "conflict", "conflict"
    if e["event_type"] == "payment":
        try:
            db.execute("INSERT INTO balances VALUES (?,?,?,?,?)",
                       (e["event_id"], e["order_id"], e["product"], e["occurred_at"], e["amount_idr"]))
        except sqlite3.IntegrityError:
            return "invalid", "second_payment"
    else:
        parent = db.execute("SELECT order_id, product, occurred_at, remaining FROM balances "
                            "WHERE payment_id=?", (e["payment_id"],)).fetchone()
        if parent is None:
            db.execute("INSERT INTO pending VALUES (?,?,1) ON CONFLICT(event_id) "
                       "DO UPDATE SET attempts=attempts+1", (e["event_id"], json.dumps(payload)))
            return "retriable", "missing_payment"
        if pending:
            db.execute("DELETE FROM pending WHERE event_id=?", (e["event_id"],))
        if parent[0] != e["order_id"]:
            return "invalid", "order_mismatch"
        if parent[1] != e["product"]:
            return "invalid", "product_mismatch"
        if parent[2] > e["occurred_at"]:
            return "invalid", "refund_clock"
        if parent[3] < e["amount_idr"]:
            return "invalid", "over_refund"
        db.execute("UPDATE balances SET remaining=remaining-? WHERE payment_id=?",
                   (e["amount_idr"], e["payment_id"]))
    day = (datetime.fromisoformat(e["occurred_at"]) + WIB).date().isoformat()
    db.execute(INSERT, (*payload, e["received_at"], day))
    return "accepted", None


def ingest(db, deliveries):
    """Serialize writers before reading state. Chunks commit together or roll back."""
    outcomes = []
    with db:
        db.execute("BEGIN IMMEDIATE")
        for mid, event in deliveries:
            before = db.total_changes
            status, reason = apply_event(db, event)
            if status == "duplicate" and db.total_changes != before:
                raise RuntimeError("A replay modified ledger state")
            eid = event.get("event_id") if isinstance(event, dict) else None
            receipt = db.execute("INSERT INTO receipts(message_id,event_id,status,reason) VALUES (?,?,?,?)",
                                 (mid, eid if is_key(eid) else None, status, reason))
            raw = json.dumps(event, ensure_ascii=True, separators=(",", ":"))
            db.execute("INSERT INTO raw VALUES (?,?)", (receipt.lastrowid, raw))
            if reason:
                db.execute("INSERT INTO rejects VALUES (?,?)", (receipt.lastrowid, raw))
            outcomes.append((status, reason))
    return outcomes


def batch_response(db, records, fault=None):
    """SQS Standard response contract. Each delivery has its own commit boundary."""
    failures = []
    for msg in records:
        mid = msg["messageId"]
        try:
            if fault:
                fault(mid)
            try:
                event = json.loads(msg["body"])
            except (ValueError, RecursionError):
                event = {"malformed_body": msg["body"]}
            status, _ = ingest(db, [(mid, event)])[0]
            if status == "retriable":
                failures.append({"itemIdentifier": mid})
        except (sqlite3.OperationalError, TimeoutError):
            failures.append({"itemIdentifier": mid})
    return {"batchItemFailures": failures}


class RetryLab:
    """In-memory queue model. The ledger and rejected inputs live in SQLite."""
    def __init__(self, limit=3):
        self.limit = limit
        self.counts = {}
        self.dead = {}

    def deliver(self, db, messages, fault=None):
        messages = list(messages)
        if any(m["messageId"] in self.dead for m in messages):
            raise ValueError("Isolated messages require explicit redrive")
        result = batch_response(db, messages, fault)
        failed = {x["itemIdentifier"] for x in result["batchItemFailures"]}
        for m in messages:
            key = m["messageId"]
            if key in failed:
                self.counts[key] = self.counts.get(key, 0) + 1
                if self.counts[key] >= self.limit:
                    self.dead[key] = m
            else:
                self.counts.pop(key, None)
                self.dead.pop(key, None)
        return result

    def redrive(self, db):
        result = batch_response(db, list(self.dead.values()))
        failed = {x["itemIdentifier"] for x in result["batchItemFailures"]}
        for mid in set(self.dead) - failed:
            self.dead.pop(mid)
            self.counts.pop(mid, None)
        return result
