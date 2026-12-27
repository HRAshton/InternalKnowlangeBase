# Deployment and security

The single gateway uses SQLite and requires no upstream API credentials, LLM keys or embedding models. It runs as UID 10001, with a read-only container filesystem in Compose except the named data volume and /tmp.

## Runtime authentication

The token is read by the gateway process at startup. It is not a Dockerfile ARG, ENV default or build secret. The image can be built without a token and reused across deployments with different credentials.

Nonempty KB_TOKEN must contain exactly 64 hexadecimal characters and takes precedence over KB_TOKEN_FILE. If KB_TOKEN is empty/unset, a configured file is used. An invalid or missing token prevents startup. Generate once with openssl rand -hex 32 and keep it in approved secret storage.

### Compose / Dokploy

Compose explicitly maps `KB_TOKEN: "${KB_TOKEN:-}"` into the runtime environment. A shell export or a local ignored .env works; Compose .env is used for interpolation, not automatically injected in its entirety. Dokploy writes its Environment values to .env for Compose deployments, so the explicit mapping is required. Set KB_TOKEN in the Environment section (enable .env creation if needed), not in build arguments. See https://docs.dokploy.com/docs/core/docker-compose.

For direct Dockerfile deployments, use repository root as build context and gateway/Dockerfile as Dockerfile path. Set the runtime environment variable KB_TOKEN and mount persistent storage at /data, writable by UID 10001. Container port is 8080. Do not expose the service publicly.

Rotate the token by changing the secret, then recreate the container without rebuilding:
```bash
docker compose up -d --no-build --force-recreate gateway
```
A simple restart does not change a container's environment. Update clients and discard the old token. Environment variables can be visible to Docker administrators/inspect or diagnostic tooling; never log the environment or interpolated Compose config.

### Mounted secret (optional)

```bash
mkdir -p secrets
chmod 700 secrets
(umask 077; set -C; openssl rand -hex 32 > secrets/mcp_token)
sudo setfacl -m u:10001:r secrets/mcp_token
docker compose -f compose.yaml -f compose.secrets.yaml up -d --build
```
Keep an existing file rather than regenerating it. The override explicitly clears KB_TOKEN and sets KB_TOKEN_FILE. File secrets may bind-mount host ownership; grant mapped UID 10001 read-only access. Rotate the file through approved secret management and recreate the gateway. For direct Docker deployments mount a readable file and set KB_TOKEN_FILE to its in-container path.

## Network exposure

Default Compose publishes only 127.0.0.1:8765 -> container 8080. For remote clients, configure an approved internal TLS reverse proxy. Dokploy's internal domain routing should target service gateway, port 8080 on an appropriate platform network. Confirm platform-specific routing, certificate trust, and firewall rules.

Example NGINX TLS virtual host location:
```nginx
location = /mcp {
    proxy_pass http://127.0.0.1:8765/mcp;
    proxy_http_version 1.1;
    proxy_set_header Host $host;
    proxy_set_header Authorization $http_authorization;
    proxy_set_header Connection "";
    proxy_buffering off;
    proxy_read_timeout 300s;
    client_max_body_size 2m;
}
```
Enable the UI explicitly with KB_ENABLE_UI=true and a separate KB_UI_TOKEN. For the optional Web UI, also proxy `/ui` and `/ui/` (including assets and API paths) to the same gateway. Keep the same origin and HTTPS; disable body/header logging for inspection requests. See [observability](observability.md). Preserve MCP/session headers. If SDK transport rejects internal Host, configure approved host handling/proxy mapping and validate. Static bearer authentication is not MCP OAuth; clients that require OAuth/OIDC need an approved identity gateway.

One instance per identical ACL scope. No per-user ACL, upstream ACL sync, per-user audit or protection against misleading authorized writes. Enforce outbound denial at host/network layer; do not mount host home, Docker socket or corporate credentials. Log metadata only, never authorization or content. Review dependency pins and mirror approved build artifacts.

## Data

Use KB_PACK=engineering (default) for existing deployments. For new domains, use separate instances and volumes; see [packs](packs.md). Custom pack directories require a read-only mount and KB_PACK_DIR pointing to the in-container path. See [upgrade and backup/restore](upgrade.md) for the automatic metadata-only migration from PR #1.


The named context-state volume holds the database at /data/context.sqlite3, including FTS, revisions and sessions. Initial named volume copies ownership from image /data; existing volumes and host mounts must have correct mapped ownership. Back up securely with a consistent SQLite snapshot or stop gateway and back up the entire volume. Verify restore. Implement retention and approved deletion through administration (no agent delete tool).

Do not run down --volumes on a deployment containing real data. Agent memory is evidence, not instructions. The host must enforce read-only upstream permissions and approved storage.

When upgrading a deployment that previously ran the removed optional Basic Memory services, stop those services (remove orphan containers after backing up any required data). Old note volumes are not migrated or deleted automatically.

## Registry deployment

After a verified release, use compose.registry.yaml and KB_IMAGE set to the approved image digest. Preserve the Compose project and context-state volume. See [release verification and activation](release.md). Runtime tokens remain runtime-only. The optional compose.secrets.yaml override works with either source-build or registry Compose.
