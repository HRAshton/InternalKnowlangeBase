Common record fields: id (namespaced ASCII <=185 chars), kind, status, summary (<=180 chars), digest (<=1800 chars), body (<=16000 chars), tags (<=16), refs (<=40 namespaced IDs), evidence (<=16 locators), checked_at (ISO UTC), source_revision, expected_revision (0 creates). Omit optional fields if unknown. Only approved derived data.

Status: pending/indexed/partial/failed/inaccessible/stale. Queue entry starts revision 1; read before editing.
```json
{
  "id": "repo:demo-bb/demo/ledger",
  "kind": "repository",
  "status": "indexed",
  "summary": "Ledger, refunds, asynchronous payments",
  "digest": "Java service; alias refund-worker; Kafka consumer; see evidence.",
  "tags": [
    "payments",
    "refund-worker",
    "java",
    "kafka"
  ],
  "refs": [
    "repo:demo-bb/demo/common"
  ],
  "evidence": [
    "demo-bb/demo/ledger@synthetic-a:README.md"
  ],
  "checked_at": "2026-01-01T00:00:00Z",
  "source_revision": "synthetic-a",
  "expected_revision": 1
}
```
