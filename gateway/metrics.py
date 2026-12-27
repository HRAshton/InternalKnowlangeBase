"""Privacy-preserving daily aggregates; no content, record IDs or per-user labels."""
from datetime import datetime, timedelta, timezone
from functools import wraps
from time import perf_counter_ns
import json
import sqlite3

RETENTION_DAYS=30

def payload_bytes(value):
    return len(json.dumps(value,ensure_ascii=True,separators=(",",":")).encode("ascii"))

class Metrics:
    def __init__(self, store):
        self.store=store

    def record(self, tool, request_bytes, response_bytes, elapsed_us, error=False,
               known_omitted=0, returned_items=0):
        day=datetime.now(timezone.utc).date()
        cutoff=(day-timedelta(days=RETENTION_DAYS-1)).isoformat()
        db=sqlite3.connect(self.store.path,timeout=0.1)
        try:
            db.execute("BEGIN IMMEDIATE")
            db.execute("""INSERT INTO kb_tool_metrics VALUES (?,?,?,?,?,?,?,?,?)
                ON CONFLICT(day,tool) DO UPDATE SET
                  calls=calls+excluded.calls, errors=errors+excluded.errors,
                  request_bytes=request_bytes+excluded.request_bytes,
                  response_bytes=response_bytes+excluded.response_bytes,
                  elapsed_us=elapsed_us+excluded.elapsed_us,
                  known_omitted=known_omitted+excluded.known_omitted,
                  returned_items=returned_items+excluded.returned_items""",
                (day.isoformat(),tool,1,int(error),request_bytes,response_bytes,
                 elapsed_us,known_omitted,returned_items))
            db.execute("DELETE FROM kb_tool_metrics WHERE day < ?",(cutoff,))
            db.commit()
        finally:
            db.close()

    def report(self):
        cutoff=(datetime.now(timezone.utc).date()-timedelta(days=RETENTION_DAYS-1)).isoformat()
        with self.store.connection() as db:
            rows=db.execute("""SELECT tool,SUM(calls) AS calls,SUM(errors) AS errors,
                SUM(request_bytes) AS request_bytes,SUM(response_bytes) AS response_bytes,
                SUM(elapsed_us) AS elapsed_us,SUM(known_omitted) AS known_omitted,
                SUM(returned_items) AS returned_items
                FROM kb_tool_metrics WHERE day>=? GROUP BY tool ORDER BY tool""",(cutoff,))
            return {"window_days":RETENTION_DAYS,"from_utc":cutoff,
                    "tools":[dict(r) for r in rows]}

def instrument(store_provider):
    def decorate(fn):
        @wraps(fn)
        def measured(*args,**kwargs):
            start=perf_counter_ns()
            result=None
            error=True
            try:
                result=fn(*args,**kwargs)
                error=False
                return result
            finally:
                elapsed=(perf_counter_ns()-start)//1000
                try:
                    data={}
                    if isinstance(result,str):
                        try:
                            parsed=json.loads(result)
                            if isinstance(parsed,dict): data=parsed
                        except ValueError:
                            pass
                    Metrics(store_provider()).record(
                        fn.__name__,payload_bytes({"args":args,"kwargs":kwargs}),
                        len(result.encode("utf-8")) if isinstance(result,str) else 0,
                        elapsed,error,
                        data.get("known_omitted",0),len(data.get("items",[])))
                except Exception:
                    # Observability must not change tool results or disclose data.
                    # Counters are best-effort, especially under DB lock contention.
                    pass
        return measured
    return decorate
