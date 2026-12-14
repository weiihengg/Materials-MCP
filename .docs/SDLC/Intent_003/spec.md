# Spec: Intent 003 — Multi-Body Joining, Conformal Meshing, Multi-Material FEA & MCP Server Reliability

## Problem Statement

1. **Silent False "PASS" on Disconnected Multi-Body Assemblies**: When an assembly with multiple unfused solids (such as a 4-legged table with 4 legs and a tabletop) is passed through Stage 2 FEA, the mesher meshes each solid independently without shared interface nodes or bonded contacts. CalculiX solves the disconnected parts with astronomical rigid-body flyaway displacement (over 14 billion mm) and near-zero strain, and the post-processor evaluates only `safety_factor >= required_safety_factor`—returning a false `"PASS"` verdict.
2. **No Multi-Material or Per-Body Boundary/Load Targeting**: Client agents cannot assign distinct materials to different bodies in an assembly, nor can they target specific body faces (e.g., fixing the bottom of individual table legs while loading the tabletop). Only 6 global bounding-box faces and a single global material are supported.
3. **MCP Schema-to-Validator Mismatches**:
   - The `generate_cad_model` MCP tool exposes an untyped `parameters` object with no inner `properties`, and drops flat `length_mm`, `width_mm`, `height_mm` arguments at the FastMCP/Pydantic boundary, causing strict-schema clients to fail with `MISSING_CONSTRAINTS` and never receive a `run_id`.
   - `run_static_fea` rejects a plain string `boundary_faces` (e.g., `"FACE_MIN_X"`) at the Pydantic validation layer, and exposes untyped `object` schemas for `material`, `boundary_faces`, and `load` without inner `properties`.
   - None of the 3 MCP tools declare top-level `required` fields in their exposed `input_schema`.
4. **Orphan Run Directory Leaks & `NaN` Mesh Size Gap**:
   - When `generate_complex_cad_model` receives a failing `cad_script` (syntax error, non-zero exit, or missing STEP output), it leaves behind an orphan `YYYYMMDD_NNN_<object_slug>` directory in `artifacts/`.
   - Passing `mesh_size_mm=NaN` bypasses the `<= 0` check and fails deep inside Gmsh with `MESH_GENERATION_ERROR` instead of `VALIDATION_ERROR`.

---

## Solution

1. **Conformal & Fused Multi-Body Joining**: Support `joining_mode` (`"conformal"` or `"fuse"`) directly in `generate_complex_cad_model`, keeping the MCP tool surface minimal (retaining the 3 core tools without adding redundant helper tools).
   - In `"conformal"` mode, distinct solids are preserved in `geometry.step` and fragmented in Gmsh (`occ.fragment`) so touching interfaces share conformal mesh nodes while retaining per-body `ELSET` volume groups for multi-material FEA.
   - In `"fuse"` mode, solids are boolean-unioned into a single watertight solid for single-material welded parts.
2. **Per-Body Metadata, Materials, Boundary Faces & Safety Factors**: Emit `bodies` and body-scoped `semantic_faces` (`BODY_1:FACE_MIN_Z`, etc.) in `metadata.json`; allow `run_static_fea` to accept per-body `material` mappings and multi-face/body-scoped `boundary_faces`; write per-body `*ELEMENT` `ELSET`s and `*MATERIAL`/`*SOLID SECTION` cards in CalculiX; and compute per-body Safety Factors.
3. **Rigid-Body Motion Sanity Guard**: Reject solver outputs exhibiting absurd rigid-body displacement (relative to the model's bounding-box scale) with `RIGID_BODY_MOTION` / `SOLVER_DIVERGENCE` instead of returning a silent false `"PASS"`.
4. **MCP Schema-to-Validator Parity & Input Hardening**:
   - Accept both flat (`length_mm`, `width_mm`, `height_mm`) and nested (`parameters`) inputs on `generate_cad_model`, expose typed inner `properties` on nested tool parameters, and accept `boundary_faces` as `str | list[str] | dict` on `run_static_fea`.
   - Clean up newly created run directories if `generate_complex_cad_model` fails during script execution or preview rendering, and validate `mesh_size_mm` with `math.isfinite`.

---

## User Stories

1. As an AI client using strict JSON schema binding, I want `generate_cad_model` to accept both flat (`length_mm`, `width_mm`, `height_mm`) and nested (`parameters`) arguments, so that my tool calls never fail with `MISSING_CONSTRAINTS` due to schema flattening.
2. As an AI client, I want `mcp.list_tools()` to expose accurate `input_schema` definitions with typed inner properties for `parameters`, `constraints`, `material`, `boundary_faces`, and `load`, so that I know the exact field names (`magnitude`, `direction`, `face`, `e_mpa`, `nu`, `yield_mpa`) before calling a tool.
3. As an AI client, I want `run_static_fea` to accept `boundary_faces` as a plain string, a list of strings, or a dictionary, so that standard single-face and multi-face calls are never rejected at the Pydantic validation layer.
4. As an engineer, I want `generate_complex_cad_model` to support `joining_mode="conformal"` and `joining_mode="fuse"` without adding extra MCP tools, so that I can model both multi-material assemblies and single-material welded parts cleanly.
5. As an engineer, I want Stage 1 `metadata.json` and tool responses to list every detected solid in `bodies` (`BODY_1`, `BODY_2`, ...) with its volume and bounding box, so that I can verify multi-body assemblies before meshing.
6. As an engineer, I want `semantic_faces` to include body-scoped face IDs (`BODY_1:FACE_MIN_Z`, `BODY_2:FACE_MAX_Z`, etc.) alongside the 6 global faces, so that I can constrain or load individual bodies in an assembly.
7. As an engineer, I want the mesher to automatically fragment multi-volume STEP geometries in Gmsh (`occ.fragment`) so touching bodies share conformal mesh nodes and transfer loads without rigid-body detachment.
8. As an engineer, I want to assign different materials to different bodies in `run_static_fea` (e.g., `structural_steel` on `BODY_1` and `aluminum_6061_t6` on `BODY_2`), so that mixed-material assemblies are simulated accurately.
9. As an engineer, I want the CalculiX deck builder to emit per-body `ELSET`s and `*SOLID SECTION` / `*MATERIAL` blocks when multiple materials are provided, while keeping single-material decks unchanged.
10. As an engineer, I want the result parser to report peak Von Mises stress and Safety Factor per body and use the minimum Safety Factor across all bodies for the overall `PASS`/`FAIL` verdict.
11. As a structural engineer, I want the solver post-processor to detect rigid-body flyaway / disconnected components (excessive displacement relative to model size) and fail with `RIGID_BODY_MOTION` / `SOLVER_DIVERGENCE`, so that I never receive a false `"PASS"` on an under-constrained assembly.
12. As a system operator, I want `generate_complex_cad_model` to clean up its newly created run directory if `model.py` fails or produces no STEP file, so that failed runs never leak orphan artifacts.
13. As a system operator, I want `mesh_size_mm=NaN` or `Inf` to be rejected immediately with `VALIDATION_ERROR`, so that invalid numeric inputs never spawn a failing Gmsh subprocess.
14. As a maintainer, I want an automated multi-persona MCP QA test suite (covering a 4-legged table and a 2-body multi-material assembly) verifying `list_tools()`, `call_tool()`, and HTTP `/mcp` end-to-end with clean `artifacts/` teardown.

---

## Implementation Decisions

- **Minimal MCP Tool Surface**: Retain the 3 existing MCP tools (`generate_cad_model`, `generate_complex_cad_model`, `run_static_fea`) and 1 resource template (`run://{user_id}/{run_id}/{filename}`). Do not add separate `list_materials`, `inspect_run_bodies`, or `join_cad_bodies` tools.
- **Schema-to-Validator Parity**:
  - In the server tool layer, `generate_cad_model` accepts optional flat `length_mm`, `width_mm`, `height_mm` parameters in addition to `parameters`, merging flat values into the parameter dictionary before validation.
  - Typed Pydantic input models (or explicit typed schemas) are used for nested structures (`load`, `material`, `constraints`, `parameters`) so `mcp.list_tools()` publishes inner `properties`.
  - `boundary_faces` on `run_static_fea` accepts `str | list[str] | dict`.
  - `mesh_size_mm` validation uses `math.isfinite(mesh_size_mm) and mesh_size_mm > 0`.
- **Orphan Run Cleanup**: The `text-to-cad` runner tracks whether it created `run_dir` and removes it on any execution, STEP-validation, or preview failure.
- **Per-Body Metadata & Scoped Faces**: STEP geometry inspection enumerates all solids as `BODY_1`..`BODY_N`, records `bodies` and `joining_mode` in `metadata.json`, and appends `BODY_<i>:FACE_*` entries to `semantic_faces` alongside the 6 global faces.
- **Conformal Meshing Seam**: When a STEP model contains multiple 3D volumes in `"conformal"` mode, the mesher invokes `gmsh.model.occ.fragment` prior to 3D tetrahedral meshing, maps each 3D element to its body ID (`elements_by_body`), and filters `BODY_<i>:FACE_*` node sets to nodes belonging to `BODY_<i>`'s elements. Both `fixed_face` and `load_face` accept `str | list[str]`.
- **Multi-Material Deck & Per-Body Verdict**: The deck builder emits per-body `ELSET`s and `*MATERIAL` / `*SOLID SECTION` blocks when `materials_by_body` is supplied (and an `Eall` union set). The `.dat` parser evaluates per-body peak Von Mises stress and Safety Factor using each body's `yield_mpa`.
- **Rigid-Body Displacement Guard**: The `.dat` parser (or FEA stage) checks `max_displacement_mm` against the model's bounding-box diagonal (e.g., rejecting displacements exceeding `10x` the bounding-box diagonal or `1e5 mm` as `RIGID_BODY_MOTION` / `SOLVER_DIVERGENCE`).

---

## Testing Decisions

- **Highest-Seam External Behavior Testing**: Test primarily at the MCP server boundary (`mcp.list_tools()`, `mcp.call_tool()`, and Streamable HTTP `/mcp`) and the Run Package seam (`geometry.step` + `metadata.json` → Gmsh → CalculiX → Verdict + `ImageContent`), rather than mocking internal helpers.
- **Multi-Persona QA Coverage**:
  - *Strict Schema Client*: Verifies `input_schema` parity, flat vs. nested `generate_cad_model` calls, and string/list/dict `boundary_faces` calls over MCP.
  - *Multi-Body Structural Engineer*: Verifies a 5-body **4-legged table** (4 legs + tabletop) with multi-leg supports and tabletop load, a **2-body multi-material assembly** (steel base + aluminum post) with per-body Safety Factors, and negative verification that disconnected floating bodies trigger `RIGID_BODY_MOTION` / `SOLVER_DIVERGENCE` instead of `"PASS"`.
  - *Hostile / Edge-Case Client*: Verifies zero unhandled exceptions, `VALIDATION_ERROR` on `NaN` `mesh_size_mm`, and zero orphan `artifacts/` directories on failing `cad_script` runs.
- **Prior Art**: Follows the existing test patterns in `tests/test_mcp_server.py`, `tests/test_complex_cad_tool.py`, and `tests/test_aluminum_chair_fea_dual_load.py`, executed in `.venv311`.

---

## Out of Scope

- Non-conformal CalculiX `*TIE` / `*CONTACT PAIR` surface-to-surface contact for bodies with intentional physical gaps.
- Adding new discovery/helper MCP tools (`list_materials`, `inspect_run_bodies`, `join_cad_bodies`).
- Fatigue analysis (`run_fatigue_fea`) or interactive 3D CAD editing UIs.

---

## Further Notes

- All verification and CI checks must run in Python 3.11+ (`.venv311` locally, Python `3.11` in GitHub Actions) to match `earthtojake/text-to-cad` and `build123d` requirements.
