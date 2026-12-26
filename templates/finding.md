Common record fields: id (namespaced ASCII <=185 chars), kind, status, summary (<=180 chars), digest (<=1800 chars), body (<=16000 chars), tags (<=16), refs (<=40 namespaced IDs), evidence (<=16 locators), checked_at (ISO UTC), source_revision, expected_revision (0 creates). Omit optional fields if unknown. Only approved derived data.

Status: hypothesis/verified/stale/disputed/superseded.
```json
{
  "id": "finding:00000000-0000-4000-8000-000000000001",
  "kind": "finding",
  "status": "hypothesis",
  "summary": "Kafka retry may duplicate refunds",
  "digest": "Inference; retry policy needs live verification",
  "refs": [
    "repo:demo-bb/demo/ledger",
    "ticket:demo-jira/DEMO-123"
  ],
  "evidence": [
    "demo-jira/DEMO-123"
  ],
  "expected_revision": 0
}
```
