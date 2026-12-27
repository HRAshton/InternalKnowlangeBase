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
from functools import lru_cache

from .packs import engineering_pack
from .migrations import initialize_database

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

@lru_cache(maxsize=1)
def default_pack():
    return engineering_pack()

def valid_id(value, kind=None, pack=None):
    pack = pack or default_pack()
    prefixes = pack.prefix_map
    if not isinstance(value, str) or len(value)>185 or not ID_RE.fullmatch(value):
        raise ValueError("Invalid namespaced record ID")
    if kind and not value.startswith(prefixes[kind] + ":"):
        raise ValueError("ID prefix does not match kind")
    if value.split(":", 1)[0] not in prefixes.values():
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

def validate_record(data, allow_run=False, pack=None):
    pack = pack or default_pack()
    kind = data.get("kind")
    if kind not in pack.entities or (kind == pack.run_kind and not allow_run):
        raise ValueError("Invalid kind; runs are finalized via session commit")
    entity = pack.entities[kind]
    if data.get("status") not in entity.statuses:
        raise ValueError("Invalid status for " + kind)
    expected = data.get("expected_revision")
    if type(expected) is not int or expected < 0:
        raise ValueError("expected_revision required (0 = create)")
    record = dict(
        id=valid_id(data.get("id"), kind, pack), kind=kind, status=data["status"],
        summary=clean_text(data.get("summary"), 180, "summary", True),
        digest=clean_text(data.get("digest", ""), 1800, "digest"),
        body=clean_text(data.get("body", ""), MAX_BODY, "body"),
        tags=strings(data.get("tags", []), 16, 80, "tags"),
        refs=[valid_id(v, pack=pack) for v in strings(data.get("refs", []), 40, 185, "refs")],
        evidence=strings(data.get("evidence", []), 16, 350, "evidence"),
        checked_at=clean_date(data.get("checked_at", "")),
        source_revision=clean_text(data.get("source_revision", ""), 180, "source_revision"),
        expected_revision=expected,
    )
    if "relations" in data:
        raw=data["relations"]
        if not isinstance(raw,list) or len(raw)>40:
            raise ValueError("At most 40 typed relations")
        seen=set()
        relations=[]
        for edge in raw:
            if not isinstance(edge,dict) or set(edge)!={"target","type"}:
                raise ValueError("Relation requires target and type")
            target=valid_id(edge["target"],pack=pack)
            relation=edge["type"]
            if target==record["id"] or target not in record["refs"]:
                raise ValueError("Typed relation target must be a distinct ID in refs")
            if not isinstance(relation,str) or relation not in pack.relation_weights:
                raise ValueError("Unknown relation type")
            if (target,relation) not in seen:
                seen.add((target,relation))
                relations.append({"target":target,"type":relation})
        record["relations"]=relations
    if record["status"] in entity.evidence_statuses and (not record["evidence"] or not record["checked_at"]):
        raise ValueError("Verified/indexed records require evidence and checked_at")
    if record["status"] in entity.version_statuses and not record["source_revision"]:
        raise ValueError("This status requires source_revision")
    return record

def row_record(row):
    if row is None:
        return None
    out = dict(row)
    for key in ("tags", "refs", "evidence"):
        out[key] = json.loads(out[key])
    return out

def freshness(record, pack=None):
    pack = pack or default_pack()
    if record["status"] in pack.entities[record["kind"]].stale_statuses:
        return record["status"]
    if not record["checked_at"]:
        return "unknown"
    age = datetime.now(timezone.utc) - datetime.fromisoformat(record["checked_at"])
    return "review_due" if age.days >= pack.freshness_days or age.total_seconds() < -86400 else "recent"

def compact(record, level=0, pack=None):
    out = {k: record[k] for k in ("id", "kind", "status", "revision", "summary")}
    out["freshness"] = freshness(record, pack)
    if level == 1:
        out.update({k: record[k] for k in ("digest", "tags", "refs", "evidence", "source_revision", "checked_at")})
    return out

class Store:
    def __init__(self, path, pack=None):
        self.pack = pack or default_pack()
        self.path = str(Path(path))
        Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        with self.connection(write=True) as db:
            initialize_database(db, SCHEMA, self.pack, default_pack(), self.path)

    def _valid_id(self, value, kind=None):
        return valid_id(value, kind, self.pack)

    def _validate_record(self, data, allow_run=False):
        return validate_record(data, allow_run, self.pack)

    def _compact(self, record, level=0):
        return compact(record, level, self.pack)

    def _run_id(self, session_id):
        return self.pack.entities[self.pack.run_kind].prefix + ":" + session_id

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
        if current and current["kind"] == self.pack.run_kind:
            raise ValueError("Finalized run is immutable")
        record.update(revision=actual + 1, updated_at=now())
        # Explicit relations replace annotations; old clients preserve types for
        # refs they keep. Untyped links are implicitly related_to.
        annotations=record.pop("relations",None)
        if annotations is None:
            annotations=[{"target":r["target"],"type":r["relation"]} for r in db.execute(
                "SELECT target,relation FROM typed_links WHERE source=? ORDER BY target,relation",(record["id"],))
                if r["target"] in record["refs"]]
        annotations=[a for a in annotations if a["type"]!="related_to"]
        stored = {k: dumps(v) if k in {"tags", "refs", "evidence"} else v for k,v in record.items()}
        cols = ",".join(stored)
        params = ",".join("?" for _ in stored)
        db.execute("INSERT OR REPLACE INTO records (" + cols + ") VALUES (" + params + ")", tuple(stored.values()))
        if annotations:
            record["relations"]=annotations
        db.execute("INSERT INTO history VALUES (?,?,?)", (record["id"],record["revision"],dumps(record)))
        db.execute("DELETE FROM typed_links WHERE source=?",(record["id"],))
        db.executemany("INSERT INTO typed_links VALUES (?,?,?)",
            [(record["id"],a["target"],a["type"]) for a in annotations])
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
        prepared = [self._validate_record(r) for r in records]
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
                        return {"ok":True,"run_id":self._run_id(session_id),"replayed":True}
                    raise ValueError("Session already finalized")
                if session["revision"] != expected_session_revision:
                    raise ValueError("Session revision conflict")
                from .policy import validate_receipt
                validate_receipt(receipt, session_id, session["scope"], target_key=self.pack.receipt_key)
                if size(receipt) > 14000:
                    raise ValueError("Receipt too large")
            updates = [self._put(db,r) for r in prepared]
            if session:
                for ref in receipt["finding_refs"]:
                    found = self._get(db, self._valid_id(ref,self.pack.finding_kind))
                    if not found:
                        raise ValueError("Referenced finding does not exist: " + ref)
                run = self._validate_record(dict(id=self._run_id(session_id),kind=self.pack.run_kind,
                    status=receipt["outcome"],summary=receipt["summary"],
                    digest=clean_text(receipt.get("digest",""),1800,"receipt digest"),
                    body=dumps(receipt),refs=[session["scope"]]+receipt["finding_refs"],
                    evidence=receipt["evidence"],checked_at=now(),expected_revision=0), allow_run=True)
                updates.append(self._put(db,run))
                db.execute("UPDATE sessions SET finalized=1,revision=revision+1,commit_hash=?,updated_at=? WHERE id=?",
                           (request_hash,now(),session_id))
            return {"ok":True,"updated_count":len(prepared),"revisions":[r["revision"] for r in updates[:len(prepared)]],**({"run_id":self._run_id(session_id)} if session else {})}

    def observe(self, repositories, source):
        """Queue exact resource IDs, never replace indexed profiles."""
        if source: self._valid_id(source)
        repos = [self._valid_id(v,self.pack.resource_kind) for v in strings(repositories,50,185,"resources")]
        counts = dict(new=0,known=0,pending=0)
        new_ids=[]
        with self.connection(write=True) as db:
            for rid in repos:
                current=self._get(db,rid)
                if current is None:
                    self._put(db,self._validate_record(dict(id=rid,kind=self.pack.resource_kind,status="pending",
                        summary=self.pack.discovery_summary,refs=[source] if source else [],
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
        if kind and kind not in self.pack.entities:
            raise ValueError("Unknown kind")
        if status and status not in self.pack.statuses:
            raise ValueError("Unknown status")
        where=[]; args=[]
        if kind:
            where.append("kind=?"); args.append(kind)
        if status:
            where.append("status=?"); args.append(status)
        filt=(" AND "+" AND ".join(where)) if where else ""
        candidates={}
        weights=self.pack.ranking
        edge_weights={}
        def collect(rows, boost):
            for i,row in enumerate(rows):
                r=row_record(row)
                score=boost + max(0,20-i/10)
                candidates[r["id"]]=(r,max(score,candidates.get(r["id"],(None,0))[1]))
        if anchor:
            self._valid_id(anchor)
            collect(db.execute("SELECT * FROM records WHERE id=?"+filt,(anchor,*args)),weights["exact"])
            for edge in db.execute("SELECT source,target,relation FROM typed_links WHERE source=? OR target=?",(anchor,anchor)):
                other=edge["target"] if edge["source"]==anchor else edge["source"]
                weight=self.pack.relation_weights.get(edge["relation"],0)
                edge_weights[other]=max(weight,edge_weights.get(other,weight))
            collect(db.execute("SELECT r.* FROM records r WHERE (r.id IN (SELECT source FROM links WHERE target=?) OR r.id IN (SELECT target FROM links WHERE source=?) OR r.id IN (SELECT repo FROM discoveries WHERE source=?))"+filt+" ORDER BY r.id LIMIT ?",(anchor,anchor,anchor,*args,cap)),weights["linked"])
        tokens=re.findall(r"[^\W_]+",query.casefold(),re.UNICODE)[:32]
        if tokens:
            expression=" OR ".join('"'+t+'"' for t in dict.fromkeys(tokens))
            collect(db.execute("SELECT r.* FROM search_index s JOIN records r ON r.id=s.id WHERE search_index MATCH ?"+filt+" ORDER BY bm25(search_index,0,5,4,2,1,3,4),r.id LIMIT ?",(expression,*args,cap)),weights["lexical"])
        if not query and not anchor:
            collect(db.execute("SELECT * FROM records WHERE 1=1"+filt+" ORDER BY id LIMIT ?",(*args,cap)),0)
        def rank(pair):
            r,s=pair
            quality = weights["verified"] if r["status"] in self.pack.entities[r["kind"]].preferred_statuses and r["evidence"] else 0
            stale = weights["stale_penalty"] if freshness(r,self.pack) in ({"review_due"} | self.pack.entities[r["kind"]].stale_statuses) else 0
            return (-(s+quality-stale+edge_weights.get(r["id"],0)),r["id"])
        return [r for r,_ in sorted(candidates.values(),key=rank)][:cap]

    def search(self,query="",anchor="",kind="",status="",offset=0,max_tokens=2000,limit=20):
        clean_text(query,1000,"query")
        with self.connection() as db:
            if not query and not anchor:
                # Inventory is ordered offset pagination (offset may shift during writes).
                clauses=[]; args=[]
                if kind:
                    if kind not in self.pack.entities: raise ValueError("Unknown kind")
                    clauses.append("kind=?");args.append(kind)
                if status:
                    if status not in self.pack.statuses: raise ValueError("Unknown status")
                    clauses.append("status=?");args.append(status)
                where=" WHERE "+" AND ".join(clauses) if clauses else ""
                if offset < 0 or not 1 <= limit <=100: raise ValueError("Invalid page")
                rows=db.execute("SELECT * FROM records"+where+" ORDER BY id LIMIT ? OFFSET ?",(*args,limit+1,offset))
                batch=[self._compact(row_record(r)) for r in rows]
                return page(batch,max_tokens,limit=limit,base_offset=offset)
            records=self._candidates(db,query,anchor,kind,status)
        return page([self._compact(r) for r in records],max_tokens,offset,limit,
                    candidate_cap=600, capped=len(records)==600)

    def prepare(self,ticket,symptoms="",max_tokens=3000,offset=0,*,known_revisions=None,session_id="",generic=False):
        self._valid_id(ticket,self.pack.case_kind)
        known_revisions = self._known_revisions(known_revisions)
        clean_text(symptoms,1000,"symptoms")
        with self.connection() as db:
            if session_id:
                row=db.execute("SELECT scope,mode,finalized FROM sessions WHERE id=?",(session_id,)).fetchone()
                if not row or row["scope"]!=ticket or row["mode"]!="investigate" or row["finalized"]:
                    raise ValueError("Session does not match active investigation")
            groups=[]
            for kind in self.pack.prepare_order:
                groups.append(self._candidates(db,symptoms,ticket,kind,"",60))
            # Traverse one additional hop through a few high-ranking historical
            # entities to recover repos whose names do not match the symptoms.
            known = {r["id"] for r in groups[0]}
            related = []
            for group in groups[1:]:
                for seed in group[:3]:
                    for repo in self._candidates(db,"",seed["id"],self.pack.resource_kind,"",5):
                        if repo["id"] not in known:
                            known.add(repo["id"])
                            related.append(repo)
            groups[0] = (groups[0][:5] + related[:10] + groups[0][5:])[:60]
            # Diverse retrieval: interleave types, favor exact/linked and ranked entries
            rows=[]
            for i in range(max(map(len,groups),default=0)):
                for group in groups:
                    if i<len(group): rows.append(self._compact(group[i]))
        before=len(rows)
        rows=[r for r in rows if known_revisions.get(r["id"])!=r["revision"] or r["freshness"]!="recent"]
        metadata={("target" if generic else "ticket"):ticket,"candidate_cap_per_kind":60}
        if generic or known_revisions:
            metadata["known_omitted"]=before-len(rows)
        return page(rows,max_tokens,offset,25,**metadata)

    def _known_revisions(self, values):
        if values is None: return {}
        if not isinstance(values,dict) or len(values)>100:
            raise ValueError("known_revisions must contain at most 100 record IDs")
        for key, revision in values.items():
            self._valid_id(key)
            if type(revision) is not int or revision<1:
                raise ValueError("Known revisions must be positive integers")
        return values

    def expand(self,ids,offset=0,max_tokens=4000):
        ids=[self._valid_id(v) for v in strings(ids,25,185,"ids")]
        with self.connection() as db:
            rows=[]
            for rid in ids:
                r=self._get(db,rid)
                if r:
                    item=self._compact(r,1)
                    # Keep legacy L1 payloads compact; typed details are available
                    # via kb_read(field="relations") and kb_get_relations.
                    rows.append(item)
                else:
                    rows.append({"id":rid,"missing":True})
        return page(rows,max_tokens,offset,25)

    def read(self,record_id,offset=0,max_tokens=4000,revision=0,field="body"):
        self._valid_id(record_id)
        if field not in {"body","digest","evidence","refs","tags","relations"}:
            raise ValueError("Unknown field")
        if offset<0 or not 256<=max_tokens<=16000:
            raise ValueError("Invalid offset or budget")
        with self.connection() as db:
            if revision:
                row=db.execute("SELECT snapshot FROM history WHERE id=? AND revision=?",(record_id,revision)).fetchone()
                r=json.loads(row[0]) if row else None
            elif field=="relations":
                # Select the current revision and its immutable snapshot in one
                # statement. Using the live typed_links projection here could
                # mix revisions, or reorder annotations between L2 pages.
                row=db.execute("""SELECT h.snapshot FROM records r
                    JOIN history h ON h.id=r.id AND h.revision=r.revision
                    WHERE r.id=?""",(record_id,)).fetchone()
                r=json.loads(row[0]) if row else None
            else:
                r=self._get(db,record_id)
        if r and field=="relations":
            explicit=r.get("relations",[])
            annotated={a["target"] for a in explicit}
            r["relations"]=explicit+[{"target":target,"type":"related_to"} for target in r["refs"] if target not in annotated]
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
        if mode=="investigate": self._valid_id(scope,self.pack.case_kind)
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
            resources={r[0]:r[1] for r in db.execute("SELECT status,count(*) FROM records WHERE kind=? GROUP BY status",(self.pack.resource_kind,))}
            key = "repository_status" if self.pack.id=="engineering" else "resource_status"
            return {"counts":kinds,key:resources}
