Run records created only by final kb_commit. Receipt:
```json
{"run_id":"SESSION_UUID","ticket":"ticket:demo-jira/DEMO-123","outcome":"partial","summary":"Synthetic investigation summary","digest":"Key conclusions and next checks","evidence":["demo-bb/demo/ledger@synthetic-a:README.md"],"limitations":["PR base unavailable"],"finding_refs":[],"rejected_hypotheses":["HTTP retry not supported"]}
```
Outcomes complete/partial/blocked/failed/no_new_knowledge. Complete requires evidence; partial/blocked/failed require limitations. Summary <=180 chars, evidence <=16 locators. Final receipt immutable. Read run:<UUID> body after commit.
