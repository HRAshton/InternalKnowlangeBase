---
name: investigate-ticket
description: Investigate Jira tickets, use related PRs and persist the result.
---
# Investigate
1. Allocate a run ID; check prior ticket/run notes. Read live Jira issue, comments, status, relationships and available PR links. Record source timestamps.
2. Load discover workflow, find candidate repositories, inspect live code/diffs/history with available read-only tools. Search similar historical Jira issues using symptoms and exact identifiers. Load analyze-pr for linked PRs; compare revisions before reusing reviews.
3. Track hypotheses, supporting and contradicting evidence, failed queries, attempted investigations and uncovered architecture. Distinguish confirmed observations, inference, and speculation. Do not claim a fix was tested unless it was actually verified by available evidence.
4. Record affected repos, likely root cause, alternative explanations, unresolved checks and recommendation.
5. Load consolidate workflow. Persist ticket summary, PR revision notes and atomic findings, then immutable run receipt, even if blocked or no new knowledge. Read receipt back. Report outcome separately from memory persistence state.
