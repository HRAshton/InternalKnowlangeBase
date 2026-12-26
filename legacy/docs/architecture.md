# Data model and retrieval

Logical note layout in Basic Memory project main (paths are illustrative; Basic Memory derives filenames from titles. Pass the appropriate directory and unique title to write_note, and use the actual permalink/file_path returned by the server as the canonical locator):
| Kind | Path | Identity |
| --- | --- | --- |
| Repository | repositories/<instance>/<workspace>/<repo>.md | Stable upstream repository ID; full namespace |
| Ticket | tickets/<instance>/<key>.md | Jira instance + key; stable issue ID if exposed |
| PR revision | prs/<instance>/<workspace>/<repo>/<pr>/<head>.md | Repository + PR ID + reviewed head, record base |
| Finding | findings/<uuid>.md | Atomic claim with evidence and status |
| Run | runs/run-<uuid>.md | Unique investigation attempt |
| Inventory | inventory/<scope>.md | Scan coverage and resume cursor |

Normalize safe slugs consistently, record original IDs and disambiguate collisions. Use unique namespaced titles and wikilinks; verify resolved targets. Search index and relation graph are derived from notes. A profile is not an exhaustive source-code index.

Evidence locators: ticket ID + updated timestamp; repo ID + revision + path + line range if available; PR ID + head/base + relevant section. Minimize content. Record observed vs inferred, verified_at, source status and review scope. Findings use hypothesis/verified/stale/disputed/superseded. Verified means supported by inspected evidence, not universally true.

Retrieval: exact ticket and PR identity -> related run notes -> catalog and relations -> keyword/semantic candidates -> live authorized MCP verification. Search globally within authorized memory if catalog routing misses. Prefer explicit links and actual code evidence over embeddings.

Refresh is AI-driven: compare upstream revisions during reuse or explicit refresh. Use 30 days as a starting soft TTL. A changed revision triggers targeted revalidation, not blanket invalidation. No automatic upstream observer.

Concurrent edits: use Basic Memory expected_checksum on existing notes, do not force overwrite. On conflict reread and reconcile. No multi-note transaction: save findings and links, then a run receipt with metadata locked=true (upstream v0.24 supports locked notes). A trusted host may validate receipt before allowing completion; shape validation does not establish truth or replace source verification.

Evaluate on labeled, approved cases: repository recall@5, unsupported claim rate, stale reuse, repeated failed hypotheses, completed memory writes, and tool calls/time with vs without memory.
