"""Exercise migration from the exact historical PR #1 implementation."""
import importlib
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
from uuid import uuid4

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from gateway.context_store import Store, now
from gateway.migrations import DB_SCHEMA_VERSION

PR1="49399fd6b18c074be27163d06aac405a473ec260"
TABLES=("records","history","links","search_index","sessions","discoveries")

def contents(path):
    with sqlite3.connect(path) as db:
        return {t:sorted(db.execute("SELECT * FROM "+t).fetchall(),key=repr) for t in TABLES}

def main():
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp)
        old=root/"pr1_gateway"
        old.mkdir()
        (old/"__init__.py").touch()
        for file in ("context_store.py","policy.py"):
            (old/file).write_bytes(subprocess.check_output(
                ["git","show",PR1+":gateway/"+file],cwd=ROOT))
        sys.path.insert(0,tmp)
        old_store=importlib.import_module("pr1_gateway.context_store").Store
        path=root/"production.sqlite3"
        before=old_store(path)
        repo="repo:demo/ws/ledger"
        ticket="ticket:demo/DEMO-1"
        pending="repo:demo/ws/new"
        finding="finding:demo/F1"
        before.observe([repo,pending],ticket)
        profile=dict(id=repo,kind="repository",status="indexed",summary="Ledger refund",
                     body="original body",evidence=["repo@abc:README.md"],refs=[ticket],
                     checked_at=now(),source_revision="abc",expected_revision=1)
        before.commit([profile])
        before.commit([profile|{"body":"revised body","expected_revision":2}])
        sid=str(uuid4())
        open_id=str(uuid4())
        before.checkpoint(sid,ticket,"investigate",{"phase":"analysis"},0)
        before.checkpoint(open_id,ticket,"investigate",{"phase":"resume here"},0)
        receipt=dict(run_id=sid,ticket=ticket,outcome="complete",summary="Verified",
                     evidence=["repo@abc:README.md"],limitations=[],
                     finding_refs=[finding],rejected_hypotheses=["HTTP retry"])
        records=[dict(id=finding,kind="finding",status="hypothesis",summary="Kafka retry",
                      refs=[repo,ticket],expected_revision=0)]
        before.commit(records,sid,1,receipt)
        prior=contents(path)
        with sqlite3.connect(path) as db:
            assert db.execute("PRAGMA user_version").fetchone()[0]==0
        after=Store(path)
        assert contents(path)==prior, "Migration changed existing rows"
        assert after.read(repo,revision=2)["text"]=="original body"
        assert after.read(repo,revision=3)["text"]=="revised body"
        assert after.search(kind="repository",status="pending")["items"][0]["id"]==pending
        assert after.search(query="Ledger")["items"][0]["id"]==repo
        assert after.resume(open_id)["items"][0]["value"]=="resume here"
        assert after.commit(records,sid,1,receipt)["replayed"]
        assert json.loads(after.read("run:"+sid)["text"])==receipt
        Store(path)
        assert contents(path)==prior, "Repeated startup modified existing rows"
        with sqlite3.connect(path) as db:
            assert db.execute("PRAGMA user_version").fetchone()[0]==DB_SCHEMA_VERSION
        # Existing session can still advance and writes use the original IDs.
        assert after.checkpoint(open_id,ticket,"investigate",{"phase":"continued"},1)["revision"]==2
        assert after.commit([profile|{"body":"post upgrade","expected_revision":3}])["revisions"]==[4]
        print("PR #1 upgrade: existing records, history, FTS, links, sessions, discoveries and receipt replay preserved.")

if __name__=="__main__":
    main()
