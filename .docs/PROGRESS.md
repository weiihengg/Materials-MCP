# Project Progress & Inventory

> Living tracker of what is built, tested, and verified in `Materials-MCP` versus what is planned.
> Note: `history.txt ` at the repo root is preserved as an untouched historical log.

## 1. Current Baseline (Verified)

- **Environment & CI**:
  - Local `.venv` (Python 3.10, `build123d` v0.12.0, `gmsh` 4.8.4, `ccx` 2.17).
  - `.github/workflows/ci.yml` configured on `ubuntu-22.04` for pushes/PRs to `main` and `master`.
- **Implemented in `src/`**:
  - `src/paths.py` — isolated `artifacts/run_.../` and per-user `artifacts/users/{user_id}/runs/run_.../` directory management, `resolve_run_directory` path-traversal guard, and `latest` symlink management.
  - `src/cad/generator.py` — parametric rectangular beam `model.py` writer/runner (`build123d`), STEP exporter, and `metadata.json` emitter (6 Semantic Faces).
  - `src/preview/renderer.py` — pure-function headless STEP visualizer (`build123d` tessellation + `matplotlib` Agg) supporting 6-view 2x3 orthographic sheet (`preview.png`), 2x2 quad mode, single isometric mode, standalone view exports, semantic face coloring, and label annotations.
  - `src/meshing/mesher.py` — Gmsh C3D10/C3D4 tetrahedral mesher with `metadata.json` face-to-node-set matching (including worker-thread subprocess isolation for HTTP servers).
  - `src/deck/builder.py` — CalculiX `.inp` deck generator (`*MATERIAL`, `*BOUNDARY`, distributed `*CLOAD`).
  - `src/solver/ccx.py` — synchronous `ccx` CLI runner with `CCX_TIMEOUT_SEC`.
  - `src/results/parser.py` — `.dat` parser for peak displacement, peak Von Mises stress, Safety Factor, and `PASS`/`FAIL` Verdict.
  - `src/server.py` — hostable `MCPServer` Streamable HTTP server on port `8327` (`MCP_PORT`), optional `MCP_AUTH_TOKEN` Bearer auth, `generate_cad_model` (inline `ImageContent`), `run_static_fea`, and `run://{user_id}/{run_id}/{filename}` MCP Resources.
- **Prototype & Client Scripts (`scripts/`)**:
  - `scripts/generate_sample.py` — sample CAD generation script.
  - `scripts/fullWorkflow_sample.py` — end-to-end prototype script (CAD -> preview -> Gmsh -> `.inp` -> `ccx` -> `.dat`).
  - `scripts/mcp_client.py` — reference Streamable HTTP MCP client (`MCP_URL`, `MCP_AUTH_TOKEN`).
- **Automated Tests (`tests/` — 27 tests)**:
  - `tests/test_installation.py` (4 tests): `ccx`, `build123d`, `gmsh`, and STEP-to-mesh integration.
  - `tests/test_storage.py` (3 tests): run directory isolation and `latest` symlink behavior.
  - `tests/test_preview.py` (11 tests): 2x3 composite, 6 individual exports, quad/single modes, metadata overrides, label toggles, error paths, and matplotlib figure-leak checks.
  - `tests/test_fea_pipeline.py` (5 tests): user-scoped Run Package isolation, path-traversal rejection, `model.py`/`geometry.step`/`metadata.json` generation, full static FEA cantilever verification, and invalid face error handling.
  - `tests/test_mcp_server.py` (4 tests): `generate_cad_model` inline `ImageContent`, `run_static_fea`, `run://` MCP Resources, missing `run_id` error, Bearer auth middleware, and live Streamable HTTP client-server smoke test.

## 2. Not Yet Built in `src/`

- `src/cad/` full multi-template catalog (`list_geometry_templates`, `get_template_schema`) & `text-to-cad` / `custom_script` sandboxed runner.
- `src/reporting/` — headless ReportLab `report.pdf` generator.

## 3. Milestone Roadmap

- **V0.1.0 (Gate)**: Hostable static FEA MCP server passing core single-body parametric & custom-script workflows end-to-end.
- **V1.0 / V1.1**: Production static FEA, `report.pdf`, and offscreen `.frd` stress/displacement contour plots (`matplotlib` Agg).
- **Ultimate Goal (Page 1 Vision)**: Product-designer structural iteration workflow (e.g., shelf + truss / multi-member assemblies from sketches/photos).
- **Deferred (V2+)**: `run_fatigue_fea` (Basquin S-N, R-ratio), async job queue (if load requires), Docker packaging.
