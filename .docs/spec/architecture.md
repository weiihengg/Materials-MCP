# Materials-MCP Architecture Specification

## 1. Mission & Phased Scope

- **V0.1.0 Gate**: Small, verifiable end-to-end static FEA gate over MCP.
- **Ultimate Goal**: Enable product designers to rapidly iterate structural concepts (e.g., shelf + truss assemblies from sketches/photos) without leaving their AI chat harness.
- **Static First, Fatigue Later**: V1 implements `run_static_fea` only. `run_fatigue_fea` (alternating/pulsating loads, R-ratio, Basquin S-N) is deferred to V2+.
- **Parametric JSON / Script Input**: The server does not perform image/sketch interpretation; the client multimodal LLM translates user photos or sketches into structured parameters or a `build123d` script.

## 2. Hostable MCP Server & Transport

- **Transport**: Streamable HTTP (`/mcp`), hostable for remote clients.
- **Port**: Default **`8327`**, configurable via `MCP_PORT`.
- **Authentication**: Optional Bearer token (`MCP_AUTH_TOKEN`) for hosted deployments.
- **Media & Artifact Delivery**:
  - `preview.png` is returned **inline** in the tool response via MCP `ImageContent` (base64 PNG) — no separate HTTP file-download server.
  - `report.pdf` and `geometry.step` are exposed via **MCP Resources** (`resources/read`).
- **Multi-User Run Isolation**: Runs are scoped under `artifacts/users/{user_id}/runs/run_YYYYMMDD_HHMMSS/` (defaulting to `default_user` when local/unauthenticated).

## 3. CAD Engine & `text-to-cad` Integration

- **Kernel**: `build123d` (OpenCASCADE), with `earthtojake/text-to-cad` workflows integrated directly on top of the existing architecture.
- **CAD-to-FEA Seam**: Stage 1 (`cad/`) and Stage 2 (`preview/`, `meshing/`, `deck/`, `solver/`, `results/`, `reporting/`) communicate strictly through **`geometry.step` + `metadata.json`** (bounding box, volume, semantic face centroids/normals/areas).
- **Case-by-Case Custom Scripts**: Because user designs are often custom, `generate_cad_model` supports both catalog templates and `custom_script` (`build123d` Python). On hosted deployments, `custom_script` execution must be isolated in a sandboxed subprocess/container boundary.
- **JSON-to-Script Invariant**: Every run writes a standalone `model.py` into its run folder and executes it there (`cwd=run_dir`). `src/` remains strictly static.

## 4. Step-by-Step Synchronous Pipeline

The server executes cleanly separated, sequential stages:
1. **CAD (`src/cad/`)** -> `model.py`, `geometry.step`, `metadata.json`
2. **Preview (`src/preview/`)** -> `preview.png` (returned inline for HITL Visual Verification Gate)
3. **Meshing (`src/meshing/`)** -> `mesh.msh` (Gmsh C3D10 second-order tets) + node-set mapping via `metadata.json`
4. **Deck (`src/deck/`)** -> `simulation.inp`
5. **Solver (`src/solver/`)** -> `ccx` CLI -> `simulation.dat`, `simulation.frd`
6. **Results & Reporting (`src/results/`, `src/reporting/`)** -> Von Mises stress, displacement, Safety Factor, Verdict, `report.pdf`

All Stage 2 steps run **synchronously** with a configurable solver timeout (`CCX_TIMEOUT_SEC=120`) and mesh cap. Because each stage is modular with explicit file contracts, the pipeline can transition to step-by-step async execution later if system load requires it.

## 5. Visualization Policy

- **Headless Only**: `matplotlib` with `Agg` backend. Zero X11, OpenGL, or PyVista dependencies.
- **V1**: CAD orthographic `preview.png` + numerical results + `report.pdf`.
- **V1.1**: Offscreen `.frd` stress/displacement contour plots rendered via `matplotlib` Agg.
