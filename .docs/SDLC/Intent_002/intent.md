# Intent 002: Secondary CAD Path via `earthtojake/text-to-cad`

## 1. Objective
Integrate **`earthtojake/text-to-cad`** into **Materials-MCP** as a **secondary CAD modeling path** for complex geometries before passing to the FEA solver, while preserving:
- The `YYYYMMDD_NNN_<object_slug>` run directory convention (`Intent_001`).
- The upfront **Two-Layer Constraint Gate** (`Intent_001`).
- The `geometry.step` + `metadata.json` + `preview.png` verification seam before Stage 2 (`run_static_fea`).

---

## 2. Routing Threshold (Primary vs. Secondary CAD Path)
- **Primary Path (Parametric `build123d` Templates)**:
  - Used for standard single-part or simple parametric geometries (e.g., beams, shafts, plates, brackets) covered by `list_geometry_templates`.
- **Secondary Path (`earthtojake/text-to-cad`)**:
  - Activated when the requested model exceeds the complexity threshold for simple parametric modeling — specifically:
    - **> 10 parts/components** that must be joined or combined together, **or**
    - Heavy/complex multi-joint assemblies or custom geometries not representable by the 4 parametric primitive families.

---

## 3. Requirements & Integration Architecture

### 3.1 Installation & Dependency Management
- **Python Version**: Requires **Python >= 3.11** (matching `earthtojake/text-to-cad` and `build123d >= 0.13.0`). Both the local virtual environment and `.github/workflows/ci.yml` must use Python 3.11+.
- Install and configure `earthtojake/text-to-cad` in the Python 3.11+ virtual environment and declare it in `requirements.txt` (or document its exact install source).
- Ensure completely headless execution (no X11/GUI dependencies).

### 3.2 Exposed MCP Tool & Server Updates (`src/server.py`)
- Expose a dedicated MCP tool in `src/server.py` — e.g. `generate_complex_cad_model` (or `generate_text_to_cad_model`) — for the client agent to invoke `earthtojake/text-to-cad` when the complexity threshold is met (> 10 parts/components or non-template multi-joint geometry).
- Tool inputs must still satisfy the Constraint Gate:
  - `object_name` (required, drives `YYYYMMDD_NNN_<object_slug>` run directory naming)
  - `description` / `prompt` (detailed engineering specification of the assembly/geometry)
  - `constraints` (explicit overall envelope dimensions, component thicknesses/sizes, joint/connection definitions)
  - `part_count` / `complexity_reason` (why the secondary path is selected)
- Update `FastMCP(..., instructions=...)` in `src/server.py` so the client agent is instructed at handshake:
  1. Use `generate_cad_model` (parametric templates) for simple parts.
  2. Use `generate_complex_cad_model` (`text-to-cad`) when > 10 parts/joints or non-template complex assemblies are requested.
  3. Still grill the user for all exact dimensions, material, anchor faces, and loads before calling either CAD tool.

### 3.3 Constraint Gate Compliance
- The **Constraint Gate** (`Intent_001`) applies equally to `text-to-cad` requests.
- Before invoking `text-to-cad`, the client agent must still grill the user to fix:
  - `object_name`
  - Overall envelope dimensions, key component thicknesses/sizes, and joint/assembly layout
  - `material`
  - `boundary_faces` / anchor points
  - `load` (magnitude, direction, location)
- Vague prompts (e.g., *"model a chair"* without dimensions, material, anchors, and loads) remain blocked.

### 3.4 Seam & Audit Invariants
- Every `text-to-cad` run writes into its isolated `artifacts/users/{user_id}/runs/YYYYMMDD_NNN_<object_slug>/` directory:
  - `model.py` (or reproducible generation script/prompt log)
  - `geometry.step` (exported STEP solid/assembly for Gmsh)
  - `metadata.json` (dimensions, semantic faces, part count, CAD backend = `text-to-cad`)
  - `preview.png` (offscreen isometric verification screenshot)
- Stage 2 (`run_static_fea`) consumes `geometry.step` and `metadata.json` identically regardless of whether the primary or secondary CAD path produced them.

---

## 4. End-to-End Benchmark Test Case: Aluminum Chair (> 10 Components)
To validate the secondary `text-to-cad` workflow from CAD generation through meshing and FEA solving, `Intent_002` includes a mandatory benchmark test run on a **multi-component chair**:
- **Object**: Standard chair with **> 10 joined/combined components** (e.g., 4 legs, seat pan, backrest panel, backrest supports, 2 armrests, armrest posts, and cross-braces/stretchers).
- **Material**: **Aluminum** (e.g., standard engineering aluminum / 6061-T6).
- **Boundary Conditions (Anchors)**: Bottom faces of the chair legs fixed.
- **Dual Applied Loads** (simulating a human sitting and leaning back):
  1. **Seat Load**: Downward vertical force applied on the **seat** surface.
  2. **Backrest Load**: Backward force applied on the **backrest** surface.
- **Expected Pipeline Pass**:
  - `generate_complex_cad_model` (`text-to-cad`) → `YYYYMMDD_NNN_chair/` with `geometry.step`, `metadata.json`, and `preview.png`.
  - `run_static_fea` → Gmsh `C3D10` mesh → CalculiX `ccx` solve → valid Von Mises stress, displacement, Safety Factor, and `report.pdf` with zero meshing/solver failures.

---

## 5. Testing Workflow & CI/CD (`.github/workflows/ci.yml`)
- **Automated Tests (`tests/`)**:
  - Unit tests verifying `generate_complex_cad_model` is exposed on the MCP server, enforces the Constraint Gate, and routes > 10-part / multi-joint requests to `text-to-cad`.
  - Integration test running the **Aluminum Chair (> 10 components, dual seat + backrest loads)** through modeling, Gmsh meshing, and CalculiX FEA solving (or mocked/deterministic `text-to-cad` fixture in offline CI if external LLM/API keys are unavailable, plus live integration verification).
  - Clean up test `artifacts/` after runs.
- **CI/CD (`.github/workflows/ci.yml`)**:
  - Update `.github/workflows/ci.yml` as needed to install `earthtojake/text-to-cad` dependencies, verify imports alongside `gmsh`, `build123d`, `matplotlib`, `mcp`, and `httpx`, and gate all pushes/PRs to `main` on passing modeling, meshing, and FEA tests + `artifacts/` cleanliness.

---

## 6. Acceptance Criteria
- [ ] `earthtojake/text-to-cad` is installed in `.venv` and recorded in `requirements.txt`.
- [ ] `src/server.py` exposes the `text-to-cad` MCP tool (e.g., `generate_complex_cad_model`) and updates `FastMCP(..., instructions=...)` with complexity routing (> 10 parts/joints or non-template geometry).
- [ ] `text-to-cad` runs obey the Constraint Gate and output `geometry.step`, `metadata.json`, and `preview.png` into `YYYYMMDD_NNN_<object_slug>`.
- [ ] Stage 2 (`run_static_fea`) successfully meshes and solves a `text-to-cad`-generated `geometry.step` without changes to the FEA solver interface.
- [ ] Automated tests verify tool exposure, routing, constraint validation, and seam output.
