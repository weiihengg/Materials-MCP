# Materials-MCP (Prototype)

A self-hosted, headless Finite Element Analysis (FEA) MCP server powered by **build123d**, **Gmsh**, and **CalculiX (`ccx`)**, exposed over **Streamable HTTP** on port `8327`.

This prototype exposes the minimal 2-stage Human-in-the-Loop workflow:
1. **`generate_cad_model`** — generates a parametric rectangular beam (`model.py` + `geometry.step` + `metadata.json`) and returns an inline `preview.png` image for visual verification.
2. **`run_static_fea`** — meshes the verified STEP model in Gmsh, builds `simulation.inp`, runs `ccx`, and returns peak displacement, peak Von Mises stress, Safety Factor, `PASS`/`FAIL` Verdict, and MCP Resource URIs (`run://{user_id}/{run_id}/{filename}`).

---

## 1. Prerequisites

System binaries (Ubuntu/Debian):
- **CalculiX** (`ccx` 2.17+)
- **Gmsh** (`gmsh` 4.8+ and `python3-gmsh`)
- **OpenGL runtime** (`libgl1`, `libglu1-mesa` for OpenCASCADE)

Python environment:
- Python 3.10+ virtual environment (`.venv`) with `build123d` and `mcp` installed:
  ```bash
  pip install -r requirements.txt
  ```

Verify dependencies and baseline tests:
```bash
.venv/bin/python -m unittest discover tests -v
```

---

## 2. Start the Hosted MCP Server

By default, the server listens on `0.0.0.0:8327` at `/mcp`:

```bash
.venv/bin/python -m src.server
```

Optional environment variables:
- `MCP_HOST` — bind host (default: `0.0.0.0`)
- `MCP_PORT` — bind port (default: `8327`)
- `MCP_AUTH_TOKEN` — if set, requires `Authorization: Bearer <token>` on all HTTP requests
- `CCX_TIMEOUT_SEC` — `ccx` subprocess timeout in seconds (default: `120`)

---

## 3. Run the Reference MCP Client

In a second terminal (while `src.server` is running):

```bash
.venv/bin/python scripts/mcp_client.py
```

Or point it at a remote host / authenticated server:

```bash
MCP_URL="http://your-host:8327/mcp" MCP_AUTH_TOKEN="your-token" .venv/bin/python scripts/mcp_client.py
```

The client connects over Streamable HTTP, lists the exposed tools, runs `generate_cad_model` (verifying the inline PNG preview), and runs `run_static_fea` to print the structural verdict.

---

## 4. Connect an AI Agent

Configure your MCP-compatible AI client (Claude Desktop, Cursor, Antigravity, etc.) to connect to the Streamable HTTP endpoint:

```json
{
  "mcpServers": {
    "materials-mcp": {
      "url": "http://127.0.0.1:8327/mcp"
    }
  }
}
```

If `MCP_AUTH_TOKEN` is enabled on the server, include `"headers": { "Authorization": "Bearer <token>" }`.

---

## 5. Run Storage & Artifacts

Every run is stored in an isolated **Run Package** under:

```
artifacts/users/{user_id}/runs/run_YYYYMMDD_HHMMSS_ffffff/
├── model.py          # Standalone build123d script
├── geometry.step     # Exported STEP CAD model
├── preview.png       # Headless offscreen preview
├── metadata.json     # Dimensions, volume, Semantic Faces
├── mesh.msh          # Gmsh 3D tetrahedral mesh
├── simulation.inp    # CalculiX input deck
└── simulation.dat    # CalculiX solver output
```

---

## License

Licensed under **GNU Affero General Public License v3.0 (AGPL-3.0)**. See [LICENSE](LICENSE).
