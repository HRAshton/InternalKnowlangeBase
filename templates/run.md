---
title: Run UUID
type: investigation
---
# Run UUID

Replace placeholders. Save under runs/run-UUID.md. Receipt JSON is machine readable; use namespaced ticket and canonical note identifiers.

```json
{
  "run_id": "UUID",
  "ticket": "demo-jira/DEMO-123",
  "outcome": "partial",
  "summary": "Synthetic investigation summary",
  "evidence": ["demo-bb/demo/ledger@synthetic-a:path"],
  "limitations": ["PR base revision unavailable"],
  "finding_refs": [],
  "rejected_hypotheses": []
}
```

## Relations
- investigates [[Ticket demo-jira/DEMO-123]]
