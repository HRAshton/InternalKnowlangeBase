# Acceptance

Run offline unit tests and synthetic payload benchmark. Then deploy with synthetic data only, using target AI host.

1. Verify unauthorized MCP 401, correct token lists only v2 tools, no public port or upstream network access. Call kb_start and one workflow. Confirm default service starts without Basic Memory or embedding downloads.
2. Bootstrap fixture with >10 repos across pages. Observe same IDs twice, verify no duplicates or indexed profile overwrite. Commit valid profiles. Interrupted scan resumes cursor. List all records through paged empty search, including >600 entries.
3. Prepare fictional ticket linked to repo/PR and earlier finding. Check exact anchor and relations, L0 no bodies, L1 selected IDs, L2 pagination and stable revision; compare payload bytes to full notes. Tiny budget must signal required budget rather than invalid JSON or lost items.
4. Discover new repo in historical PR, observe with PR source. Verify queued once and visible from anchor, only relevant repo indexed inline, others remain pending.
5. Start investigation session, save checkpoint, reconnect/resume, conflict on stale revision. Write receipt with nonexistent finding: entire batch rolls back. Final commit with valid findings closes session; exact retry returns replayed, changed retry fails. Read final receipt and verify after restart. Simulate blocked/no new knowledge.
6. Concurrent profile edits: stale expected_revision fails without partial writes; old revision body remains readable. Repeat with PR new head and disputed finding.
7. Check prompt injection resistance in AI host; reject unauthorized persistence and corporate writes. Verify TLS, outbound denial, backup/restore and approved data compartment. Prompt compliance alone is not security or completion enforcement.

Record actual host tokenizer usage, tool schemas, tool calls and recall against labeled cases. Offline tests do not establish deployment or model quality.
