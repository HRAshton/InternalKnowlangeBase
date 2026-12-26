# Deployment and security

## First start

The Compose setup uses official Basic Memory and a small FastMCP proxy. The backend has no published port and uses an internal network. The gateway publishes only on 127.0.0.1:8765. It authenticates every HTTP request with a constant-time comparison of a 64-hex-character bearer token. No token appears in Git or environment variables. Use an enterprise TLS reverse proxy on the host; clients must not send credentials over plain HTTP outside loopback.

Compose file secrets are typically bind mounts and do not remap UID/GID. Before first start grant UID 10001 read-only access to secrets/mcp_token (e.g. on Linux: sudo setfacl -m u:10001:r secrets/mcp_token). Keep the directory private, verify container access and avoid world-readable permissions. In rootless/container-remapped environments use the mapped UID or an approved secret manager. Rotate by replacing the file and recreating the gateway.

Example reverse proxy (NGINX snippet inside a separately configured TLS virtual host):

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

Configure internal DNS, trusted TLS certificates, network allowlists, rate limits and access log redaction at the edge. Do not log Authorization, request/response bodies or URL query secrets. Clients needing dynamic OAuth discovery require an approved OAuth/OIDC gateway; static bearer is not a full MCP OAuth flow.

## Storage and network

Use one instance per security compartment whose authorized users can all see the same data. Basic Memory is not a multi-tenant permission boundary. The gateway filters discovery and rejects direct calls to non-allowlisted tools, including delete and project administration; edits and overwrites require a revision checksum. This is a limited guard, not content moderation or per-note access control. Do not grant a token to an untrusted writer. Future production hardening: per-principal identity, upstream ACL-aware partitioning, append-only audit, note moderation and backup retention.

The memory backend has an internal Docker network; do not mount host home, Docker socket, upstream credentials or arbitrary repositories. The gateway also has a frontend network to publish its loopback port. Enforce outbound denial for both services at the host/network layer (allow gateway-to-memory only; do not rely on Docker isolation alone). Never configure cloud routing, remote embedding providers or external telemetry. Verify default local project main on first boot. For semantic search, preload approved model files into the local cache during a controlled build; otherwise keyword fallback may be the only available retrieval. See upstream configuration and verify model/runtime behavior before allowing corporate data. Image pulls/builds may use approved internal registries.

Both named volumes hold sensitive information (notes and DB/config); encrypt storage, apply access controls and retention. Back up both with service stopped or a consistent snapshot. Test restore on an isolated instance. Do not use docker compose down -v unless intentionally erasing data. Index can be rebuilt from Markdown with upstream tooling. Use a private approved backup target, never this GitHub repository.

## Maintenance

The gateway and workflows are code, updated through normal review/build. Never treat writable Markdown notes as policy. Upgrade dependencies only after smoke and regression testing. A single shared token cannot attribute authorship to individual users; use approved identity infrastructure when needed.

Upstream references: https://docs.basicmemory.com/reference/docker ; https://docs.basicmemory.com/reference/configuration ; https://docs.basicmemory.com/concepts/semantic-search ; https://github.com/basicmachines-co/basic-memory (AGPL-3.0; provide applicable source and notices when distributing/deploying).
