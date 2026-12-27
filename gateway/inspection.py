"""Read-only domain-neutral inspection. Bound all list and detail responses."""
import json
from .context_store import page, bounded

def overview(store):
    pack=store.pack
    with store.connection() as db:
        counts=[dict(r) for r in db.execute(
            "SELECT kind,status,COUNT(*) AS count FROM records GROUP BY kind,status ORDER BY kind,status")]
        sessions=[dict(r) for r in db.execute(
            "SELECT mode,finalized,COUNT(*) AS count FROM sessions GROUP BY mode,finalized ORDER BY mode,finalized")]
        version=db.execute("PRAGMA user_version").fetchone()[0]
        pages=db.execute("PRAGMA page_count").fetchone()[0]
        page_size=db.execute("PRAGMA page_size").fetchone()[0]
    return {"pack":pack.id,"schema":version,"resource_kind":pack.resource_kind,
            "database_bytes":pages*page_size,"counts":counts,"sessions":sessions,
            "kinds":list(pack.entities)}

def history(store,record_id,offset=0):
    store._valid_id(record_id)
    if type(offset) is not int or offset<0: raise ValueError("Invalid offset")
    with store.connection() as db:
        rows=db.execute("SELECT revision,snapshot FROM history WHERE id=? ORDER BY revision DESC LIMIT 21 OFFSET ?",(record_id,offset))
        items=[]
        for row in rows:
            data=json.loads(row["snapshot"])
            items.append({k:data[k] for k in ("revision","status","summary","updated_at")})
    return page(items,12000,limit=20,base_offset=offset)

def relations(store,record_id,offset=0,max_tokens=12000):
    store._valid_id(record_id)
    if type(offset) is not int or offset<0: raise ValueError("Invalid offset")
    with store.connection() as db:
        rows=db.execute("""SELECT l.source,l.target,'reference' AS origin,COALESCE(t.relation,'related_to') AS type FROM links l
            LEFT JOIN typed_links t ON t.source=l.source AND t.target=l.target
            WHERE l.source=? OR l.target=?
            UNION SELECT source,repo AS target,'discovery' AS origin,'related_to' AS type FROM discoveries
            WHERE source=? OR repo=? ORDER BY source,target,origin,type LIMIT 21 OFFSET ?""",
            (record_id,record_id,record_id,record_id,offset))
        return page([dict(r) for r in rows],max_tokens,limit=20,base_offset=offset)
