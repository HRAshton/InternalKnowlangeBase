import json
import os
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from gateway.context_store import Store, now
from gateway.inspection import relations
from gateway.policy import configured_ui_token

class ProductionTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/"context.sqlite3"
        self.store=Store(self.path)

    def test_v2_migration_backup_failure_is_atomic(self):
        with sqlite3.connect(self.path) as db:
            db.execute("DROP TABLE typed_links")
            db.execute("PRAGMA user_version=2")
        self.store=None
        blocked=self.path.parent/"migration-backups"
        blocked.write_text("not a directory")
        with self.assertRaises(OSError):
            Store(self.path)
        with sqlite3.connect(self.path) as db:
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0],2)
            self.assertFalse(db.execute("SELECT 1 FROM sqlite_master WHERE name='typed_links'").fetchone())
        blocked.unlink()
        self.store=Store(self.path)
        backups=list(blocked.glob("*.sqlite3"))
        self.assertEqual(len(backups),1)
        self.assertEqual(backups[0].stat().st_mode & 0o077,0)
        with sqlite3.connect(backups[0]) as db:
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0],2)
        with sqlite3.connect(self.path) as db:
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0],3)

    def test_distinct_ui_credentials_opt_in(self):
        token=b"a"*64
        with patch.dict(os.environ,{},clear=True):
            self.assertIsNone(configured_ui_token(token))
        with patch.dict(os.environ,{"KB_ENABLE_UI":"true","KB_UI_TOKEN":"b"*64},clear=True):
            self.assertEqual(configured_ui_token(token),b"b"*64)
        for bad in ({"KB_ENABLE_UI":"true"},{"KB_ENABLE_UI":"true","KB_UI_TOKEN":"a"*64},
                    {"KB_ENABLE_UI":"true","KB_UI_TOKEN":"invalid"},{"KB_ENABLE_UI":"typo"}):
            with patch.dict(os.environ,bad,clear=True):
                with self.assertRaises(ValueError):
                    configured_ui_token(token)

    def test_typed_links_revision_history_and_ranking(self):
        case="ticket:demo/T1"
        plain="repo:demo/ws/aaa"
        typed="repo:demo/ws/zzz"
        base=dict(kind="repository",status="indexed",summary="Fixture",refs=[case],
                  checked_at=now(),evidence=["fixture"],expected_revision=0)
        self.store.commit([base|{"id":plain},base|{"id":typed,
            "relations":[{"target":case,"type":"affects"}]}])
        result=self.store.search(anchor=case,kind="repository")
        self.assertEqual(result["items"][0]["id"],typed)
        self.assertEqual(json.loads(self.store.read(plain,field="relations")["text"]),
                         [{"target":case,"type":"related_to"}])
        self.assertEqual(json.loads(self.store.read(typed,revision=1,field="relations")["text"]),
                         [{"target":case,"type":"affects"}])
        self.assertEqual(relations(self.store,typed)["items"][0]["type"],"affects")
        self.store.commit([base|{"id":typed,"expected_revision":1}])
        self.assertEqual(relations(self.store,typed)["items"][0]["type"],"affects")
        self.store.commit([base|{"id":typed,"expected_revision":2,"relations":[]}])
        self.assertEqual(relations(self.store,typed)["items"][0]["type"],"related_to")
        self.assertEqual(json.loads(self.store.read(typed,revision=2,field="relations")["text"])[0]["type"],"affects")
        with self.assertRaises(ValueError):
            self.store.commit([base|{"id":typed,"expected_revision":3,"relations":[{"target":case,"type":"invalid"}]}])
        self.assertEqual(self.store.expand([typed])["items"][0]["revision"],3)

    def test_current_relations_match_pinned_revision_during_concurrent_commit(self):
        rid="repo:demo/ws/concurrent"
        # Reverse order deliberately: the old live projection sorted annotations,
        # while the immutable snapshot preserved their original array order.
        targets=[f"ticket:demo/T{i:02}-"+("x"*36) for i in reversed(range(8))]
        base=dict(id=rid,kind="repository",status="indexed",summary="Concurrent fixture",
                  refs=targets,evidence=["fixture"],checked_at=now(),expected_revision=0)
        first_edges=[{"target":target,"type":"affects"} for target in targets]
        next_edges=[{"target":target,"type":"modifies"} for target in targets]
        self.store.commit([base|{"relations":first_edges}])
        expected=self.store.read(rid,revision=1,field="relations")["text"]
        self.assertEqual(self.store.read(rid,field="relations")["text"],expected)
        writer=Store(self.path)
        original_loads=json.loads
        interleaved=False

        def decode_then_commit(*args,**kwargs):
            nonlocal interleaved
            value=original_loads(*args,**kwargs)
            if not interleaved:
                # The SELECT has returned its row, but the reader has not yet
                # assembled its response. Commit through a separate connection.
                interleaved=True
                writer.commit([base|{"expected_revision":1,"relations":next_edges}])
            return value

        with patch("gateway.context_store.json.loads",side_effect=decode_then_commit):
            first=self.store.read(rid,field="relations",max_tokens=256)
        self.assertTrue(interleaved)
        self.assertEqual(first["revision"],1)
        self.assertIsNotNone(first["next_offset"])
        text=first["text"]
        cursor=first["next_offset"]
        while cursor is not None:
            part=self.store.read(rid,field="relations",revision=1,offset=cursor,max_tokens=256)
            self.assertEqual(part["revision"],1)
            text+=part["text"]
            cursor=part["next_offset"]
        self.assertEqual(text,expected)
        self.assertEqual(json.loads(text),first_edges)
        latest=self.store.read(rid,field="relations")
        self.assertEqual(latest["revision"],2)
        self.assertEqual(json.loads(latest["text"]),next_edges)

    def test_stale_revision_is_not_omitted(self):
        case="ticket:demo/T1"
        rid="repo:demo/ws/one"
        record=dict(id=rid,kind="repository",status="indexed",summary="Fixture",
                    refs=[case],evidence=["fixture"],checked_at="2000-01-01T00:00:00Z",expected_revision=0)
        self.store.commit([record])
        response=self.store.prepare(case,known_revisions={rid:1},generic=True)
        self.assertEqual(response["known_omitted"],0)
        self.assertEqual(response["items"][0]["freshness"],"review_due")
        self.store.commit([record|{"checked_at":now(),"expected_revision":1}])
        response=self.store.prepare(case,known_revisions={rid:2},generic=True)
        self.assertEqual(response["known_omitted"],1)
        self.assertEqual(response["items"],[])

if __name__=="__main__":
    unittest.main()
