# Internal Knowledge Base

Self-hosted engineering memory for AI agents that investigate Jira tickets and Bitbucket repositories through existing read-only MCP connections.

Deploy once inside an approved network. Connect an agent to one additional MCP endpoint, then ask it to initialize the catalog, investigate a ticket, or refresh knowledge. The agent is the curator; this service has **no Jira or Bitbucket credentials, connectors, source mirrors or direct corporate API access**.

## Architecture

```mermaid
flowchart LR
    J[Jira read-only MCP] <--> A[AI host]
    B[Bitbucket read-only MCP] <--> A
    A <-->|Authenticated MCP over HTTPS| G[Knowledge gateway]
    G --> W[Read-only workflow instructions]
    G <--> M[Basic Memory MCP]
    M <--> D[(Private Markdown + search index)]
```

Basic Memory provides persistent notes, keyword/semantic search and graph relations. The gateway exposes its MCP tools alongside immutable workflow instructions. The agent reads upstream sources, derives approved facts and writes them back. No LLM API key is needed by this service.

## Deploy

Prerequisites: Docker Compose v2, approved dependency images, an internal TLS reverse proxy, and authorization to persist derived corporate data. One deployment per group of users with identical data-access scope.

```bash
git clone https://github.com/HRAshton/InternalKnowlangeBase.git
cd InternalKnowlangeBase
git switch feature/agent-memory-mvp
mkdir -p secrets
chmod 700 secrets
(umask 077; openssl rand -hex 32 > secrets/mcp_token)
sudo setfacl -m u:10001:r secrets/mcp_token # Linux; see deployment for UID mapping
docker compose up -d --build
docker compose logs --tail=50
```

The service binds only to host loopback, at http://127.0.0.1:8765/mcp. Configure your existing internal HTTPS reverse proxy to forward /mcp to that address (all methods, preserve Authorization and MCP headers, disable response buffering, use appropriate streaming timeouts). Do not publish the backend port. See [deployment and security](docs/deployment.md) before using real data. The default storage uses Docker volumes, outside the public Git checkout.

The example pins the upstream Basic Memory image to 0.24.1 and FastMCP to 2.14.7; these are starting versions, not a security certification. Review/update pins and mirror approved artifacts internally; run the acceptance checks against the exact approved build. The gateway uses a static high-entropy bearer secret for the MVP. If your organization requires OAuth/OIDC, replace this with its approved identity gateway before production use.

## Connect an AI

Generic MCP client config (adapt to your host; substitute the secret via its secret management feature, not source control):

```json
{
  "mcpServers": {
    "engineering-kb": {
      "type": "http",
      "url": "https://kb.internal.example/mcp",
      "headers": {"Authorization": "Bearer YOUR_SECRET_FROM_SECRET_STORE"}
    }
  }
}
```

Keep the existing read-only Jira/Bitbucket MCP servers configured in the AI host. The host must be able to reach the internal endpoint and support Streamable HTTP plus authorization headers (or an approved adapter).

First prompt, no local skills installation required:

> Use engineering-kb. Call kb_get_workflow with workflow=bootstrap. Use only the existing read-only Jira and Bitbucket MCP connections for upstream data. Initialize the repository catalog in batches of 10, save progress and resume from checkpoints. Do not persist data outside the approved scope.

Normal usage:

> Investigate DEMO-123 using engineering-kb. Load the investigate workflow. Find relevant repositories and historical tickets/PRs. Save the investigation result, including failed hypotheses and new findings, before answering.

Other workflows: discover, analyze-pr, consolidate, refresh. Call kb_get_workflow for their instructions. The MCP server also advertises a prompt named engineering_workflow. AGENTS.md is available for hosts that support persistent trusted instructions.

## Validate before use

- `python -m unittest discover -s tests -v` runs offline policy/receipt tests.
- Follow [acceptance checks](docs/acceptance.md) with synthetic data, then verify persistence after a restart.
- Check gateway authentication, corporate write denial, project routing and network egress. An index may need an approved local embedding model cache; keyword search is the fallback.

## Design

[Architecture and schema](docs/architecture.md) | [Deployment/security](docs/deployment.md) | [Agent policy](AGENTS.md) | [Templates](templates/) | [Workflows](skills/)

The public source repository contains synthetic examples only. **Never commit corporate repository names, ticket/PR content, code, notes, embeddings, tokens, runtime DBs or logs.** Do not persist any derived data unless your organization's policy permits it.

## MVP limits

The server stores and retrieves notes; it does not autonomously call corporate systems, detect code changes, or run investigations. All upstream indexing and refresh are AI-driven. Bootstrap is metadata-first, not full-source mirroring. Mandatory write-back is a workflow contract; a host-side completion gate is needed to enforce it against an agent that ignores instructions. A shared bearer token grants all participants the same access to a single compartment; there is no upstream ACL sync or per-user audit. The gateway allowlists note operations and requires revision guards, but authorized users can still create misleading notes. Separate deployments for different access scopes.
