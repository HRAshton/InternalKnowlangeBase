"""Versioned, additive SQLite migrations. Never replace an existing database."""
import sqlite3
from pathlib import Path
from datetime import datetime, timezone
from uuid import uuid4
from .backup import snapshot

DB_SCHEMA_VERSION = 3

# PR #1 and PR #2 used the same unversioned physical schema.
EXPECTED_COLUMNS = {
    "records": {"id","kind","status","revision","updated_at","checked_at","source_revision","summary","digest","body","tags","refs","evidence"},
    "history": {"id","revision","snapshot"},
    "links": {"source","target"},
    "search_index": {"id","identity","summary","digest","body","tags","refs"},
    "sessions": {"id","scope","mode","revision","state","updated_at","finalized","commit_hash"},
    "discoveries": {"repo","source"},
}

def _execute_schema(db, schema):
    # executescript() implicitly commits; keep DDL in the startup transaction.
    statement=""
    for line in schema.splitlines(keepends=True):
        statement+=line
        if sqlite3.complete_statement(statement):
            db.execute(statement)
            statement=""
    if statement.strip():
        raise ValueError("Incomplete schema SQL")

def _check_existing_layout(db, tables):
    if not set(EXPECTED_COLUMNS)<=tables:
        raise RuntimeError("Unrecognized database layout; refusing automatic migration")
    for table,expected in EXPECTED_COLUMNS.items():
        columns={r[1] for r in db.execute("PRAGMA table_info("+table+")")}
        if columns!=expected:
            raise RuntimeError("Unexpected columns in "+table+"; refusing automatic migration")
    fts=db.execute("SELECT sql FROM sqlite_master WHERE name='search_index'").fetchone()
    if not fts or "using fts5" not in (fts[0] or "").lower():
        raise RuntimeError("Unrecognized search index")

def initialize_database(db, schema, pack, engineering, path):
    """Must run inside BEGIN IMMEDIATE; version/pack changes are atomic."""
    version=db.execute("PRAGMA user_version").fetchone()[0]
    if version not in (0,1,2,DB_SCHEMA_VERSION):
        raise RuntimeError("Unsupported database schema version "+str(version))
    tables={r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")}
    # Reject incompatible layouts before creating a snapshot.
    if tables:
        _check_existing_layout(db,tables)
        if version==0:
            if "kb_metadata" in tables or pack.id!=engineering.id or pack.storage_signature!=engineering.storage_signature:
                raise RuntimeError("Existing unversioned database belongs to engineering")
            for kind,status in db.execute("SELECT DISTINCT kind,status FROM records"):
                if kind not in engineering.entities or status not in engineering.entities[kind].statuses:
                    raise RuntimeError("Unrecognized unversioned record kind/status")
        else:
            if "kb_metadata" not in tables:
                raise RuntimeError("Database metadata missing")
            metadata=dict(db.execute("SELECT key,value FROM kb_metadata"))
            if metadata.get("pack_id")!=pack.id or metadata.get("storage_signature")!=pack.storage_signature:
                raise RuntimeError("Database pack/schema mismatch")
        if version<2 and "kb_tool_metrics" in tables:
            raise RuntimeError("Unexpected metrics table")
        if version<3 and "typed_links" in tables:
            raise RuntimeError("Unexpected typed links table")
    # BEGIN IMMEDIATE prevents another writer from modifying the source between
    # the consistent snapshot (separate reader) and the migration. The backup
    # is published before any DDL; failure aborts startup. Fresh DBs need none.
    if version < DB_SCHEMA_VERSION and tables:
        _check_existing_layout(db,tables)
        source=Path(path).resolve(strict=True)
        directory=source.parent/"migration-backups"
        directory.mkdir(mode=0o700,exist_ok=True)
        if directory.is_symlink() or not directory.is_dir() or directory.stat().st_mode & 0o077:
            raise RuntimeError("Migration backup directory must be a private directory")
        stamp=datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        snapshot(source,directory/(source.name+".v"+str(version)+"."+stamp+"."+uuid4().hex+".sqlite3"))
    if version==0:
        if tables:
            _check_existing_layout(db,tables)
            if "kb_metadata" in tables:
                raise RuntimeError("Unversioned database has unexpected metadata")
            if pack.id!=engineering.id or pack.storage_signature!=engineering.storage_signature:
                raise RuntimeError("Existing unversioned database belongs to engineering; choose a new database for another pack")
            # Check domain identities/statuses without changing any row.
            for kind,status in db.execute("SELECT DISTINCT kind,status FROM records"):
                if kind not in engineering.entities or status not in engineering.entities[kind].statuses:
                    raise RuntimeError("Unrecognized unversioned record kind/status")
        else:
            _execute_schema(db,schema)
        db.execute("CREATE TABLE kb_metadata (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
        db.executemany("INSERT INTO kb_metadata VALUES (?,?)", [
            ("pack_id",pack.id),("storage_signature",pack.storage_signature)])
        db.execute("PRAGMA user_version=1")
    else:
        _check_existing_layout(db,tables)
        if "kb_metadata" not in tables:
            raise RuntimeError("Database metadata missing")
        metadata=dict(db.execute("SELECT key,value FROM kb_metadata"))
        if metadata.get("pack_id")!=pack.id or metadata.get("storage_signature")!=pack.storage_signature:
            raise RuntimeError("Database pack/schema mismatch; use the original pack or an explicit migration")

    if version < 2:
        if "kb_tool_metrics" in tables:
            raise RuntimeError("Unexpected metrics table in older database")
        db.execute("""CREATE TABLE kb_tool_metrics (
            day TEXT NOT NULL, tool TEXT NOT NULL,
            calls INTEGER NOT NULL, errors INTEGER NOT NULL,
            request_bytes INTEGER NOT NULL, response_bytes INTEGER NOT NULL,
            elapsed_us INTEGER NOT NULL, known_omitted INTEGER NOT NULL,
            returned_items INTEGER NOT NULL,
            PRIMARY KEY(day,tool))""")
        db.execute("PRAGMA user_version=2")
    else:
        columns={r[1] for r in db.execute("PRAGMA table_info(kb_tool_metrics)")}
        if columns != {"day","tool","calls","errors","request_bytes","response_bytes",
                       "elapsed_us","known_omitted","returned_items"}:
            raise RuntimeError("Unrecognized metrics layout")

    if version < 3:
        if "typed_links" in tables:
            raise RuntimeError("Unexpected typed links in older database")
        db.execute("""CREATE TABLE typed_links (
            source TEXT NOT NULL,target TEXT NOT NULL,relation TEXT NOT NULL,
            PRIMARY KEY(source,target,relation))""")
        db.execute("CREATE INDEX typed_links_target ON typed_links(target,source)")
        db.execute("PRAGMA user_version=3")
    else:
        if {r[1] for r in db.execute("PRAGMA table_info(typed_links)")} != {"source","target","relation"}:
            raise RuntimeError("Unrecognized typed links layout")
