---
name: analyze-pr
description: Analyze linked pull requests and reuse only matching prior revisions.
---
# Analyze PR
Get repository identity, PR ID, live state, head/base SHA or equivalent diff identity, related tickets and available changes/comments through Bitbucket MCP. Look up exact prior review by repo + PR + revision. A new revision requires reanalysis; lack of revision means no reusable revision-level claim. Review changed areas, rationale, relation to ticket, plausible side effects, contradictory evidence and unreviewed scope. Record analysis_status (complete/partial/failed/skipped), upstream PR state and fix_validation (not_tested/static_only/verified/failed/unknown) separately. Store revision note or, if no revision known, limitation in run. Never publish comments or change the PR.
