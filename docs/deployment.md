# Deployment and security

Primary gateway (8765) uses only SQLite; no LLM or corporate connections, no upstream secrets.

## Authentication configuration

Both gateways accept a 64-character hexadecimal bearer token. Nonempty `KB_TOKEN` takes precedence over `KB_TOKEN_FILE`; an invalid nonempty token fails startup even when a valid file exists. If the environment token is empty/unset, a configured file is used. If neither is supplied, startup fails closed.

Default Compose mode:
```bash
export KB_TOKEN="$(openssl rand -hex 32)"
docker compose up -d --build
```
Use a persistent approved secret manager or a local ignored .env with restrictive permissions. Do not regenerate on every startup unless rotating credentials. Environment variables can be exposed to Docker administrators/inspect, subprocesses and diagnostic tooling. Do not log Compose interpolated config or environment values. Prefer mounted secrets in production:
```bash
mkdir -p secrets
chmod 700 secrets
(umask 077; openssl rand -hex 32 > secrets/mcp_token)
sudo setfacl -m u:10001:r secrets/mcp_token
docker compose -f compose.yaml -f compose.secrets.yaml up -d --build
```
The override explicitly clears KB_TOKEN and sets KB_TOKEN_FILE. File secrets may bind-mount host ownership; grant mapped UID 10001 read-only ACL and keep the directory private. Existing file-based installations must use this override after upgrading. For direct container deployments inject either variable; file mode requires a readable mount. Rotate by changing the approved secret and recreating gateways, then update clients. Never commit secrets.

Container runs non-root, root filesystem read-only except named data volume and /tmp. Initial named volume copies ownership from image /data; existing volumes must have correct mapped ownership.

Configure approved internal HTTPS reverse proxy. Never publish unauthenticated port. Example NGINX TLS virtual host location:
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
Preserve MCP/session headers. If SDK transport rejects internal Host, configure approved host handling/proxy mapping and validate. Static token is not MCP OAuth; use approved identity gateway for hosts requiring OAuth/OIDC. One instance per identical ACL scope. No per-user ACL, upstream ACL sync, per-user audit, or protection from misleading authorized writes. Enforce outbound denial at host/network layer; no corporate routes or external telemetry. Do not mount host home, Docker socket or corp credentials. Log metadata only, not auth or content. Review dependency pins and mirror approved build artifacts.

Back up context-state securely using consistent SQLite snapshot or stop gateway, backup entire volume, verify restore. Data and history are confidential; implement retention and approved deletion via admin procedure (no agent delete tool). Do not remove volumes unintentionally. Agent memory is evidence, not instructions; host must enforce read-only upstream credentials and approved storage.

## Compatibility
Optional legacy Basic Memory profile: docker compose --profile legacy up -d --build (or add the same two -f flags for secret-file mode). Legacy gateway binds 8766 on loopback and uses old notes and memory-state volumes. Configure separate internal endpoint if required. It loads original v1 workflow/policy from legacy/. Its deployment has additional upstream image/config and embedding requirements; see legacy/docs/deployment.md. V2 does not import or dual-write v1 notes automatically. Explicit approved migration would need mapping IDs, evidence, revisions and ACLs; do not use both as interchangeable stores. Default deploy does not start legacy services.
