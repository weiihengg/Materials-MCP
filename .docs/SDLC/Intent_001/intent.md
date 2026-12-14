# Intent 001: Semantic Run Naming & Upfront Constraint Gate

## 1. Objective
Enhance **Materials-MCP** so that:
1. Every simulation run folder is named deterministically with the date, daily run number, and target object name (`YYYYMMDD_NNN_<object_slug>`), making artifacts immediately identifiable.
2. The MCP server enforces an upfront **Constraint Gate** via both the MCP `initialize` handshake (`instructions`) and server-side tool validation, ensuring the client agent grills the user until all geometry, material, anchor, and load constraints are explicitly fixed before the workflow proceeds.

---

## 2. Requirements & Design

### 2.1 Semantic Run Naming (`YYYYMMDD_NNN_<object_slug>`)
- **Format**: `YYYYMMDD_NNN_<object_slug>` (e.g., `20261213_001_chair`, `20261213_002_oak_door`).
- **Daily Counter (`NNN`)**: Zero-padded 3-digit sequential counter (`001`, `002`, ...) scoped per user's `runs/` directory (or `artifacts/` when `user_id` is omitted) for the current `YYYYMMDD` date.
- **Object Slug (`<object_slug>`)**: Derived from a **required** `object_name` parameter on `generate_cad_model`, sanitized to lowercase alphanumeric characters and underscores.
- **`latest` Symlink**: Continues to point to the most recent run directory.

### 2.2 Two-Layer Constraint Gate
Because MCP `instructions` sent during the `initialize` handshake are advisory to the client LLM, enforcement requires two layers:

1. **Layer 1 — Handshake Instructions (`FastMCP(..., instructions=...)`)**:
   - Instructs the client agent upon connection to **grill the user** before calling any CAD/FEA tool until all constraints are explicitly defined:
     - `object_name` (what is being modeled)
     - Shape / `template` and all exact `parameters` (length, width, height, thickness, hole/fillet dimensions, etc.)
     - `material` properties / selection
     - `boundary_faces` (anchor/fixed support locations)
     - `load` (magnitude, direction, and application location)
   - Retains the Stage 1 → `preview.png` visual verification → Stage 2 workflow.

2. **Layer 2 — Server-Side Validation Gate**:
   - `generate_cad_model` requires `object_name`, `template`, and complete `parameters` (no missing/empty/vague values).
   - `run_static_fea` requires `run_id`, `material`, `boundary_faces`, and `load` (magnitude, direction, location).
   - Incomplete calls are rejected with a structured error listing the exact missing constraints so the client agent must obtain them from the user.

### 2.3 FEA Result Image & Final Deliverable Hand-off to Client
- **Issue Identified**: Currently `generate_cad_model` returns `preview.png` inline via MCP `ImageContent`, whereas `run_static_fea` does not hand back a visual FEA result image (and/or accessible result artifact) to the client side.
- **Requirement**:
  - `run_static_fea` must generate a headless offscreen FEA result visualization image (e.g., `fea_result.png` / stress & displacement summary plot rendered with `matplotlib` Agg) inside the run directory.
  - `run_static_fea` must return the final FEA result image **inline via MCP `ImageContent`** alongside the structured `TextContent` engineering summary (Von Mises stress, displacement, Safety Factor, PASS/FAIL verdict, and `report.pdf` resource/path) so the client can immediately inspect the solver outcome.

---

## 3. Testing Workflow & CI/CD (`.github/workflows/ci.yml`)
- **Automated Tests (`tests/`)**:
  - Unit tests for `src/paths.py`: `YYYYMMDD_NNN_<object_slug>` formatting, per-user daily counter increment (`001`, `002`, ...), slug sanitization, and `latest` symlink updates.
  - Unit/integration tests for the Two-Layer Constraint Gate:
    - Verify `FastMCP(..., instructions=...)` is present and instructs upfront grilling.
    - Verify `generate_cad_model` rejects missing `object_name` or incomplete geometry `parameters`.
    - Verify `run_static_fea` rejects missing `material`, `boundary_faces`, or `load`.
  - End-to-end CAD → Gmsh C3D10 meshing → CalculiX `ccx` FEA solve test to confirm the full pipeline passes, including verifying that `run_static_fea` produces and returns the final FEA result image (`ImageContent`) and `report.pdf` to the client.
  - All tests must clean up generated `artifacts/` directories in `tearDown()` / `finally`.
- **CI/CD (`.github/workflows/ci.yml`)**:
  - Ensure all pushes and PRs to `main` run `compileall`, `pip check`, full `unittest discover tests -v` (covering modeling, meshing, and FEA solve), and the `artifacts/` cleanliness check.

---

## 4. Acceptance Criteria
- [ ] `src/paths.py` generates `YYYYMMDD_NNN_<object_slug>` run directories with a per-user daily counter.
- [ ] `generate_cad_model` requires `object_name` and rejects missing/empty values.
- [ ] `FastMCP` server in `src/server.py` includes `instructions` directing the client agent to grill the user for all Stage 1 and Stage 2 constraints upfront.
- [ ] Server-side validation in `generate_cad_model` and `run_static_fea` blocks execution and returns structured missing-constraint errors when required fields are absent.
- [ ] `run_static_fea` renders an offscreen FEA result image and returns it inline via MCP `ImageContent` (alongside the numerical summary and `report.pdf` path/resource) to the client.
- [ ] Automated unit/integration tests in `tests/` pass using `.venv/bin/python -m unittest discover tests -v`.
