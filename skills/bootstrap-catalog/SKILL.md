---
name: bootstrap-catalog
description: Fully initialize the catalog of all authorized accessible repositories.
---
# Bootstrap
1. Find existing bootstrap session via kb_sessions(scope,mode=bootstrap); resume or allocate kb_new_run_id and checkpoint. Scope identifies the approved Bitbucket instance/workspace.
2. Enumerate ALL accessible repos through Bitbucket MCP, paginated. For each page call kb_observe_repositories with exact namespaced IDs and empty source (enumeration only). Checkpoint cursor and counts after each page. If listing is unavailable, mark coverage incomplete; seed from authorized links.
3. Process the queue in batches of 10: kb_search(kind=repository,status=pending). Inspect README, manifests, tree and interfaces via Bitbucket MCP. Use repository template: summary, aliases/tags, purpose, dependencies/refs, evidence, revision and checked_at. kb_commit batches with expected_revision from L0. Record failed/inaccessible/partial profiles with evidence or limitation; retry separately. Never call indexed for an uninspected profile. Always take the first pending page after changing statuses; offsets shift.
4. Continue until enumeration is complete and every accessible repository has a real profile or explicit blocker; report counts and unresolved failures. Save cursor, coverage, pending checks and completion in checkpoint. New repositories discovered later use observe, not a full rescan.
