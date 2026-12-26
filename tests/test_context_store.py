import json
import tempfile
import unittest
from pathlib import Path
from uuid import uuid4

from gateway.context_store import Store, size, now, page

TICKET = "ticket:demo/DEMO-1"
REPO = "repo:demo/ws/ledger"
FINDING = "finding:00000000-0000-4000-8000-000000000001"

def record(rid=REPO, expected=0, **kwargs):
    return dict(id=rid,kind="repository",status="indexed",
                summary="Ledger refund Kafka consumer",digest="Payment processing",
                tags=["refund-worker","kafka"],refs=[TICKET],
                evidence=["demo/ws/ledger@abc:README.md"],checked_at=now(),
                source_revision="abc",expected_revision=expected) | kwargs

class ContextTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.path=Path(self.tmp.name)/"db.sqlite3"
        self.s=Store(self.path)

    def tearDown(self):
        self.tmp.cleanup()

    def test_discovery_deduplicates_and_never_overwrites(self):
        self.assertEqual(self.s.observe([REPO,REPO],"")["new"],1)
        self.assertEqual(self.s.observe([REPO],TICKET)["new"],0)
        self.assertEqual(self.s.search(kind="repository",status="pending")["items"][0]["revision"],1)
        self.s.commit([record(expected=1)])
        self.s.observe([REPO],"pr:demo/ws/ledger/3@abc")
        row=self.s.expand([REPO])["items"][0]
        self.assertEqual(row["status"],"indexed")
        self.assertEqual(row["revision"],2)
        self.assertEqual(self.s.search(anchor="pr:demo/ws/ledger/3@abc")["items"][0]["id"],REPO)
        self.assertEqual(self.s.stats()["repository_status"],{"indexed":1})

    def test_search_and_progressive_context(self):
        self.s.commit([record(body="Данные evidence " * 500)])
        p=self.s.search(query="Kafka",max_tokens=800)
        self.assertEqual(p["items"][0]["id"],REPO)
        self.assertNotIn("body",p["items"][0])
        self.assertNotIn("digest",p["items"][0])
        self.assertLessEqual(size(p),800)
        self.assertIn("digest",self.s.expand([REPO])["items"][0])
        self.assertEqual(self.s.prepare(TICKET,"Kafka")["items"][0]["id"],REPO)
        chunks=[]
        offset=0
        while offset is not None:
            chunk=self.s.read(REPO,offset,512,revision=1)
            self.assertLessEqual(size(chunk),512)
            chunks.append(chunk["text"])
            offset=chunk["next_offset"]
        self.assertEqual("".join(chunks),"Данные evidence " * 500)
        self.s.commit([record(expected=1,body="changed")])
        self.assertEqual(self.s.read(REPO,revision=1)["text"][:6],"Данные")

    def test_two_hop_preparation(self):
        self.s.commit([record(body="unrelated",refs=[])])
        ticket="ticket:demo/DEMO-OLD"
        self.s.commit([dict(id=ticket,kind="ticket",status="observed",summary="Zebra anomaly",
                            refs=[REPO],expected_revision=0)])
        ids=[i["id"] for i in self.s.prepare(TICKET,"Zebra anomaly")["items"]]
        self.assertIn(REPO,ids)
        self.assertIn(ticket,ids)

    def test_budget_continuation_and_large_inventory(self):
        for i in range(0,650,50):
            self.s.observe([f"repo:demo/ws/repo-{j:04}" for j in range(i,i+50)],"")
        all_ids=[]
        offset=0
        while offset is not None:
            p=self.s.search(kind="repository",offset=offset,max_tokens=900,limit=100)
            self.assertLessEqual(size(p),900)
            self.assertTrue(p["items"])
            all_ids.extend(i["id"] for i in p["items"])
            offset=p["next_offset"]
        self.assertEqual(len(all_ids),650)
        self.assertEqual(len(set(all_ids)),650)
        huge=record("repo:demo/ws/"+"x"*150)
        self.s.commit([huge])
        p=self.s.expand([huge["id"]],max_tokens=256)
        self.assertEqual(p["next_offset"],0)
        self.assertGreater(p["required_budget"],256)

    def test_page_absolute_offset_budget(self):
        items = [{"value": "x" * 280} for _ in range(3)]
        for base in (9, 99, 999):
            with self.subTest(base=base):
                exact = size({"items": items[:1], "next_offset": base + 1})
                fits = page(items, exact, base_offset=base)
                self.assertEqual(fits["items"], items[:1])
                self.assertEqual(fits["next_offset"], base + 1)
                self.assertEqual(size(fits), exact)
                too_small = page(items, exact - 1, base_offset=base)
                self.assertEqual(too_small["items"], [])
                self.assertEqual(too_small["next_offset"], base)
                self.assertEqual(too_small["required_budget"], exact)
                self.assertLessEqual(size(too_small), exact - 1)
        # Existing in-memory callers retain their original offset semantics.
        self.assertEqual(page(items, 1000, offset=1, limit=1)["next_offset"], 2)
        self.assertIsNone(page(items[-1:], 1000, base_offset=9)["next_offset"])

    def test_inventory_absolute_offset_boundary(self):
        self.s.observe([f"repo:demo/ws/paginated-{i:03}" for i in range(12)], "")
        # Long summaries make a one-item page exceed the minimum 256-byte budget.
        for i in range(12):
            self.s.commit([record(f"repo:demo/ws/paginated-{i:03}", expected=1,
                                  summary="x" * 180)])
        first = self.s.search(kind="repository", offset=9, limit=1)
        exact = size(first)
        self.assertEqual(first["next_offset"], 10)
        self.assertGreater(exact, 256)
        self.assertEqual(self.s.search(kind="repository", offset=9, limit=1,
                                       max_tokens=exact), first)
        blocked = self.s.search(kind="repository", offset=9, limit=1,
                                max_tokens=exact - 1)
        self.assertEqual(blocked["items"], [])
        self.assertEqual(blocked["next_offset"], 9)
        self.assertEqual(blocked["required_budget"], exact)
        self.assertLessEqual(size(blocked), exact - 1)
        end = self.s.search(kind="repository", offset=11, limit=1)
        self.assertIsNone(end["next_offset"])

    def test_sessions_absolute_offset_boundary(self):
        scope = "ticket:demo/" + "A" * 140
        for _ in range(12):
            self.s.checkpoint(str(uuid4()), scope, "investigate", {}, 0)
        first = self.s.sessions(scope, "investigate", offset=9)
        expected = {"items": first["items"][:1], "next_offset": 10}
        exact = size(expected)
        self.assertGreater(exact, 256)
        self.assertEqual(self.s.sessions(scope, "investigate", offset=9,
                                         max_tokens=exact), expected)
        blocked = self.s.sessions(scope, "investigate", offset=9,
                                  max_tokens=exact - 1)
        self.assertEqual(blocked["items"], [])
        self.assertEqual(blocked["next_offset"], 9)
        self.assertEqual(blocked["required_budget"], exact)
        self.assertLessEqual(size(blocked), exact - 1)
        self.assertIsNone(self.s.sessions(scope, "investigate", offset=11)["next_offset"])

    def test_atomic_conflict_and_history(self):
        self.s.commit([record(body="first")])
        other=record("repo:demo/ws/other")
        with self.assertRaises(ValueError):
            self.s.commit([other,record(body="stale")])
        self.assertTrue(self.s.expand([other["id"]])["items"][0]["missing"])
        self.s.commit([record(expected=1,body="second")])
        self.assertEqual(self.s.read(REPO,revision=1)["text"],"first")

    def test_checkpoint_receipt_replay_and_rollback(self):
        sid=str(uuid4())
        self.s.checkpoint(sid,TICKET,"investigate",{"phase":"discover","pending":["check PR"]},0)
        with self.assertRaises(ValueError):
            self.s.checkpoint(sid,TICKET,"investigate",{},0)
        self.assertEqual(self.s.resume(sid)["session"]["revision"],1)
        self.assertEqual(self.s.sessions(TICKET,"investigate")["items"][0]["id"],sid)
        receipt=dict(run_id=sid,ticket=TICKET,outcome="partial",summary="Check refund",
                     evidence=[],limitations=["source unavailable"],finding_refs=[FINDING],rejected_hypotheses=["HTTP"])
        with self.assertRaises(ValueError):
            self.s.commit([record()],sid,1,receipt)
        self.assertTrue(self.s.expand([REPO])["items"][0]["missing"])
        finding=dict(id=FINDING,kind="finding",status="hypothesis",summary="Kafka retry",
                     refs=[TICKET,REPO],expected_revision=0)
        result=self.s.commit([record(),finding],sid,1,receipt)
        self.assertEqual(result["run_id"],"run:"+sid)
        self.assertTrue(self.s.commit([record(),finding],sid,1,receipt)["replayed"])
        with self.assertRaises(ValueError):
            self.s.commit([],sid,1,receipt|{"summary":"changed"})
        self.assertTrue(self.s.resume(sid)["session"]["finalized"])
        stored=json.loads(self.s.read("run:"+sid,max_tokens=4000)["text"])
        self.assertEqual(stored,receipt)
        self.assertEqual(Store(self.path).search(anchor=TICKET,kind="run")["items"][0]["id"],"run:"+sid)

    def test_verified_requires_evidence(self):
        with self.assertRaises(ValueError):
            self.s.commit([dict(id=REPO,kind="repository",status="indexed",summary="Unverified",expected_revision=0)])
        with self.assertRaises(ValueError):
            self.s.observe(["../secrets"],TICKET)

if __name__=="__main__":
    unittest.main()
