---
name: investigate-ticket
description: Investigate with bounded context and persistent write-back.
---
# Investigate
1. Read live ticket via Jira MCP. Use namespaced ticket ID; kb_sessions(scope=ticket,mode=investigate) and resume open work when appropriate, otherwise new run ID + checkpoint. Never reuse a finalized session.
2. Call kb_prepare(target=ticket,query=symptoms,max_tokens=3000,session_id=active UUID). On later retrieval, include known_revisions only for records still in context; reset after compaction. The original kb_prepare_investigation remains supported. Expand only selected IDs in one batch; read specific evidence/body fields using revision and offset. Search older Jira issues and PRs as needed, with small upstream pages. Recheck stale claims. Use kb_get_relations for selected entities only; store supported typed relations on refs, never invent them.
3. Observe newly encountered repo IDs from tickets, PRs and history. Index at most one relevant pending repo inline; defer other discoveries. Checkpoint after discovery and before large reads/compaction (phase, IDs, hypotheses, pending checks, next action).
4. Analyze code, linked PRs and contradictory evidence. Record tested/rejected hypotheses, limitations, root cause confidence. Do not equate merged with tested.
5. Use consolidate workflow: kb_commit atomic batch plus receipt and expected session revision. If more than 25 records, commit preceding batches first; final batch and receipt atomically close session. Read run receipt back by returned ID. Return findings with source references and separate persistence status.
