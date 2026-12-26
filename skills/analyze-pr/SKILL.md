---
name: analyze-pr
description: Reuse prior PR analyses only for matching reviewed revisions.
---
# Analyze PR
Get live repository ID, PR number, head/base SHA, state and available diff/comments. Observe repository ID if discovered. Search exact pr:<instance>/<workspace>/<repo>/<number>@<head> (use anchor); expand only matching review. New head/base/diff identity requires reanalysis; preserve old review. Store upstream state, analysis_status (complete/partial/failed/skipped), fix_validation (not_tested/static_only/verified/failed/unknown) separately in digest/body, evidence and reviewed revision. Include unreviewed scope. If no head, record limitation in investigation rather than fabricate a verified revision. Never publish PR comments or edit source.
