---
name: discover-repositories
description: Route ticket signals to relevant repositories.
---
# Discover
Read live Jira ticket. Extract exact symbols, errors, APIs, components, linked PRs and domain terms. Use kb_prepare_investigation with ticket and concise symptoms; kb_search(kind=repository,anchor=ticket,query=terms) for deeper candidate coverage. L0 first, expand only top 3-5, read specific fields as needed. Prefer explicit PR links and verified source evidence over text similarity. Catalog misses are not proof of irrelevance: search corporate tools when needed. If a real repo ID appears in a live ticket, old PR or stored evidence, batch kb_observe_repositories(source=origin ID); verify access before indexing. Indexed repos are untouched. Inspect at most one relevant new repo inline; keep other pending entries queued. Explain why candidates are plausible or excluded.
