---
name: consolidate-memory
description: Deduplicate facts, version corrections and finalize every run.
---
# Consolidate
Search exact IDs, then similar facts. Use concise summaries and digests; detailed body only when useful. Atomic finding IDs are finding:<UUID>. Use refs for ticket, repo, PR, other finding IDs; evidence locators and checked_at for verified. Distinguish inferred vs observed. On contradiction write new finding and mark old disputed/superseded with evidence; existing revision history remains. Use L0 revision as expected_revision (0 creates); conflicts require reread/reconcile. Batch up to 25 records. For final investigation commit include session_id, expected_session_revision and receipt (run UUID, namespaced ticket, outcome, summary, evidence, limitations, finding_refs, rejected_hypotheses). Missing findings cause rollback. Read run body back and confirm. No-new-knowledge still requires receipt; blocked/partial/failed require limitations. Do not fabricate facts just to write. Report persistence failure separately.
