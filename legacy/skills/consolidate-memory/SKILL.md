---
name: consolidate-memory
description: Persist discoveries, reconcile contradictions, and record every investigation attempt.
---
# Consolidate
Search exact IDs first, then similar claims. Prefer atomic findings with stable UUIDs, source locators, scope, observed revision, status and check date. Separate hypotheses from verified claims. On contradiction create a new finding linked to the old one; mark disputed/superseded only with evidence. Preserve history. Update catalog and ticket summaries by read/reconcile/compare-and-swap where supported. If no new fact, do not fabricate one. Record failed hypotheses and unavailable tools in run receipt. Save referenced notes first, then a new run note in directory runs with unique title Run UUID and metadata locked=true last. Use the actual returned permalink, not a guessed path. Read it back, check UUID/ticket/outcome and all referenced notes exist. If incomplete, report partial persistence and resume safely; never overwrite a finalized receipt. Use kb_get_template for note bodies. For no durable new knowledge use outcome no_new_knowledge only when investigation itself had no unresolved failure; otherwise use partial/blocked/failed.
