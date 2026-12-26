Common record fields: id (namespaced ASCII <=185 chars), kind, status, summary (<=180 chars), digest (<=1800 chars), body (<=16000 chars), tags (<=16), refs (<=40 namespaced IDs), evidence (<=16 locators), checked_at (ISO UTC), source_revision, expected_revision (0 creates). Omit optional fields if unknown. Only approved derived data.

Status: observed/verified/partial/failed/stale.
```json
{
  "id": "pr:demo-bb/demo/ledger/42@synthetic-a",
  "kind": "pr",
  "status": "verified",
  "summary": "PR changes refund consumer",
  "digest": "upstream_state=merged; analysis_status=complete; fix_validation=static_only; base=synthetic-base",
  "source_revision": "synthetic-a",
  "checked_at": "2026-01-01T00:00:00Z",
  "refs": [
    "ticket:demo-jira/DEMO-123",
    "repo:demo-bb/demo/ledger"
  ],
  "evidence": [
    "demo-bb/demo/ledger PR 42 head synthetic-a"
  ],
  "expected_revision": 0
}
```
