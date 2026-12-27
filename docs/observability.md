# Observability and inspection

The UI is disabled by default. Set KB_ENABLE_UI=true and a distinct 64-hex-character KB_UI_TOKEN (or KB_UI_TOKEN_FILE with an operator-mounted file), then recreate the container and open /ui. The HTML/JS/CSS shell is public but contains no data or configuration secrets; every data API request requires the separate UI bearer token; the MCP token is not accepted. The browser sends Authorization on same-origin fetch requests. The token exists only in page memory; lock or reload clears it and rendered data. There are no cookies, localStorage, third-party scripts, or public data endpoints. Do not expose the service publicly. All authorized clients have the same knowledge scope; the UI credential cannot authorize MCP writes, but still grants access to all stored knowledge. Disable it with KB_ENABLE_UI=false and recreate the container.

For reverse proxies, forward /ui and the entire /ui/ subtree, and /mcp. Preserve Authorization, use HTTPS, avoid logging headers or request bodies. The read-only JSON endpoints use POST so IDs and search terms are not placed in URLs. Rendered record text is literal, not HTML. No data editing, upstream calls, imports or deletes are exposed. Lists are paged; revision body reads use a pinned revision. Very large fields may require additional pages. Inventory counts describe known records, not proof that all upstream resources were enumerated.

## Metrics

The SQLite kb_tool_metrics table aggregates by UTC day and fixed MCP tool name. It stores counts, function errors, serialized argument payload bytes, returned text bytes, total execution microseconds, known-revision omissions and returned item counts. Report covers the current day and preceding 29 UTC days. Old buckets are pruned during successful metric writes. No query text, IDs, record popularity, bearer tokens, user identity, individual event logs or upstream contents are stored by metrics. Inspection requests and MCP protocol errors before a tool function is invoked are not counted.

These are payload measurements, not provider token counts, end-to-end latency, actual knowledge reuse, or repository recall. The counters are best-effort; metric writes run outside knowledge transactions with a short lock timeout. A metric failure does not change a tool result. The latency measurement excludes the metrics write itself. No metrics data existed before this release. No external telemetry or monitoring dependency.

Use host-side instrumentation for actual tokens, source tool usage, agent task success and investigation time. The omitted count is a retrieval optimization indicator, not proof of token savings. Evaluate quality separately with labeled cases.

## Migration

Schema version 3 adds aggregate metrics and typed-link tables as needed. Versions 0, 1 and 2 migrate transactionally after automatic backup; existing knowledge rows are unchanged. Back up before upgrade. See [upgrade](upgrade.md).

## Health

GET /healthz returns only ok or unavailable, with status 200 or 503. It checks database metadata via a short read-only connection. The Docker healthcheck calls this endpoint locally. It does not check upstream MCP access or prove the quality of knowledge.
