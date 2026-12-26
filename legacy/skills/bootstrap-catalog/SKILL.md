---
name: bootstrap-catalog
description: Initialize or resume repository inventory using read-only corporate MCP.
---
# Bootstrap
1. Ask for authorized workspace scope only if it is not configured or inferable from tool results. Read inventory checkpoint(s); use namespaces for instances/workspaces.
2. Enumerate accessible repositories using available Bitbucket MCP operations and pagination. If listing is unavailable, seed from explicitly known repositories and Jira PR links; record incomplete coverage.
3. Process a bounded batch (default 10). For each repository, check existing profile and revision; inspect README, manifests, directory structure and relevant interfaces if available. Avoid full file dumps. Use kb_get_template(repository).
4. Save a profile with stable repo identity, purpose, stack, aliases, domains, dependencies, Jira associations, evidence and last checked revision/date. Mark unknowns; do not assume every repo is a service.
5. Search for duplicates, write/update safely, verify read-back. Save inventory checkpoint with cursor, counts, inaccessible items and failures after each batch; retry failed entries separately.
6. Continue within the allowed tool/time budget. Return complete only after all pages and items are accounted for; otherwise return checkpoint and remaining scope. Report indexing failures separately.
