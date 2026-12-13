# 03: Hostable Streamable HTTP MCP Server

**What to build:** Expose `generate_cad_model` (returning `TextContent` + inline `ImageContent` of `preview.png`) and `run_static_fea` (returning numerical results + MCP Resource URIs) over Streamable HTTP on port `8327` (`MCP_PORT`), with optional `MCP_AUTH_TOKEN` Bearer auth and `run://{user_id}/{run_id}/{filename}` MCP Resources.

**Blocked by:** 01: Isolated Run Package & Parametric CAD Stage, 02: Static FEA Solver Pipeline

**Status:** done

- [x] `generate_cad_model` returns `run_id`, `semantic_faces`, and inline PNG `ImageContent`.
- [x] `run_static_fea` returns `max_displacement_mm`, `max_von_mises_mpa`, `safety_factor`, `verdict`, and resource URIs.
- [x] `run://{user_id}/{run_id}/{filename}` returns `geometry.step` and `simulation.dat` contents.
