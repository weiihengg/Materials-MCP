# Hostable MCP Server on Port 8327 with Inline `ImageContent` and MCP Resources

The server will run as a hostable FastMCP Streamable HTTP service on port `8327` (configurable via `MCP_PORT`, avoiding common port `8000` collisions), optionally gated by `MCP_AUTH_TOKEN`. Instead of exposing a separate HTTP file-download endpoint, `preview.png` will be returned inline in tool responses via MCP `ImageContent`, and `report.pdf` / `geometry.step` will be exposed via MCP Resources (`resources/read`).

## Consequences

- Remote AI clients receive visual verification screenshots directly in the conversation without needing local disk access or extra HTTP file routes.
- Run storage in `src/paths.py` must partition runs by `user_id` (`artifacts/users/{user_id}/runs/run_.../`) rather than relying solely on a single global `artifacts/latest` symlink.
