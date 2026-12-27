import sqlite3
import tempfile
import unittest
from pathlib import Path
from uuid import uuid4
from gateway.context_store import Store, now
from gateway.inspection import overview, history, relations
from gateway.metrics import Metrics, instrument

class ObservabilityTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/"db.sqlite3"
        self.store=Store(self.path)

    def test_metrics_aggregate_and_privacy(self):
        @instrument(lambda:self.store)
        def sample(secret):
            if secret=="fail": raise ValueError("sensitive failure")
            return '{"items":[{"id":"secret-record"}],"known_omitted":3}'
        sample("sensitive request")
        with self.assertRaises(ValueError): sample("fail")
        row=Metrics(self.store).report()["tools"][0]
        self.assertEqual(row["tool"],"sample")
        self.assertEqual(row["calls"],2)
        self.assertEqual(row["errors"],1)
        self.assertEqual(row["known_omitted"],3)
        self.assertEqual(row["returned_items"],1)
        self.assertGreater(row["request_bytes"],0)
        self.assertGreater(row["response_bytes"],0)
        self.assertNotIn("secret-record",str(row))
        self.assertNotIn("sensitive",str(row))
        self.assertEqual(Metrics(Store(self.path)).report()["tools"],[row])

    def test_metrics_failure_does_not_change_result(self):
        @instrument(lambda:None)
        def sample():
            return "result"
        self.assertEqual(sample(),"result")

    def test_inspection_and_v1_upgrade(self):
        repo="repo:demo/ws/one"
        ticket="ticket:demo/T1"
        self.store.observe([repo],ticket)
        self.store.commit([dict(id=repo,kind="repository",status="indexed",summary="<script>literal</script>",
            evidence=["fixture"],checked_at=now(),refs=[ticket],expected_revision=1)])
        sid=str(uuid4())
        self.store.checkpoint(sid,ticket,"investigate",{"phase":"open"},0)
        with sqlite3.connect(self.path) as db:
            old={t:db.execute("SELECT * FROM "+t).fetchall() for t in ("records","history","links","discoveries","sessions","search_index")}
            db.execute("DROP TABLE typed_links")
            db.execute("DROP TABLE kb_tool_metrics")
            db.execute("PRAGMA user_version=1")
        self.store=Store(self.path)
        with sqlite3.connect(self.path) as db:
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0],3)
            for t,rows in old.items(): self.assertEqual(db.execute("SELECT * FROM "+t).fetchall(),rows)
        self.assertEqual(overview(self.store)["schema"],3)
        self.assertEqual(history(self.store,repo)["items"][0]["summary"],"<script>literal</script>")
        self.assertEqual(len(relations(self.store,repo)["items"]),2)
        self.assertEqual(Metrics(self.store).report()["tools"],[])
        backups=list((self.path.parent/"migration-backups").glob("*.sqlite3"))
        self.assertEqual(len(backups),1)
        with sqlite3.connect(backups[0]) as db:
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0],1)
            for t,rows in old.items(): self.assertEqual(db.execute("SELECT * FROM "+t).fetchall(),rows)
        Store(self.path)
        self.assertEqual(len(list((self.path.parent/"migration-backups").glob("*.sqlite3"))),1)

if __name__=="__main__":
    unittest.main()
