Common record fields: id (namespaced ASCII <=185 chars), kind, status, summary (<=180 chars), digest (<=1800 chars), body (<=16000 chars), tags (<=16), refs (<=40 namespaced IDs), evidence (<=16 locators), checked_at (ISO UTC), source_revision, expected_revision (0 creates). Omit optional fields if unknown. Only approved derived data.

Status: observed/verified/partial/stale.
```json
{
  "id": "ticket:demo-jira/DEMO-123",
  "kind": "ticket",
  "status": "observed",
  "summary": "Duplicate refund",
  "digest": "Symptoms, candidates, hypothesis, open checks",
  "refs": [
    "repo:demo-bb/demo/ledger"
  ],
  "evidence": [
    "demo-jira/DEMO-123 updated synthetic"
  ],
  "expected_revision": 0
}
```
