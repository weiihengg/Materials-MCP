<div align="center">

# Materials-MCP

**Headless, Self-Hosted CAD-to-FEA Engineering Engine for AI Agents**

[![License: AGPL v3](https://img.shields.io/badge/License-AGPL_v3-blue.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/python-3.11+-blue.svg)](https://www.python.org/downloads/)
[![MCP: Streamable HTTP](https://img.shields.io/badge/MCP-Streamable_HTTP-green.svg)](https://modelcontextprotocol.io/)

*Parametric & multi-body CAD generation via **build123d** · Conformal 3D tetrahedral meshing via **Gmsh** · Static structural solving via **CalculiX (`ccx`)***

</div>

---

## Overview

**Materials-MCP** is an open-source, headless Finite Element Analysis (FEA) engine exposed over the **Model Context Protocol (MCP)** using Streamable HTTP (`0.0.0.0:8327/mcp`). It enables AI agents to go from natural-language structural engineering requirements to verified 3D CAD geometry, finite element meshes, and CalculiX stress/displacement verdicts without any GUI or X11 display server.

Every simulation follows a **2-stage Human-in-the-Loop (HITL) workflow** and enforces a **JSON-to-Script invariant**: all generated models are saved as standalone, auditable Python scripts (`model.py`) inside isolated run packages before meshing and solving.

---

## Key Features

- **2-Stage Visual Verification Gate:** Stage 1 generates CAD geometry and renders an offscreen isometric `preview.png` with labeled semantic faces (`FACE_MIN_X`, `FACE_MAX_X`, etc.) so the user/agent can verify geometry and boundary conditions before Stage 2 runs FEA.
- **Parametric & Complex Multi-Body CAD:** Supports both parametric template generation (`generate_cad_model`) and multi-part/non-template assemblies (`generate_complex_cad_model`) with conformal or multi-body handling.
- **Automated Meshing & Solving:** Generates second-order tetrahedral (`C3D10`) meshes in **Gmsh**, builds **CalculiX** `.inp` decks, executes `ccx`, and computes peak Von Mises stress, peak displacement, Safety Factor, and a `PASS` / `FAIL` verdict.
- **Inline Visual Feedback:** Returns base64-encoded PNGs (`preview.png` and `fea_result.png`) directly in MCP `ImageContent` responses alongside structured JSON summaries.
- **Self-Contained Run Packages:** Every run writes reproducible artifacts (`model.py`, `geometry.step`, `metadata.json`, `mesh.msh`, `simulation.inp`, `simulation.dat`, `preview.png`, `fea_result.png`) under `artifacts/`.
- **Pure Headless Operation:** Uses `matplotlib` (`Agg` backend) for offscreen 3D rendering—ideal for containers, remote servers, and CI.

---

## Architecture & Workflow

```text
User / AI Agent
   │
   ├─► Stage 1: generate_cad_model / generate_complex_cad_model
   │      ├─ Writes standalone model.py into artifacts/users/{user_id}/runs/...
   │      ├─ Executes model.py -> exports geometry.step + metadata.json
   │      ├─ Renders offscreen preview.png (isometric view + semantic faces)
   │      └─ Returns run_id, dimensions, semantic_faces, and inline preview.png
   │
   ▼  [Visual Verification Gate]
   │
   └─► Stage 2: run_static_fea
          ├─ Meshes geometry.step with Gmsh (second-order C3D10 elements)
          ├─ Builds simulation.inp and executes CalculiX ccx
          ├─ Parses simulation.dat -> Von Mises stress, displacement, Safety Factor
          ├─ Renders fea_result.png
          └─ Returns PASS/FAIL verdict, metrics, MCP resource URIs, and fea_result.png
```

---

## Exposed MCP Interface

### Tools

| Tool | Stage | Description | Required Inputs |
| :--- | :--- | :--- | :--- |
| `generate_cad_model` | Stage 1 | Generates a parametric CAD model, `geometry.step`, `metadata.json`, and inline `preview.png`. | `object_name` |
| `generate_complex_cad_model` | Stage 1 | Generates multi-part (> 10 parts) or non-template assemblies via the `text-to-cad` / script backend. | `object_name`, `description`, `constraints` |
| `run_static_fea` | Stage 2 | Meshes the verified CAD run package, solves with `ccx`, and returns structural metrics + `fea_result.png`. | `run_id`, `material`, `boundary_faces`, `load` |

### Resources

- `run://{user_id}/{run_id}/{filename}` — Exposes text-based engineering artifacts from a run package (`geometry.step`, `simulation.dat`, `simulation.inp`, `model.py`, `metadata.json`).

---

## Quickstart

### 1. Prerequisites

Install system binaries (Ubuntu/Debian):
- **CalculiX** (`ccx` 2.17+)
- **Gmsh** (`gmsh` 4.8+ and `python3-gmsh`)
- **OpenGL runtime** (`libgl1`, `libglu1-mesa` for OpenCASCADE)

```bash
sudo apt-get update && sudo apt-get install -y calculix-ccx gmsh python3-gmsh libgl1 libglu1-mesa
```

### 2. Python Environment Setup

Create a Python 3.11+ virtual environment and install dependencies:

```bash
python3.11 -m venv .venv311
.venv311/bin/pip install --upgrade pip
.venv311/bin/pip install -r requirements.txt
```

Verify the installation and run the test suite:

```bash
.venv311/bin/python -m unittest discover tests -v
```

### 3. Launch the MCP Server

Start the Streamable HTTP server (listens on `http://0.0.0.0:8327/mcp` by default):

```bash
.venv311/bin/python -m src.server
```

For local-only binding:

```bash
MCP_HOST=127.0.0.1 .venv311/bin/python -m src.server
```

#### Environment Variables

| Variable | Default | Description |
| :--- | :--- | :--- |
| `MCP_HOST` | `0.0.0.0` | Network interface to bind. |
| `MCP_PORT` | `8327` | Listening port for the HTTP server. |
| `MCP_AUTH_TOKEN` | *(unset)* | When set, enforces `Authorization: Bearer <token>` on all HTTP requests. |
| `CCX_TIMEOUT_SEC` | `120` | Subprocess timeout (in seconds) for CalculiX `ccx`. |

### 4. Run the Reference Client

With the server running, test the end-to-end MCP workflow in another terminal:

```bash
.venv311/bin/python scripts/mcp_client.py
```

Or connect to a remote/authenticated instance:

```bash
MCP_URL="http://your-host:8327/mcp" MCP_AUTH_TOKEN="your-token" .venv311/bin/python scripts/mcp_client.py
```

### 5. Connect an AI Agent / MCP Client

Add the server to your MCP client configuration (Claude Desktop, Cursor, Antigravity, etc.):

```json
{
  "mcpServers": {
    "materials-mcp": {
      "url": "http://127.0.0.1:8327/mcp"
    }
  }
}
```

If `MCP_AUTH_TOKEN` is enabled, include `"headers": { "Authorization": "Bearer <token>" }`.

---

## Project Structure

```text
Materials-MCP/
├── src/                    # Static engine modules
│   ├── server.py           # FastMCP Streamable HTTP server & tool schemas
│   ├── paths.py            # Isolated run directory & path resolution
│   ├── cad/                # build123d script generator & template catalog
│   ├── preview/            # Headless matplotlib Agg 3D & FEA renderers
│   ├── meshing/            # Gmsh meshing orchestration (C3D10)
│   ├── deck/               # CalculiX .inp deck builder
│   ├── solver/             # CalculiX ccx execution manager
│   └── results/            # .dat parser & safety factor evaluator
├── artifacts/              # Isolated, self-contained run packages
│   └── users/{user_id}/runs/{run_id}/
├── scripts/                # Reference MCP client & sample workflows
├── tests/                  # Unit & end-to-end MCP integration tests
├── INTENT.md               # System mission & architectural boundaries
├── MCP_INTENT.md           # Protocol specifications & schemas
└── requirements.txt        # Python dependencies
```

---

## Acknowledgments

**Materials-MCP** builds on the work of several open-source projects and maintainers:

- **[text-to-cad](https://github.com/earthtojake/text-to-cad)** by Jake ([@earthtojake](https://github.com/earthtojake)) — `cad[build123d]` package powering complex and non-template CAD generation.
- **[build123d](https://github.com/gumyr/build123d)** — Python-based parametric B-Rep CAD modeling framework (built on OpenCASCADE / OCP).
- **[Gmsh](https://gmsh.info/)** — 3D finite element mesh generator.
- **[CalculiX (`ccx`)](https://www.calculix.de/)** — Open-source 3D structural finite element solver.
- **[Model Context Protocol (MCP)](https://modelcontextprotocol.io/)** — Open protocol and Python SDK for tool/resource exposure.
- **[Matplotlib](https://matplotlib.org/)** — Headless offscreen rendering (`Agg`) for 3D CAD previews and FEA result plots.

---

## License

Licensed under the **GNU Affero General Public License v3.0 (AGPL-3.0)**. See [LICENSE](LICENSE) for details.
