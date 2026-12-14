# Intent 003: Multi-Body Joining, Conformal Meshing & Multi-Material FEA

## 1. Objective
Extend **Materials-MCP** to support **true multi-body assemblies** (multiple distinct solids in `geometry.step`) from Stage 1 CAD modelling and joining through Stage 2 Gmsh meshing, CalculiX static FEA, and per-body Safety Factor evaluation—while keeping the MCP tool surface minimal (no redundant tools).

---

## 2. Architecture & Design Decisions

### 2.1 Minimal MCP Tool Surface (Context Window Protection)
- Retain the **3 core MCP tools** in `src/server.py`:
  1. `generate_cad_model` (simple single-part parametric templates)
  2. `generate_complex_cad_model` (complex / multi-body `text-to-cad` assemblies)
  3. `run_static_fea` (Stage 2 Gmsh → CalculiX `ccx` → Safety Factor verdict)
- Avoid adding redundant discovery/helper tools (`list_materials`, `inspect_run_bodies`, `join_cad_bodies`); instead, return `bodies` and body-scoped `semantic_faces` directly from `generate_complex_cad_model` and accept per-body `material` and `boundary_faces` in `run_static_fea`.

### 2.2 Multi-Body Joining Modes
`generate_complex_cad_model` accepts `joining_mode` (`"conformal"` | `"fuse"`, defaulting to `"conformal"`):
1. **`conformal` (Default for Multi-Solid Assemblies)**:
   - Preserves distinct solids in `geometry.step` (`detected_solid_count > 1`).
   - During Stage 2 meshing, Gmsh runs `gmsh.model.occ.fragment` so touching interfaces share conformal mesh nodes while each body retains its own volume / `ELSET` (`ELSET_BODY_1`, `ELSET_BODY_2`, ...), enabling **multi-material FEA** without contact nonlinearity.
2. **`fuse` (Boolean Union / Welded)**:
   - Fuses all solids into a single watertight solid (`detected_solid_count = 1`) in `build123d` for single-material welded assemblies.

*(Non-conformal CalculiX `*TIE` bonded contact for gapped bodies is deferred out of scope for Intent 003.)*

---

## 3. Requirements

### 3.1 Per-Body Metadata, Joining & Orphan Cleanup (`src/cad/text_to_cad.py`)
- Inspect all solids in `geometry.step` (`shape.solids()`) and emit:
  - `bodies`: list of `{body_id, volume_mm3, bounding_box_mm, center_mm}` (`BODY_1`, `BODY_2`, ...).
  - `semantic_faces`: the 6 global bounding-box faces (`FACE_MIN_X`..`FACE_MAX_Z`) **plus** body-scoped faces (`BODY_1:FACE_MIN_Z`, ..., `BODY_N:FACE_MAX_Z`).
  - `joining_mode`: `"conformal"` or `"fuse"`.
- **Orphan Directory Cleanup on Failure**: If `generate_text_to_cad_model` creates a new `run_dir` and `model.py` fails (syntax error, non-zero exit, missing/empty `geometry.step`, or preview failure), remove the created `run_dir` before raising so failed calls never leak orphan directories in `artifacts/`.

### 3.2 Conformal Multi-Body Meshing (`src/meshing/mesher.py`)
- When multiple 3D volumes exist, call `gmsh.model.occ.fragment(volumes, [])` + `gmsh.model.occ.synchronize()` prior to 3D meshing.
- Track element IDs per body (`elements_by_body: dict[str, list[int]]`).
- Support `fixed_face: str | list[str]` and `load_face: str | list[str]`, including body-scoped face IDs (`BODY_X:FACE_*`) filtered to nodes belonging to `BODY_X`'s elements.

### 3.3 Multi-Material CalculiX Deck, Per-Body Verdict & Rigid-Body Guard (`src/deck/builder.py`, `src/results/parser.py`)
- `write_calculix_deck`: When `materials_by_body` is provided, emit per-body `*ELEMENT, ELSET=ELSET_<BODY_ID>`, `*MATERIAL, NAME=MAT_<BODY_ID>`, and `*SOLID SECTION` cards (plus `*ELSET, ELSET=Eall` union).
- `parse_dat_results`:
  - Compute peak Von Mises stress and Safety Factor per body using each body's `yield_mpa`, and set the overall `safety_factor` to the minimum across all bodies.
  - **Rigid-Body Motion / Excessive Displacement Sanity Guard**: Detect disconnected or under-constrained bodies producing absurd rigid-body displacement (e.g., `max_displacement_mm` exceeding model bounding-box diagonal or threshold) and raise `SOLVER_DIVERGENCE` / `RIGID_BODY_MOTION` instead of returning a silent false `"PASS"`.

### 3.4 MCP Server Reliability, Schema Consistency & Updates (`src/server.py`)
- **Schema-to-Validator Parity (`generate_cad_model` & all tools)**:
  - Eliminate any mismatch between the exposed MCP JSON `input_schema` and internal validators.
  - `generate_cad_model` must accept **both** explicit flat parameters (`length_mm`, `width_mm`, `height_mm`) **and** nested `parameters` (`{"length_mm": ..., "width_mm": ..., "height_mm": ...}`) so any MCP client schema binder succeeds without `MISSING_CONSTRAINTS`.
  - Expose typed inner `properties` in `input_schema` for nested objects (`parameters`, `constraints`, `material`, `boundary_faces`, `load`) and accept `boundary_faces` as `str | list[str] | dict` so plain string face IDs (e.g., `"FACE_MIN_X"`) are not rejected at the Pydantic layer.
  - Validate `mesh_size_mm` with `math.isfinite(mesh_size_mm) and mesh_size_mm > 0` so `NaN`/`Inf` returns `VALIDATION_ERROR` cleanly.
- `generate_complex_cad_model`: Accept `joining_mode` (`"conformal"` | `"fuse"`) and include `bodies` in the Stage 1 summary.
- `run_static_fea`:
  - Accept `material` as a single material (`str | dict`) OR a per-body mapping (`{"BODY_1": "structural_steel", "BODY_2": "aluminum_6061_t6"}`).
  - Accept `boundary_faces` as a single face string, a list of faces, or body-scoped faces (e.g., `["BODY_1:FACE_MIN_Z", "BODY_2:FACE_MIN_Z"]` for multi-leg supports).
  - Accept `load` as a single load or a list of loads across multiple faces.
- Update `HANDSHAKE_INSTRUCTIONS` to guide AI clients on `joining_mode`, `BODY_X:FACE_*`, and per-body `material` inputs.

---

## 4. Acceptance Criteria
- [ ] `mcp.list_tools()` and live `call_tool()` round-trips pass schema-to-validator consistency checks for all 3 MCP tools (`generate_cad_model` works with both flat `length_mm`/`width_mm`/`height_mm` and nested `parameters`; `run_static_fea` accepts `boundary_faces` as `str`, `list[str]`, or `dict`; `mesh_size_mm=NaN` returns `VALIDATION_ERROR`).
- [ ] Failed `generate_complex_cad_model` calls (syntax error, non-zero exit, or missing `geometry.step`) leave zero orphan directories in `artifacts/`.
- [ ] `generate_complex_cad_model` supports `joining_mode="conformal"` and `"fuse"` and emits `bodies` + body-scoped `semantic_faces` in `metadata.json`.
- [ ] `mesh_step_file` fragments multi-volume STEP models conformally in Gmsh, tracks `elements_by_body`, and resolves multiple `fixed_face`s and `BODY_X:FACE_*` node sets.
- [ ] `write_calculix_deck` and `parse_dat_results` support multi-material assemblies with per-body `ELSET`s, per-body Safety Factors, and reject rigid-body flyaway (`RIGID_BODY_MOTION` / `SOLVER_DIVERGENCE`) instead of returning a false `"PASS"`.
- [ ] Automated end-to-end MCP server tests + multi-persona QA gate verify:
  - A **4-legged table** (5-body assembly: 4 legs + tabletop) with multi-leg fixed supports and tabletop load through `call_tool("generate_complex_cad_model")` → `call_tool("run_static_fea")`.
  - A **2-body multi-material assembly** (e.g., steel base + aluminum post) through Stage 1 CAD → Gmsh conformal mesh → CalculiX `ccx` solve → per-body Safety Factor verdict with clean `artifacts/` teardown.
