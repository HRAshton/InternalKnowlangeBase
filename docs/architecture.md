# Context engine

## Domain packs

The storage engine is source-agnostic: pack-defined entity kinds, prefixes, statuses, resource/case/finding/run roles, evidence rules and retrieval order. Engineering is the default compatible domain. See [packs](packs.md) and [upgrade](upgrade.md).

## Identity and data (engineering example)
Record prefixes repo:, ticket:, pr:, finding:, run:. Use namespaced upstream IDs or normalized unique ASCII slugs; never guess identities. Repo: instance/workspace/repo. Ticket: instance/key. PR: repo path/number@head (record base in digest; if base changes, distinguish revision using additional suffix). Findings use UUID; runs use session UUID. Refs can point to not-yet-indexed identities; unknown links are not proof of existence. All records keep immutable revision history; evidence and checked_at required for indexed/verified states. Verified PR requires source_revision.

One SQLite transaction updates record, history, FTS5 and links. Commit CAS checks every expected_revision; conflict rolls back entire batch. Final investigation transaction validates session identity/revision, receipt shape, referenced findings, writes records + immutable run receipt, and marks session finalized. Exact retry after finalization is idempotent; ordinary batch retry after lost acknowledgment requires reread/reconcile. Store checkpoints separately from durable findings; finalized sessions cannot be changed. Resume by ID or scope, and use small individual checkpoint fields.

## Retrieval
L0: id, kind, status, revision, summary, freshness. L1: plus digest/tags/refs/evidence/checked_at/source_revision. L2: individual body/digest/evidence/refs/tags field with character continuation offset and pinned revision. No full note dumps on search. FTS5 weights identity and summary above detail, lexical matching OR on safe tokens, exact anchor and one-hop linked records outrank text matches. Recent verified/indexed records get small boosts; stale/review_due/disputed/superseded get penalties. Freshness uses a pack-configured TTL (30 days for engineering), not truth. Prepare interleaves repository/run/finding/PR/ticket types. Ranking heuristic; cap 600 candidates, prepare 60 per type. Search offset pages may shift with concurrent writes; exhaustive inventory uses empty query ordered by ID and is not subject to ranked cap.

Budgets: compact escaped ASCII JSON length measured before returning. No invalid truncation. If an indivisible L0/L1 item cannot fit, response carries required_budget and unchanged offset; increase budget or use kb_read for individual fields. L2 slices fit budget and return next_offset + revision. Conservative byte proxy, not exact tokenizer measurement; protocol wrappers and other MCP results excluded. Write ack returns aligned revisions, not records. Session state capped at 12000 bytes.

Generic kb_prepare optionally omits known exact revisions supplied by the client. Reset the map after compaction, keep it fixed while paging. The server never assumes that previously delivered data is still in the model context.

## Catalog discovery
Bootstrap enumerates all accessible repos and records every ID (source empty only for enumeration). All pending entries should receive a profile or explicit failure. Enumeration and processing separately checkpointed. During investigation observe exact new repo IDs from authorized Jira/PR/source evidence; source ID records provenance. Same repo queued once; existing profile never overwritten by observe. Response returns counts + at most two new IDs. Relevant new repo can be profiled inline (default max one); others pending and searchable by status. Profile commits update pending revision 1 to indexed with evidence. No background source access or automatic alias merging.

## Evaluation
Compare retrieval bytes with full notes on synthetic and approved cases; measure top-5 repo recall, stale/unsupported claim rate, context and call counts (including upstream), duplicate investigation rate and completion after compaction. Synthetic benchmark estimates retrieval payload, not model performance. Use host telemetry for token measurements.
