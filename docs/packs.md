# Domain packs

One trusted domain pack per deployment/database. The default is engineering, preserving the original repository/ticket/PR/finding/run IDs, statuses, workflow names and MCP methods. Set KB_PACK=research for a new instance using source/question/experiment/finding/run. Keep the original volume for engineering; use a separate Compose project/volume for research, and avoid binding the same host port.

A pack is a directory containing pack.toml, AGENTS.md, workflow files and templates. Start from packs/research or packs/engineering. The TOML declares:

- id and manifest format
- entity kinds, unique lowercase ID prefixes, statuses, required evidence/version statuses, ranking/freshness statuses
- resource, case, finding and run roles (four distinct kinds)
- receipt_key (ticket for engineering compatibility, target for generic packs)
- retrieval order and freshness TTL
- workflow and template file mappings

The resource role supports pending/indexed, with indexed requiring evidence; run statuses are the fixed receipt outcomes. At least bootstrap/investigate/refresh workflows and all entity templates plus inventory must exist. File paths must resolve inside the pack directory. Packs contain trusted text/config only; no executable plugins and no MCP write access to them.

For a custom pack, mount its directory read-only into the container and set KB_PACK_DIR to its in-container path, e.g. /app/custom-pack. This takes precedence over KB_PACK. For Compose add a read-only bind mount via an override. Do not put the pack inside a directory the agent can write. Use a new database. Existing databases are bound to the pack identity and storage signature (kinds, prefixes, statuses, evidence rules, roles, receipt field). Changes to those invariants require an explicit migration; incompatible packs are refused rather than silently reinterpreting data. Policy text and ranking can change without a data migration.

MCP: call kb_start, then kb_get_schema for detailed entity/status rules; kb_get_workflow and kb_get_template load a single item. kb_prepare(target,query) and kb_observe_resources(resources,source) are generic. Engineering clients can keep kb_prepare_investigation and kb_observe_repositories. Sessions use the same three modes bootstrap/investigate/refresh; final receipt key is pack-defined. This is a declarative framework, not arbitrary per-pack executable logic or multi-tenant ACL enforcement.

## Context reuse

Pass known_revisions={"repo:demo/ws/ledger":3} to kb_prepare only for records actually retained in the current context. The server omits identical recent revisions and returns known_omitted. Stale, review_due and unknown freshness records remain eligible even at the same revision. New/changed records are still returned. An optional session_id validates scope and open investigation state. Keep query and known_revisions unchanged while paging; after compaction reset the map unless those records remain available. No implicit server-side assumptions about what an AI remembers; checkpoint/resume remains explicit. This avoids duplicate retrieval but does not guarantee lower end-to-end token use.

## Typed relations and ranking

Existing refs remain the canonical graph. An optional relations array on a record annotates targets in refs, e.g. [{"target":"ticket:demo/T1","type":"affects"}]. Each target must be a distinct namespaced ID in refs. Omitting relations preserves annotations for retained refs (backward compatibility); specifying an empty list clears annotations; specifying a list replaces them. Unannotated refs are related_to. All changes participate in CAS and revision history. Use kb_get_relations for incoming/outgoing links, or kb_read(field="relations",revision=...) for historical outgoing relations. Existing snapshots are interpreted as related_to without rewriting them.

Declare [relations] in pack.toml with type names and integer ranking boosts from -20 to 20. related_to is reserved with weight zero. The strongest configured annotation contributes to anchor-based ranking; unrecognized historical annotations remain readable and have zero weight. This is a bounded heuristic, not a semantic validator. [retrieval.ranking] can override the base exact, linked, lexical, verified, and stale_penalty weights within validated ranges. Base exact > linked > lexical order is required; final ranking also incorporates status, relation weights and candidate position. No external graph database or embeddings are required. 
