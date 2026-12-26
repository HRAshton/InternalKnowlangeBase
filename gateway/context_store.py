"""Structured memory with local FTS, revision guards and bounded retrieval.

No network access. All content is approved, agent-derived data, not source mirrors.
"""
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
import hashlib
import json
import re
import sqlite3
from uuid import UUID

KINDS = ("repository", "ticket", "pr", "finding", "run")
PREFIX = dict(repository="repo", ticket="ticket", pr="pr", finding="finding", run="run")
STATUSES = {
    "repository": {"pending", "indexed", "partial", "failed", "inaccessible", "stale"},
    "ticket": {"observed", "verified", "partial", "stale"},
    "pr": {"observed", "verified", "partial", "failed", "stale"},
    "finding": {"hypothesis", "verified", "stale", "disputed", "superseded"},
    "run": {"complete", "partial", "blocked", "failed", "no_new_knowledge"},
}
ID_RE = re.compile(r"^[a-z]+:[A-Za-z0-9][A-Za-z0-9._/@:+~-]{0,179}$")
MAX_BODY = 16000
MAX_BATCH = 25
SCHEMA = """
CREATE TABLE IF NOT EXISTS records (
    id TEXT PRIMARY KEY, kind TEXT NOT NULL, status TEXT NOT NULL,
    revision INTEGER NOT NULL, updated_at TEXT NOT NULL,
    checked_at TEXT NOT NULL, source_revision TEXT NOT NULL,
    summary TEXT NOT NULL, digest TEXT NOT NULL, body TEXT NOT NULL,
    tags TEXT NOT NULL, refs TEXT NOT NULL, evidence TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS record_kind_status ON records(kind,status,id);
CREATE TABLE IF NOT EXISTS history (
    id TEXT NOT NULL, revision INTEGER NOT NULL, snapshot TEXT NOT NULL,
    PRIMARY KEY(id,revision)
);
CREATE TABLE IF NOT EXISTS links (
    source TEXT NOT NULL, target TEXT NOT NULL, PRIMARY KEY(source,target)
);
CREATE INDEX IF NOT EXISTS links_target ON links(target,source);
CREATE VIRTUAL TABLE IF NOT EXISTS search_index USING fts5(
    id UNINDEXED, identity, summary, digest, body, tags, refs,
    tokenize='unicode61'
);
CREATE TABLE IF NOT EXISTS sessions (
    id TEXT PRIMARY KEY, scope TEXT NOT NULL, mode TEXT NOT NULL,
    revision INTEGER NOT NULL, state TEXT NOT NULL,
    updated_at TEXT NOT NULL, finalized INTEGER NOT NULL DEFAULT 0,
    commit_hash TEXT
);
CREATE INDEX IF NOT EXISTS sessions_scope ON sessions(scope,mode,finalized,updated_at);
CREATE TABLE IF NOT EXISTS discoveries (
    repo TEXT NOT NULL, source TEXT NOT NULL, PRIMARY KEY(repo,source)
);
"""

def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")

def dumps(value):
    # ASCII JSON with compact separators: conservative payload-size proxy for
    # byte-tokenizing models. Not a provider-specific token count.
    return json.dumps(value, ensure_ascii=True, separators=(",", ":"), sort_keys=True)

def size(value):
    return len(dumps(value).encode("ascii"))

def bounded(value, budget):
    if not 256 <= budget <= 16000:
        raise ValueError("max_tokens must be 256..16000 (conservative JSON byte budget)")
    if size(value) > budget:
        raise ValueError("Response exceeds budget; request a larger budget or smaller page")
    return value

def page(items, budget, offset=0, limit=20, *, base_offset=0, **extra):
    """Fit complete items against the final response, including absolute cursors.

    offset indexes the supplied list; base_offset is its position in the full
    collection (zero for in-memory results, SQL OFFSET for fetched windows).
    """
    if not 256 <= budget <= 16000 or offset < 0 or base_offset < 0 or not 1 <= limit <= 100:
        raise ValueError("Invalid budget, offset or limit")
    result = dict(extra, items=[], next_offset=None)
    end = min(len(items), offset + limit)
    for idx in range(offset, end):
        candidate = dict(result, items=result["items"] + [items[idx]],
                         next_offset=base_offset + idx + 1 if idx + 1 < len(items) else None)
        if size(candidate) > budget:
            if not result["items"]:
                return bounded(dict(extra, items=[], next_offset=base_offset + offset,
                    required_budget=size(candidate), reason="item exceeds budget"), budget)
            break
        result = candidate
    return bounded(result, budget)

def valid_id(value, kind=None):
    if not isinstance(value, str) or len(value)>185 or not ID_RE.fullmatch(value):
        raise ValueError("Invalid namespaced record ID")
    if kind and not value.startswith(PREFIX[kind] + ":"):
        raise ValueError("ID prefix does not match kind")
    if value.split(":", 1)[0] not in PREFIX.values():
        raise ValueError("Unknown ID prefix")
    return value

def clean_text(value, limit, label, required=False):
    if not isinstance(value, str) or len(value) > limit or (required and not value.strip()):
        raise ValueError("Invalid " + label + " (max characters: " + str(limit) + ")")
    return value

def strings(value, count, length, label):
    if not isinstance(value, list) or len(value) > count:
        raise ValueError("Invalid " + label)
    return list(dict.fromkeys(clean_text(v, length, label, True) for v in value))

def clean_date(value):
    if not value:
        return ""
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            raise ValueError()
        return dt.astimezone(timezone.utc).isoformat(timespec="seconds")
    except (ValueError, AttributeError):
        raise ValueError("checked_at must be ISO timestamp with timezone")

def validate_record(data, allow_run=False):
    kind = data.get("kind")
    if kind not in KINDS or (kind == "run" and not allow_run):
        raise ValueError("Invalid kind; runs are finalized via session commit")
    if data.get("status") not in STATUSES[kind]:
        raise ValueError("Invalid status for " + kind)
    expected = data.get("expected_revision")
    if type(expected) is not int or expected < 0:
        raise ValueError("expected_revision required (0 = create)")
    record = dict(
        id=valid_id(data.get("id"), kind), kind=kind, status=data["status"],
        summary=clean_text(data.get("summary"), 180, "summary", True),
        digest=clean_text(data.get("digest", ""), 1800, "digest"),
        body=clean_text(data.get("body", ""), MAX_BODY, "body"),
        tags=strings(data.get("tags", []), 16, 80, "tags"),
        refs=[valid_id(v) for v in strings(data.get("refs", []), 40, 185, "refs")],
        evidence=strings(data.get("evidence", []), 16, 350, "evidence"),
        checked_at=clean_date(data.get("checked_at", "")),
        source_revision=clean_text(data.get("source_revision", ""), 180, "source_revision"),
        expected_revision=expected,
    )
    if record["status"] in {"verified", "indexed"} and (not record["evidence"] or not record["checked_at"]):
        raise ValueError("Verified/indexed records require evidence and checked_at")
    if kind == "pr" and record["status"] == "verified" and not record["source_revision"]:
        raise ValueError("Verified PR requires reviewed revision")
    return record

def row_record(row):
    if row is None:
        return None
    out = dict(row)
    for key in ("tags", "refs", "evidence"):
        out[key] = json.loads(out[key])
    return out

def freshness(record):
    if record["status"] in {"stale", "disputed", "superseded"}:
        return record["status"]
    if not record["checked_at"]:
        return "unknown"
    age = datetime.now(timezone.utc) - datetime.fromisoformat(record["checked_at"])
    return "review_due" if age.days >= 30 or age.total_seconds() < -86400 else "recent"

def compact(record, level=0):
    out = {k: record[k] for k in ("id", "kind", "status", "revision", "summary")}
    out["freshness"] = freshness(record)
    if level == 1:
        out.update({k: record[k] for k in ("digest", "tags", "refs", "evidence", "source_revision", "checked_at")})
    return out

class Store:
    def __init__(self, path):
        self.path = str(Path(path))
        Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        with self.connection() as db:
            db.executescript(SCHEMA)

    @contextmanager
    def connection(self, write=False):
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        try:
            db.execute("PRAGMA busy_timeout=10000")
            if write:
                db.execute("BEGIN IMMEDIATE")
            yield db
            db.commit()
        except BaseException:
            db.rollback()
            raise
        finally:
            db.close()

    def _get(self, db, record_id):
        return row_record(db.execute("SELECT * FROM records WHERE id=?", (record_id,)).fetchone())

    def _put(self, db, record):
        expected = record.pop("expected_revision")
        current = self._get(db, record["id"])
        actual = current["revision"] if current else 0
        if actual != expected:
            raise ValueError("Revision conflict: " + record["id"] + " current=" + str(actual))
        if current and current["kind"] != record["kind"]:
            raise ValueError("Cannot change record kind")
        if current and current["kind"] == "run":
            raise ValueError("Finalized run is immutable")
        record.update(revision=actual + 1, updated_at=now())
        stored = {k: dumps(v) if k in {"tags", "refs", "evidence"} else v for k,v in record.items()}
        cols = ",".join(stored)
        params = ",".join("?" for _ in stored)
        db.execute("INSERT OR REPLACE INTO records (" + cols + ") VALUES (" + params + ")", tuple(stored.values()))
        db.execute("INSERT INTO history VALUES (?,?,?)", (record["id"],record["revision"],dumps(record)))
        db.execute("DELETE FROM links WHERE source=?", (record["id"],))
        db.executemany("INSERT INTO links VALUES (?,?)", [(record["id"],ref) for ref in record["refs"]])
        db.execute("DELETE FROM search_index WHERE id=?", (record["id"],))
        db.execute("INSERT INTO search_index VALUES (?,?,?,?,?,?,?)",
            (record["id"],record["id"],record["summary"],record["digest"],record["body"],
             " ".join(record["tags"]), " ".join(record["refs"])))
        return {"id": record["id"], "revision": record["revision"]}

    def commit(self, records, session_id="", expected_session_revision=0, receipt=None):
        if not isinstance(records,list) or len(records) > MAX_BATCH:
            raise ValueError("At most 25 records per commit")
        if not records and receipt is None:
            raise ValueError("Empty commit")
        prepared = [validate_record(r) for r in records]
        if len({r["id"] for r in prepared}) != len(prepared):
            raise ValueError("Duplicate ID in batch")
        if size(records) > 150000:
            raise ValueError("Batch exceeds 150000 serialized bytes")
        if bool(session_id) != (receipt is not None):
            raise ValueError("session_id and receipt must be supplied together")
        request_hash = hashlib.sha256(dumps([records,session_id,expected_session_revision,receipt]).encode()).hexdigest()
        with self.connection(write=True) as db:
            session = None
            if receipt is not None:
                session = db.execute("SELECT * FROM sessions WHERE id=?", (session_id,)).fetchone()
                if not session or session["mode"] != "investigate":
                    raise ValueError("Unknown investigation session")
                if session["finalized"]:
                    if session["commit_hash"] == request_hash:
                        return {"ok":True,"run_id":"run:"+session_id,"replayed":True}
                    raise ValueError("Session already finalized")
                if session["revision"] != expected_session_revision:
                    raise ValueError("Session revision conflict")
                from .policy import validate_receipt
                validate_receipt(receipt, session_id, session["scope"])
                if size(receipt) > 14000:
                    raise ValueError("Receipt too large")
            updates = [self._put(db,r) for r in prepared]
            if session:
                for ref in receipt["finding_refs"]:
                    found = self._get(db, valid_id(ref,"finding"))
                    if not found:
                        raise ValueError("Referenced finding does not exist: " + ref)
                run = validate_record(dict(id="run:"+session_id,kind="run",
                    status=receipt["outcome"],summary=receipt["summary"],
                    digest=clean_text(receipt.get("digest",""),1800,"receipt digest"),
                    body=dumps(receipt),refs=[session["scope"]]+receipt["finding_refs"],
                    evidence=receipt["evidence"],checked_at=now(),expected_revision=0), allow_run=True)
                updates.append(self._put(db,run))
                db.execute("UPDATE sessions SET finalized=1,revision=revision+1,commit_hash=?,updated_at=? WHERE id=?",
                           (request_hash,now(),session_id))
            return {"ok":True,"updated_count":len(prepared),"revisions":[r["revision"] for r in updates[:len(prepared)]],**({"run_id":"run:"+session_id} if session else {})}

    def observe(self, repositories, source):
        """Queue exact discovered IDs, never replace indexed profiles."""
        if source: valid_id(source)
        repos = [valid_id(v,"repository") for v in strings(repositories,50,185,"repositories")]
        counts = dict(new=0,known=0,pending=0)
        new_ids=[]
        with self.connection(write=True) as db:
            for rid in repos:
                current=self._get(db,rid)
                if current is None:
                    self._put(db,validate_record(dict(id=rid,kind="repository",status="pending",
                        summary="Discovered repository; profile pending",refs=[source] if source else [],
                        evidence=[source] if source else [],expected_revision=0)))
                    new_ids.append(rid)
                    counts["new"]+=1
                else:
                    counts["known"]+=1
                    if current["status"] != "indexed":
                        counts["pending"]+=1
                if source:
                    db.execute("INSERT OR IGNORE INTO discoveries VALUES (?,?)",(rid,source))
        # Return counts and at most two IDs; remaining items are queryable in queue.
        return dict(counts, suggested=new_ids[:2], more_new=max(0,len(new_ids)-2))

    def _candidates(self, db, query, anchor, kind, status, cap=600):
        if kind and kind not in KINDS:
            raise ValueError("Unknown kind")
        if status and status not in set().union(*STATUSES.values()):
            raise ValueError("Unknown status")
        where=[]; args=[]
        if kind:
            where.append("kind=?"); args.append(kind)
        if status:
            where.append("status=?"); args.append(status)
        filt=(" AND "+" AND ".join(where)) if where else ""
        candidates={}
        def collect(rows, boost):
            for i,row in enumerate(rows):
                r=row_record(row)
                score=boost + max(0,20-i/10)
                candidates[r["id"]]=(r,max(score,candidates.get(r["id"],(None,0))[1]))
        if anchor:
            valid_id(anchor)
            collect(db.execute("SELECT * FROM records WHERE id=?"+filt,(anchor,*args)),120)
            collect(db.execute("SELECT r.* FROM records r WHERE (r.id IN (SELECT source FROM links WHERE target=?) OR r.id IN (SELECT target FROM links WHERE source=?) OR r.id IN (SELECT repo FROM discoveries WHERE source=?))"+filt+" ORDER BY r.id LIMIT ?",(anchor,anchor,anchor,*args,cap)),90)
        tokens=re.findall(r"[^\W_]+",query.casefold(),re.UNICODE)[:32]
        if tokens:
            expression=" OR ".join('"'+t+'"' for t in dict.fromkeys(tokens))
            collect(db.execute("SELECT r.* FROM search_index s JOIN records r ON r.id=s.id WHERE search_index MATCH ?"+filt+" ORDER BY bm25(search_index,0,5,4,2,1,3,4),r.id LIMIT ?",(expression,*args,cap)),40)
        if not query and not anchor:
            collect(db.execute("SELECT * FROM records WHERE 1=1"+filt+" ORDER BY id LIMIT ?",(*args,cap)),0)
        def rank(pair):
            r,s=pair
            quality = 6 if r["status"] in {"verified","indexed"} and r["evidence"] else 0
            stale = 4 if freshness(r) in {"review_due","stale","disputed","superseded"} else 0
            return (-(s+quality-stale),r["id"])
        return [r for r,_ in sorted(candidates.values(),key=rank)][:cap]

    def search(self,query="",anchor="",kind="",status="",offset=0,max_tokens=2000,limit=20):
        clean_text(query,1000,"query")
        with self.connection() as db:
            if not query and not anchor:
                # Inventory is ordered offset pagination (offset may shift during writes).
                clauses=[]; args=[]
                if kind:
                    if kind not in KINDS: raise ValueError("Unknown kind")
                    clauses.append("kind=?");args.append(kind)
                if status:
                    if status not in set().union(*STATUSES.values()): raise ValueError("Unknown status")
                    clauses.append("status=?");args.append(status)
                where=" WHERE "+" AND ".join(clauses) if clauses else ""
                if offset < 0 or not 1 <= limit <=100: raise ValueError("Invalid page")
                rows=db.execute("SELECT * FROM records"+where+" ORDER BY id LIMIT ? OFFSET ?",(*args,limit+1,offset))
                batch=[compact(row_record(r)) for r in rows]
                return page(batch,max_tokens,limit=limit,base_offset=offset)
            records=self._candidates(db,query,anchor,kind,status)
        return page([compact(r) for r in records],max_tokens,offset,limit,
                    candidate_cap=600, capped=len(records)==600)

    def prepare(self,ticket,symptoms="",max_tokens=3000,offset=0):
        valid_id(ticket,"ticket")
        clean_text(symptoms,1000,"symptoms")
        with self.connection() as db:
            groups=[]
            for kind in ("repository","run","finding","pr","ticket"):
                groups.append(self._candidates(db,symptoms,ticket,kind,"",60))
            # Traverse one additional hop through a few high-ranking historical
            # entities to recover repos whose names do not match the symptoms.
            known = {r["id"] for r in groups[0]}
            related = []
            for group in groups[1:]:
                for seed in group[:3]:
                    for repo in self._candidates(db,"",seed["id"],"repository","",5):
                        if repo["id"] not in known:
                            known.add(repo["id"])
                            related.append(repo)
            groups[0] = (groups[0][:5] + related[:10] + groups[0][5:])[:60]
            # Diverse retrieval: interleave types, favor exact/linked and ranked entries
            rows=[]
            for i in range(max(map(len,groups),default=0)):
                for group in groups:
                    if i<len(group): rows.append(compact(group[i]))
        return page(rows,max_tokens,offset,25,ticket=ticket,candidate_cap_per_kind=60)

    def expand(self,ids,offset=0,max_tokens=4000):
        ids=[valid_id(v) for v in strings(ids,25,185,"ids")]
        with self.connection() as db:
            rows=[]
            for rid in ids:
                r=self._get(db,rid)
                rows.append(compact(r,1) if r else {"id":rid,"missing":True})
        return page(rows,max_tokens,offset,25)

    def read(self,record_id,offset=0,max_tokens=4000,revision=0,field="body"):
        valid_id(record_id)
        if field not in {"body","digest","evidence","refs","tags"}:
            raise ValueError("Unknown field")
        if offset<0 or not 256<=max_tokens<=16000:
            raise ValueError("Invalid offset or budget")
        with self.connection() as db:
            if revision:
                row=db.execute("SELECT snapshot FROM history WHERE id=? AND revision=?",(record_id,revision)).fetchone()
                r=json.loads(row[0]) if row else None
            else:
                r=self._get(db,record_id)
        if not r: return bounded({"id":record_id,"missing":True},max_tokens)
        content=r[field] if isinstance(r[field],str) else dumps(r[field])
        if offset>len(content): raise ValueError("Offset outside field")
        base=dict(id=record_id,revision=r["revision"],field=field)
        lo,hi=offset,len(content)
        while lo<hi:
            mid=(lo+hi+1)//2
            item=dict(base,text=content[offset:mid],next_offset=mid if mid<len(content) else None)
            if size(item)<=max_tokens: lo=mid
            else: hi=mid-1
        if lo==offset and offset<len(content): raise ValueError("Budget too small")
        return bounded(dict(base,text=content[offset:lo],next_offset=lo if lo<len(content) else None),max_tokens)

    def checkpoint(self,session_id,scope,mode,state,expected_revision):
        if str(UUID(session_id))!=session_id or mode not in {"bootstrap","investigate","refresh"}:
            raise ValueError("Invalid session ID or mode")
        if mode=="investigate": valid_id(scope,"ticket")
        else: clean_text(scope,180,"scope",True)
        if not isinstance(state,dict) or size(state)>12000:
            raise ValueError("Checkpoint must be compact JSON object <=12000 bytes")
        if type(expected_revision) is not int or expected_revision<0:
            raise ValueError("Invalid expected_revision")
        with self.connection(write=True) as db:
            row=db.execute("SELECT * FROM sessions WHERE id=?",(session_id,)).fetchone()
            actual=row["revision"] if row else 0
            if actual!=expected_revision or (row and (row["finalized"] or row["scope"]!=scope or row["mode"]!=mode)):
                raise ValueError("Session conflict, identity mismatch or finalized")
            db.execute("INSERT OR REPLACE INTO sessions VALUES (?,?,?,?,?,?,0,NULL)",
                       (session_id,scope,mode,actual+1,dumps(state),now()))
        return {"id":session_id,"revision":actual+1}

    def resume(self,session_id,max_tokens=2000,offset=0):
        with self.connection() as db:
            row=db.execute("SELECT * FROM sessions WHERE id=?",(session_id,)).fetchone()
        if not row: return bounded({"missing":True},max_tokens)
        state=json.loads(row["state"])
        header={k:row[k] for k in ("id","scope","mode","revision","finalized","updated_at")}
        # Preserve fields and stable offsets; large individual fields can be read
        # with a higher budget, never silently dropped.
        items=[{"key":k,"value":v} for k,v in state.items()]
        return page(items,max_tokens,offset,100,session=header)

    def sessions(self,scope="",mode="",offset=0,max_tokens=1500):
        if offset<0: raise ValueError("Invalid offset")
        with self.connection() as db:
            rows=db.execute("SELECT id,scope,mode,revision,updated_at,finalized FROM sessions WHERE (?='' OR scope=?) AND (?='' OR mode=?) ORDER BY updated_at DESC,id LIMIT 101 OFFSET ?",(scope,scope,mode,mode,offset))
            items=[dict(r) for r in rows]
        return page(items,max_tokens,limit=100,base_offset=offset)

    def stats(self):
        with self.connection() as db:
            kinds={r[0]:r[1] for r in db.execute("SELECT kind,count(*) FROM records GROUP BY kind")}
            repos={r[0]:r[1] for r in db.execute("SELECT status,count(*) FROM records WHERE kind='repository' GROUP BY status")}
            return {"counts":kinds,"repository_status":repos}
