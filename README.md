# Internal Knowledge Base

[![License: 0BSD](https://img.shields.io/badge/license-0BSD-blue.svg)](LICENSE)
[![CI](https://github.com/HRAshton/InternalKnowlangeBase/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/HRAshton/InternalKnowlangeBase/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/HRAshton/InternalKnowlangeBase)](https://github.com/HRAshton/InternalKnowlangeBase/releases)
[![GHCR image](https://img.shields.io/badge/container-GHCR-blue?logo=docker)](https://github.com/HRAshton/InternalKnowlangeBase/pkgs/container/internalknowlangebase)
[![REUSE compliance](https://api.reuse.software/badge/github.com/HRAshton/InternalKnowlangeBase)](https://api.reuse.software/info/github.com/HRAshton/InternalKnowlangeBase)
[![OpenSSF Scorecard](https://api.scorecard.dev/projects/github.com/HRAshton/InternalKnowlangeBase/badge)](https://scorecard.dev/viewer/?uri=github.com/HRAshton/InternalKnowlangeBase)
[![Renovate configured](https://img.shields.io/badge/Renovate-configured-blue?logo=renovatebot)](.github/renovate.json)
[![Codecov](https://codecov.io/gh/HRAshton/InternalKnowlangeBase/graph/badge.svg)](https://codecov.io/gh/HRAshton/InternalKnowlangeBase)

A self-hosted, source-agnostic Context Engine for AI agents: persistent knowledge, budgeted retrieval, discovery queues, resumable investigations and atomic write-back. Domain packs define the types of knowledge and workflows. Engineering (Jira/Bitbucket) is the default; research is a second built-in pack.

The AI agent reads its authorized sources through existing MCP tools (Jira and Bitbucket in the engineering pack). This server never connects to those sources directly and requires no corporate credentials, LLM API key or embedding model.

## Quick start (build from source)

Requires Docker Compose v2.

```bash
git clone https://github.com/HRAshton/InternalKnowlangeBase.git
cd InternalKnowlangeBase

# Generate once; keep this file private and reuse the token.
(umask 077; set -C; printf 'KB_TOKEN=%s\n' "$(openssl rand -hex 32)" > .env)

docker compose up -d --build
```

If .env already exists, keep it and configure its KB_TOKEN instead of regenerating it.

The MCP endpoint is `http://127.0.0.1:8765/mcp`. For remote clients, publish it behind an approved internal HTTPS reverse proxy. The SQLite database is stored in the named `context-state` volume and survives container recreation.

## Deploy a published image

After the first [verified release](https://github.com/HRAshton/InternalKnowlangeBase/releases), select its image digest from the release notes or `release.json`. Keep the same Compose project name and existing `context-state` volume.

```bash
# Use the actual approved digest from the release, not a placeholder.
export KB_IMAGE=ghcr.io/hrashton/internalknowlangebase@sha256:YOUR_APPROVED_DIGEST
docker compose -f compose.registry.yaml pull
docker compose -f compose.registry.yaml up -d --no-build
```

Set your existing runtime token in the private .env or Dokploy Environment. For Dokploy use compose path `compose.registry.yaml` and set KB_IMAGE. See [release policy and artifact verification](docs/release.md) before changing a production instance. Source-build Compose remains supported. No release will be published from a PR.

## Runtime configuration

| Environment variable | Description |
| --- | --- |
| `KB_TOKEN` | Required bearer token (64 hexadecimal characters), injected at runtime. |
| `KB_IMAGE` | Approved image tag or digest, required by compose.registry.yaml only. |
| `KB_TOKEN_FILE` | Alternative path to a mounted token file when KB_TOKEN is empty. |
| `KB_DB_PATH` | SQLite path (default: /data/context.sqlite3). |
| `KB_PACK` | Active domain pack: engineering (default) or research. |
| `KB_PACK_DIR` | Optional read-only mounted custom pack directory inside the container. |
| `KB_ENABLE_UI` | Enable read-only Web UI (default: false). |
| `KB_UI_TOKEN` | Separate 64-character hex read-only UI token; required when UI enabled. |

The Docker image does not need a token to build. Configure KB_TOKEN in your deployment platform's runtime Environment section, not Build Arguments. A changed token takes effect when the container is recreated; rebuilding the image is unnecessary.

### Dokploy

1. Create a Docker Compose service from this repository with compose path `compose.yaml`.
2. In Environment, set `KB_TOKEN` to a value generated with `openssl rand -hex 32`. Enable creation of the .env file if your Dokploy version exposes that switch.
3. Deploy. Compose maps the configured value into the running gateway container. For an approved internal TLS domain, select service `gateway`, container port `8080`, and use `/mcp` as the client endpoint path.

Do not configure the token as a build argument or publish the knowledge base to the public internet. Configure platform networking and outbound restrictions according to your internal policy. See [deployment and security](docs/deployment.md) for secret-file mode, direct Dockerfile deployment, and rotation.

## Upgrade existing deployments

Instances from PR #1 and PR #2 adopt the new metadata automatically at startup. Keep the same engineering pack, volume, path and token. Startup also creates an automatic pre-migration snapshot. Back up independently before upgrading; see [upgrade and rollback](docs/upgrade.md). No reindexing is required.

## Read-only Web UI

Optionally enable the UI with `KB_ENABLE_UI=true` and set a distinct `KB_UI_TOKEN` (generate with openssl rand -hex 32). Recreate the container, open `http://127.0.0.1:8765/ui` (or the approved internal HTTPS domain) and enter the UI token. It cannot authenticate to MCP. Inspect the resource catalog, records, historical revisions, relations, sessions and tool usage. No editing, deletion, source fetching, or extra frontend service. The token stays in page memory, not browser storage. Set `KB_ENABLE_UI=false` to disable the UI. See [observability](docs/observability.md) for proxy routing and measurement limits.

## Domain packs

The [engineering pack](packs/engineering) preserves the original API and entity IDs. [Research](packs/research) demonstrates a different domain. Custom packs use declarative TOML, workflows and templates; see [pack configuration](docs/packs.md). One pack per database/instance; do not switch an existing engineering volume to research.

## Connect your AI client

Configure your existing Jira and Bitbucket read-only MCP servers, then add:

```json
{
  "mcpServers": {
    "engineering-kb": {
      "type": "http",
      "url": "http://127.0.0.1:8765/mcp",
      "headers": {
        "Authorization": "Bearer YOUR_RUNTIME_TOKEN"
      }
    }
  }
}
```

Adapt the MCP configuration syntax to your client. Use the internal HTTPS URL for remote deployments. Store the actual token in the client's approved secret storage.

### Initialize once

> Use engineering-kb. Call kb_start and load the bootstrap workflow. Enumerate all authorized Bitbucket repositories and build the repository catalog in bounded batches. Save checkpoints and resume until the catalog is complete. Fetch sources only through existing read-only MCPs.

### Investigate a ticket

> Investigate DEMO-123 using engineering-kb. Search existing knowledge, verify relevant sources and persist the investigation result before answering.

The workflows also queue newly discovered repositories for indexing. Relevant new repositories can be profiled during an investigation; others remain pending.

## How it works

- SQLite FTS5 and explicit relationships rank repository and historical knowledge candidates.
- L0 summaries, L1 digests and L2 paged reads limit the amount of retrieved context.
- Revision checks, atomic batch writes and durable checkpoints preserve investigation history.
- Built-in MCP workflows guide initial indexing, discovery, ticket investigations, PR analysis and memory consolidation.

| Tool | Purpose |
| --- | --- |
| kb_start | Policy and catalog coverage |
| kb_get_schema / kb_get_workflow / kb_get_template | Active schema or one workflow/template |
| kb_search / kb_prepare | Compact ranked retrieval; optional known revisions |
| kb_prepare_investigation | Engineering compatibility wrapper |
| kb_expand / kb_read / kb_get_relations | Selective detail retrieval and typed relationships |
| kb_observe_resources / kb_observe_repositories | Deduplicated discovery; engineering wrapper |
| kb_new_run_id / kb_checkpoint / kb_sessions / kb_resume | Persistent working state |
| kb_commit | Atomic knowledge updates and final receipt |

Retrieval budgets measure serialized ASCII JSON bytes, not model-specific tokens. They exclude protocol overhead and responses from other MCP servers.

## Development

```bash
python -m unittest discover -s tests -v
python scripts/benchmark_context.py
python scripts/check_upgrade.py  # requires Git history
```

[Architecture](docs/architecture.md) · [Deployment](docs/deployment.md) · [Acceptance checks](docs/acceptance.md) · [Agent policy](AGENTS.md)

## Security and limitations

Deploy only in an approved data-access compartment. All clients with the bearer token share the same stored knowledge; upstream ACLs are not synchronized. Do not commit real corporate data, secrets or database files. Upstream refresh is AI-driven, search is lexical/graph-based rather than semantic, and a trusted host-side gate is needed to enforce mandatory write-back when an agent ignores instructions.

## Release and maintenance

Renovate is configured for one grouped dependency PR on Mondays, with squash automerge only after required CI succeeds. The Thursday release workflow skips unchanged trees, tests both architectures, scans the exact images, generates SBOMs, and signs and attests their index before promoting release tags. See [release policy](docs/release.md) for activation steps. Hosted REUSE, Codecov and Scorecard badges are live only after their respective services are registered or have run; they are not certifications.

## License

[BSD Zero Clause (0BSD)](LICENSE). Third-party dependencies retain their own licenses.
