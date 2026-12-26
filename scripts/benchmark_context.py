"""Synthetic retrieval payload benchmark; not a model-token or latency benchmark."""
import json
import sys
import tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from gateway.context_store import Store, size, now

def main():
    with tempfile.TemporaryDirectory() as d:
        store=Store(Path(d)/"fixture.sqlite3")
        rows=[]
        ticket="ticket:demo/DEMO-123"
        for i in range(20):
            rows.append(dict(id=f"repo:demo/ws/service-{i}",kind="repository",status="indexed",
                summary=f"Service {i}: refund Kafka consumer",digest="Relevant aliases, APIs and dependencies.",
                body="Synthetic detailed investigation evidence. "*100,tags=["refund","Kafka"],
                refs=[ticket],evidence=[f"demo/ws/service-{i}@abc:README.md"],checked_at=now(),expected_revision=0))
        store.commit(rows)
        l0=store.prepare(ticket,"refund Kafka",max_tokens=3000)
        chosen=[item["id"] for item in l0["items"][:3]]
        l1=store.expand(chosen,max_tokens=4000)
        full=size(rows)
        compact=size(l0)+size(l1)
        print(json.dumps({"fixture_records":len(rows),"l0_returned":len(l0["items"]),
                          "expanded":len(l1["items"]),"full_fixture_json_bytes":full,
                          "progressive_payload_bytes":compact,
                          "payload_reduction_percent":round(100*(1-compact/full),1),
                          "note":"Synthetic byte comparison; excludes protocol and upstream. Not token or quality benchmark."},indent=2))
if __name__=="__main__":
    main()
