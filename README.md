# Internal Knowledge Base v2

Deploy a context-efficient self-hosted engineering memory MCP server. The AI host alone reads Jira and Bitbucket through its existing authorized read-only MCPs. This service has no corporate credentials, API connectors, Git mirrors, LLM calls or autonomous upstream access.

## Deploy

Use an approved internal network/storage compartment with identical data-access scope for all authorized clients.

```bash
git clone https://github.com/HRAshton/InternalKnowlangeBase.git
cd InternalKnowlangeBase
git switch feature/agent-memory-mvp
export KB_TOKEN="$(openssl rand -hex 32)"
docker compose up -d --build
```

Bind is loopback only: http://127.0.0.1:8765/mcp. Publish via approved TLS reverse proxy. The default Docker volume holds the SQLite database, FTS index, record revisions, discovery queue and investigation sessions. See [deployment](docs/deployment.md). Keep the generated token in an approved secret store for reuse by clients and future deployments. Do not print it or commit it.

The default Compose configuration passes `KB_TOKEN` from the shell or a local ignored `.env` (see `.env.example`). Both gateways also support `KB_TOKEN_FILE`. Use the optional `compose.secrets.yaml` override for mounted secret-file mode; see [deployment](docs/deployment.md). Missing or invalid token prevents startup.

Generic host configuration (adapt transport/auth syntax to your host):
```json
{"mcpServers":{"engineering-kb":{"type":"http","url":"https://kb.internal.example/mcp","headers":{"Authorization":"Bearer SECRET_FROM_APPROVED_STORE"}}}}
```

First prompt:
> Use engineering-kb. Call kb_start and load bootstrap. Enumerate every authorized Bitbucket repository and fully initialize the catalog in bounded batches, checkpointing progress. Fetch sources only through existing read-only MCPs. Then use the investigate workflow on future Jira tasks, including mandatory result persistence and opportunistic discovery of new repositories.

Normal prompt: "Investigate DEMO-123 using engineering-kb."

## Architecture
AI -> authenticated MCP gateway -> structured SQLite context store. No upstream network access needed. No full-source index; repository profiles, historical investigation results, ticket/PR summaries and findings are indexed. Initial catalog is comprehensive over accessible repos, metadata-first; later discoveries join the pending queue. Indexing is AI-driven.

Primary engine uses local FTS5, exact identity and one-hop relations, evidence/freshness-aware ranking, budgeted L0/L1/L2 retrieval, CAS history, atomic batch writes and durable sessions. It needs no embedding models. Prior Basic Memory implementation is kept under optional legacy profile at port 8766, with separate notes and **no automatic synchronization or migration**. V2 intentionally uses one authoritative structured store so receipts and index updates are transactional.

| Tool | Use |
| --- | --- |
| kb_start | compact policy + coverage |
| kb_get_workflow / kb_get_template | lazy single skill or schema |
| kb_search | L0 ranked search; empty query enumerates inventory |
| kb_prepare_investigation | diverse L0 candidate packet |
| kb_expand | L1 batch digest/evidence |
| kb_read | L2 revision-pinned paged field |
| kb_observe_repositories | deduplicated discovery queue |
| kb_new_run_id / kb_checkpoint | start and persist session |
| kb_sessions / kb_resume | find and recover sessions |
| kb_commit | CAS batch and atomic final receipt |

Budgets are conservative serialized ASCII JSON byte counts (named max_tokens for client convenience), **not model tokenizer measurements**. They cover returned payload, not tool schemas, protocol wrappers, reasoning or Jira/Bitbucket responses. L0 ~100–400 bytes typical, default 1800 search / 3000 prepare; L1/L2 default 4000; recovery default 2000. Do not blindly request every page.

## Validation
```bash
python -m unittest discover -s tests -v
python scripts/benchmark_context.py
```
See [architecture](docs/architecture.md), [acceptance checks](docs/acceptance.md), [policy](AGENTS.md) and [workflows](skills/). Offline tests and synthetic benchmark require Python with SQLite FTS5, no corporate access. Integration requires deployed MCP host.

## Limits and security
Shared bearer token is not per-user ACL/audit. Use separate instances per access scope and approved outbound denial, TLS and backups. Never commit real repository IDs, ticket/PR data, derived notes, logs, secrets or database files to public Git. Server-side receipt atomicity applies when client calls kb_commit; a host gate is needed to force the agent to call it. Search is lexical and graph-based, not embeddings; ranked query candidates capped (600 overall, 60 per type for prepare); inventory enumeration not capped. Offset pages can shift during concurrent writes. Revision-pinned body reads remain stable. Source changes checked by AI, not watched by service. No automatic semantic consolidation; agent reconciles findings using CAS.
