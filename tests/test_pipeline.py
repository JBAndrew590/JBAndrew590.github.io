import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import pyarrow.parquet as pq
from platform_data.ledger import RULES, RetryLab, batch_response, connect, ingest
from platform_data.export import export

BASE = Path(__file__).resolve().parents[1]
PAY, REF = json.loads((BASE/"docs/example.json").read_text())


def envelope(mid, event):
    return {"messageId": mid, "body": json.dumps(event)}


class Pipeline(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)
        self.db = connect(self.path/"test.sqlite")
        self.addCleanup(self.db.close)

    def send(self, *items):
        return ingest(self.db, [(str(i), item) for i, item in enumerate(items)])

    def balance(self):
        return self.db.execute("SELECT SUM(remaining) FROM balances").fetchone()[0]

    def sql(self, name):
        return self.db.execute((BASE/"platform_data"/(name+".sql")).read_text()).fetchall()

    def test_sale_once(self):
        self.send(PAY)
        self.assertEqual(self.balance(), 8_499_000)

    def test_announcement_example(self):
        results = self.send(PAY, PAY, PAY, REF, REF)
        self.assertEqual([s for s, r in results], ["accepted","duplicate","duplicate","accepted","duplicate"])
        self.assertEqual(self.balance(), 7_999_000)

    def test_replay_other_receipt_time(self):
        self.send(PAY)
        self.assertEqual(self.send(dict(PAY, received_at=REF["received_at"]))[0][0], "duplicate")

    def test_early_arrival_recovery(self):
        self.send(REF, PAY, REF)
        self.assertEqual(self.balance(), 7_999_000)

    def test_exact_full_refund(self):
        self.send(PAY, dict(REF, amount_idr=PAY["amount_idr"]))
        self.assertEqual(self.balance(), 0)

    def test_cumulative_over_refund(self):
        self.send(PAY, REF)
        self.assertEqual(self.send(dict(REF, event_id="R-2", amount_idr=8_000_000))[0][1], "over_refund")
        self.assertEqual(self.balance(), 7_999_000)

    def test_before_commit_crash(self):
        def broken():
            yield "a", PAY
            raise TimeoutError
        with self.assertRaises(TimeoutError):
            ingest(self.db, broken())
        self.assertIsNone(self.balance())
        self.assertEqual(self.send(PAY)[0][0], "accepted")

    def test_after_commit_before_ack(self):
        self.send(PAY)
        new_db = connect(self.path/"test.sqlite")
        try:
            self.assertEqual(ingest(new_db, [("new-id",PAY)])[0][0], "duplicate")
        finally:
            new_db.close()
        self.assertEqual(self.balance(), PAY["amount_idr"])

    def race(self, events):
        def task(e):
            db = connect(self.path/"test.sqlite")
            try:
                return ingest(db, [("m",e)])[0][0]
            finally:
                db.close()
        with ThreadPoolExecutor(max_workers=4) as pool:
            return list(pool.map(task, events))

    def test_concurrent_replays(self):
        result = self.race([PAY]*8)
        self.assertEqual(result.count("duplicate"), 7)
        self.assertEqual(self.balance(), 8_499_000)

    def test_concurrent_refunds(self):
        self.send(PAY)
        result = self.race([dict(REF, amount_idr=5_000_000, event_id=f"R-{i}") for i in range(4)])
        self.assertEqual(result.count("invalid"), 3)
        self.assertEqual(self.balance(), 3_499_000)

    def test_malformed_is_quarantined(self):
        self.assertEqual(batch_response(self.db, [{"messageId":"a", "body":"oops"}]), {"batchItemFailures":[]})
        self.assertIn("oops", self.db.execute("SELECT payload FROM rejects").fetchone()[0])

    def test_retry_only_failed_id(self):
        def fault(mid):
            if mid == "b":
                raise TimeoutError
        result = batch_response(self.db, [envelope("a",PAY), envelope("b",REF)], fault)
        self.assertEqual(result, {"batchItemFailures":[{"itemIdentifier":"b"}]})
        self.assertEqual(self.balance(), 8_499_000)

    def test_unhandled_error_propagates(self):
        with self.assertRaises(ValueError):
            batch_response(self.db, [envelope("a",PAY)], lambda _: int("error"))

    def test_dead_letter_redrive(self):
        q = RetryLab()
        for _ in range(3):
            q.deliver(self.db, [envelope("lost", REF)])
        self.assertEqual(list(q.dead), ["lost"])
        self.send(PAY)
        q.redrive(self.db)
        q.redrive(self.db)
        self.assertFalse(q.dead)
        self.assertEqual(self.balance(), 7_999_000)

    def test_wib_midnight(self):
        self.send(dict(PAY, occurred_at="2026-06-30T17:00:00Z"))
        self.assertEqual(self.sql("analytics")[0][0], "2026-07-01")

    def test_two_refunds_one_sale(self):
        self.send(PAY, REF, dict(REF, event_id="R-2"))
        self.assertEqual(self.sql("cohorts"), [("2026-07-01",1,8_499_000,1_000_000,7_499_000)])
        self.assertEqual(self.sql("analytics")[1][-2:], (-1_000_000,None))

    def test_zero_changes_export(self):
        self.send(PAY)
        self.assertEqual(export(self.db,self.path),1)
        self.assertEqual(export(self.db,self.path),0)

    def test_late_older_event(self):
        self.send(PAY, REF)
        export(self.db,self.path)
        self.send(dict(PAY, order_id="O-2", event_id="P-2", received_at="2026-07-04T19:00:00Z"))
        self.assertEqual(export(self.db,self.path),1)
        self.assertEqual(self.sql("analytics")[0][2],2)
        self.assertEqual(pq.read_table([str(p) for p in self.path.glob("*.parquet")]).num_rows,3)

    def test_crashed_export_is_replayable(self):
        self.send(PAY, REF)
        def crash():
            raise OSError
        with self.assertRaises(OSError):
            export(self.db, self.path, after_write=crash)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM exports").fetchone()[0],0)
        self.assertEqual(export(self.db, self.path),2)
        self.assertEqual(len(list(self.path.glob("*.parquet"))),1)

    def test_rejects_do_not_enter_analytics(self):
        self.send(dict(PAY, amount_idr=-1), dict(PAY, amount_idr=True))
        self.assertEqual(self.sql("analytics"),[])
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM rejects").fetchone()[0],2)


    def test_unchanged_ingestion(self):
        from collections import Counter
        from platform_data.run import generate
        inputs = list(generate(250, Counter()))
        ingest(self.db, inputs)
        before = self.balance()
        self.assertTrue(all(s == "duplicate" for s, _ in ingest(self.db, inputs)))
        self.assertEqual(self.balance(), before)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM events").fetchone(), (260,))

    def test_status_contract(self):
        results = self.send(REF, PAY, PAY, REF, REF, dict(PAY, amount_idr=2),
                            dict(REF, event_id="R-2", amount_idr=8_000_000))
        self.assertEqual([x[0] for x in results],
                         ["retriable","accepted","duplicate","accepted","duplicate","conflict","invalid"])
        self.assertEqual(self.balance(), 7_999_000)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM raw").fetchone(), (7,))
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM pending").fetchone(), (0,))

    def test_pending_key_cannot_change(self):
        self.send(REF, PAY)
        self.assertEqual(self.send(dict(REF, amount_idr=12))[0][0], "conflict")
        self.assertEqual(self.send(REF)[0][0], "accepted")
        self.assertEqual(self.balance(), 7_999_000)

    def test_sibling_survives_redrive(self):
        q = RetryLab()
        good = envelope("m1", PAY)
        bad = envelope("m2", dict(PAY, order_id="O-2", event_id="P-2", amount_idr=900))
        calls = []
        def broken(mid):
            calls.append(mid)
            if mid == "m2":
                raise TimeoutError
        for batch in [[good,bad], [bad], [bad]]:
            response = q.deliver(self.db, batch, broken)
            self.assertEqual(response["batchItemFailures"], [{"itemIdentifier":"m2"}])
        self.assertEqual(calls, ["m1","m2","m2","m2"])
        self.assertEqual(self.balance(), 8_499_000)
        with self.assertRaises(ValueError):
            q.deliver(self.db, [bad])
        q.redrive(self.db)
        q.redrive(self.db)
        self.assertEqual(self.balance(), 8_499_900)
        self.assertFalse(q.dead)

    def test_unhandled_batch_redelivers_committed_sibling(self):
        messages = [envelope("m1",PAY), envelope("m2",REF)]
        def fatal(mid):
            if mid == "m2":
                raise RuntimeError
        with self.assertRaises(RuntimeError):
            batch_response(self.db, messages, fatal)
        self.assertEqual(self.balance(), 8_499_000)
        self.assertEqual(batch_response(self.db, messages)["batchItemFailures"], [])
        self.assertEqual(self.balance(), 7_999_000)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM receipts WHERE status='duplicate'").fetchone(), (1,))

    def test_orphan_stays_isolated_without_parent(self):
        q = RetryLab()
        for _ in range(3):
            q.deliver(self.db, [envelope("orphan",REF)])
        q.redrive(self.db)
        self.assertIn("orphan", q.dead)
        self.assertEqual(self.db.execute("SELECT attempts FROM pending").fetchone(), (4,))
        self.assertIsNone(self.balance())

    def test_checkpoint_survives_interrupted_second_part(self):
        self.send(PAY)
        self.assertEqual(export(self.db, self.path), 1)
        self.send(REF)
        def crash():
            raise OSError
        with self.assertRaises(OSError):
            export(self.db, self.path, after_write=crash)
        path, high = self.db.execute("SELECT name, high FROM exports").fetchone()
        self.assertEqual((pq.read_table(path).num_rows, high), (1,1))
        self.assertEqual(export(self.db, self.path),1)
        self.assertEqual(export(self.db, self.path),0)
        self.assertEqual(self.db.execute("SELECT high FROM exports ORDER BY high").fetchall(),[(1,),(2,)])

    def test_corrupt_part_never_advances(self):
        self.send(PAY)
        def corrupt():
            next(self.path.glob("*.parquet")).write_bytes(b"broken")
        with self.assertRaises((OSError, ValueError)):
            export(self.db, self.path, after_write=corrupt)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM exports").fetchone(), (0,))
        self.assertEqual(export(self.db, self.path),1)

    def test_late_refund_revises_reporting_dates(self):
        self.send(PAY)
        export(self.db, self.path)
        self.send(dict(REF, received_at="2026-08-04T12:00:00Z"))
        self.assertEqual(export(self.db, self.path),1)
        self.assertEqual(self.sql("daily"), [
            ("2026-07-01",1,8499000,0,8499000,8499000),
            ("2026-07-03",0,0,500000,-500000,None)])
        self.assertEqual(self.sql("cohorts")[0][-1],7999000)

    def test_sql_fanout_rejected(self):
        from platform_data.run import reconcile
        self.send(PAY, REF, dict(REF,event_id="R-2"))
        cursor = self.db.execute("""
            SELECT COUNT(*) orders, SUM(p.amount_idr) gross_idr,
            SUM(r.amount_idr) refunds_idr, SUM(p.amount_idr-r.amount_idr) net_idr
            FROM events p JOIN events r ON p.event_id=r.payment_id""")
        wrong = dict(zip((col[0] for col in cursor.description), cursor.fetchone()))
        self.assertEqual(wrong["gross_idr"],16998000)
        with self.assertRaises(RuntimeError):
            reconcile([wrong],1,{"gross":8499000,"returned":1000000})

    def test_immutable_business_key_across_transport_retries(self):
        from platform_data.checkout import from_checkout
        def adapt(t):
            return from_checkout(operation_id="P-1", order_id="O-1", sku="Orbit",
                                 amount_idr=8499000, occurred_at=PAY["occurred_at"],
                                 received_at=t, event_type="payment")
        original = adapt(PAY["received_at"])
        self.assertEqual(original,PAY)
        self.assertEqual(ingest(self.db,[("d1",original),("d2",adapt(REF["received_at"]))]),
                         [("accepted",None),("duplicate",None)])

    def test_simultaneous_changed_amount(self):
        self.assertCountEqual(self.race([PAY, dict(PAY,amount_idr=123)]), ["accepted","conflict"])
        self.assertIn(self.balance(), (123,8499000))

    def test_integer_average_rounds_half_up(self):
        self.send(PAY, dict(PAY,amount_idr=8499001,event_id="P-2",order_id="O-2"))
        self.assertEqual(self.sql("daily")[0][-1],8499001)

    def test_utc_date_straddles_jakarta_midnight(self):
        self.send(dict(PAY,occurred_at="2026-06-30T16:59:59Z"),
                  dict(PAY,occurred_at="2026-06-30T17:00:00Z",event_id="P-2",order_id="O-2"))
        self.assertEqual([x[0] for x in self.sql("daily")], ["2026-06-30","2026-07-01"])

    def test_unique_index_stops_bypass(self):
        import sqlite3
        self.send(PAY)
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.execute("""INSERT INTO events SELECT seq+1,event_id,order_id,event_type,
                amount_idr,currency,product,occurred_at,payment_id,version,received_at,day FROM events""")


# Every named contract rule must have its own negative fixture.
CASES = {
    "schema": ([], {}),
    "version": ([], dict(PAY,version=2)),
    "event_id": ([], dict(PAY,event_id=[])),
    "order_id": ([], dict(PAY,order_id="Z-9")),
    "event_type": ([], dict(PAY,event_type="sale")),
    "amount_type": ([], dict(PAY,amount_idr=True)),
    "amount_range": ([], dict(PAY,amount_idr=0)),
    "currency": ([], dict(PAY,currency="USD")),
    "product": ([], dict(PAY,product="unknown")),
    "occurred_at": ([], dict(PAY,occurred_at="2026-02-30T08:00:00Z")),
    "received_at": ([], dict(PAY,received_at="local")),
    "clock": ([], dict(PAY,received_at="2026-06-20T00:00:00Z")),
    "payment_reference": ([], dict(REF,payment_id=None)),
    "conflict": ([PAY], dict(PAY,amount_idr=1)),
    "second_payment": ([PAY], dict(PAY,event_id="P-2")),
    "missing_payment": ([], REF),
    "order_mismatch": ([PAY], dict(REF,order_id="O-2")),
    "product_mismatch": ([PAY], dict(REF,product="Nova")),
    "refund_clock": ([PAY], dict(REF,occurred_at="2026-05-01T03:00:00Z")),
    "over_refund": ([PAY], dict(REF,amount_idr=8_499_001))
}


def case(rule):
    def test(self):
        initial, bad = CASES[rule]
        self.send(*initial)
        before = self.balance()
        self.assertEqual(self.send(bad)[0][1],rule)
        self.assertEqual(self.balance(),before)
    return test


for key in RULES:
    setattr(Pipeline, "test_rule_"+key, case(key))
