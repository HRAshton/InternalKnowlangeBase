Inventory is session checkpoint, not generic record. kb_checkpoint(session_id,scope,mode="bootstrap",state,expected_revision).
```json
{"phase":"profile","cursor":"opaque-page-token","enumeration_complete":true,"listed":100,"profiled":90,"failed":2,"pending_checks":["retry 2 profiles"],"next_action":"process pending catalog","coverage":"partial"}
```
Actual cursor and counts only. Persist after each enumeration/profile batch. State <=12000 serialized bytes.
