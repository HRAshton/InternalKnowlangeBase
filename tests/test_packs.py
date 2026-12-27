import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from uuid import uuid4
from gateway.context_store import Store, SCHEMA, now
from gateway.packs import engineering_pack, load_pack, ROOT
from gateway.migrations import DB_SCHEMA_VERSION
from scripts.manage_db import snapshot

class PackTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/"db.sqlite3"

    def test_research_lifecycle(self):
        pack=load_pack(ROOT/"packs"/"research")
        store=Store(self.path,pack)
        source="source:demo/paper1"
        question="question:demo/Q1"
        finding="finding:demo/F1"
        self.assertEqual(store.observe([source],question)["new"],1)
        store.commit([dict(id=source,kind="source",status="indexed",summary="Paper on evidence",
                           evidence=["paper1:abstract"],checked_at=now(),expected_revision=1)])
        sid=str(uuid4())
        store.checkpoint(sid,question,"investigate",{"phase":"analysis"},0)
        packet=store.prepare(question,"evidence",generic=True,session_id=sid)
        self.assertEqual(packet["target"],question)
        self.assertIn(source,[r["id"] for r in packet["items"]])
        delta=store.prepare(question,"evidence",generic=True,known_revisions={source:2},session_id=sid)
        self.assertNotIn(source,[r["id"] for r in delta["items"]])
        self.assertGreaterEqual(delta["known_omitted"],1)
        store.commit([dict(id=source,kind="source",status="indexed",summary="Updated evidence",
                           evidence=["paper1:v2"],checked_at=now(),expected_revision=2)])
        self.assertIn(source,[r["id"] for r in store.prepare(question,"evidence",
                      known_revisions={source:2},generic=True)["items"]])
        receipt=dict(run_id=sid,target=question,outcome="complete",summary="Evidence checked",
                     evidence=["paper1:v2"],limitations=[],finding_refs=[finding],rejected_hypotheses=[])
        record=dict(id=finding,kind="finding",status="verified",summary="Supported claim",
                    evidence=["paper1:v2"],checked_at=now(),refs=[source,question],expected_revision=0)
        result=store.commit([record],sid,1,receipt)
        self.assertEqual(result["run_id"],"run:"+sid)
        self.assertTrue(store.commit([record],sid,1,receipt)["replayed"])
        self.assertEqual(json.loads(store.read("run:"+sid)["text"]),receipt)
        with self.assertRaises(ValueError):
            store.prepare(question,session_id=sid)
        with self.assertRaises(ValueError):
            store.observe(["repo:demo/invalid"],question)
        with self.assertRaises(RuntimeError):
            Store(self.path,engineering_pack())

    def test_unversioned_database_adoption_and_refusal(self):
        with sqlite3.connect(self.path) as conn:
            conn.executescript(SCHEMA)
            conn.execute("INSERT INTO discoveries VALUES (?,?)",("repo:demo/ws/one","ticket:demo/T1"))
        with self.assertRaises(RuntimeError):
            Store(self.path,load_pack(ROOT/"packs"/"research"))
        with sqlite3.connect(self.path) as conn:
            self.assertEqual(conn.execute("PRAGMA user_version").fetchone()[0],0)
            self.assertEqual(conn.execute("SELECT count(*) FROM discoveries").fetchone()[0],1)
        Store(self.path)
        Store(self.path)
        with sqlite3.connect(self.path) as conn:
            self.assertEqual(conn.execute("PRAGMA user_version").fetchone()[0],DB_SCHEMA_VERSION)
            self.assertEqual(conn.execute("SELECT count(*) FROM discoveries").fetchone()[0],1)
            self.assertEqual(dict(conn.execute("SELECT key,value FROM kb_metadata"))["pack_id"],"engineering")
            conn.execute("PRAGMA user_version=999")
        with self.assertRaises(RuntimeError):
            Store(self.path)
        with sqlite3.connect(self.path) as conn:
            self.assertEqual(conn.execute("PRAGMA user_version").fetchone()[0],999)

    def test_unrecognized_database_untouched(self):
        with sqlite3.connect(self.path) as conn:
            conn.execute("CREATE TABLE unrelated (value TEXT)")
            conn.execute("INSERT INTO unrelated VALUES ('preserve')")
        with self.assertRaises(RuntimeError):
            Store(self.path)
        with sqlite3.connect(self.path) as conn:
            self.assertEqual(conn.execute("SELECT value FROM unrelated").fetchone()[0],"preserve")
            self.assertEqual(conn.execute("PRAGMA user_version").fetchone()[0],0)

    def test_backup_restore_no_clobber(self):
        store=Store(self.path)
        store.observe(["repo:demo/ws/one"],"")
        backup=self.path.with_name("snapshot.sqlite3")
        restored=self.path.with_name("restored.sqlite3")
        snapshot(self.path,backup)
        snapshot(backup,restored)
        self.assertEqual(Store(restored).stats(),store.stats())
        with self.assertRaises(FileExistsError):
            snapshot(self.path,backup)
        with self.assertRaises(FileNotFoundError):
            snapshot(self.path.with_name("missing.sqlite3"),restored.with_name("new.sqlite3"))

    def test_pack_manifest_rejects_invalid_definitions(self):
        import shutil
        root=Path(self.tmp.name)/"custom"
        shutil.copytree(ROOT/"packs"/"research",root)
        manifest=root/"pack.toml"
        original=manifest.read_text()
        for invalid in (original.replace('prefix = "experiment"','prefix = "source"'),
                        original.replace('skills/bootstrap.md','../outside.md'),
                        original.replace('freshness_days = 90','freshness_days = 0')):
            manifest.write_text(invalid)
            with self.assertRaises(ValueError):
                load_pack(root)

if __name__=="__main__":
    unittest.main()
