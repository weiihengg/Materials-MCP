# 12: MCP Schema-to-Validator Parity & `NaN` Mesh Size Guard

**What to build:** Align the exposed MCP JSON `input_schema` with internal validators across all 3 core MCP tools (`generate_cad_model`, `generate_complex_cad_model`, `run_static_fea`) so strict-schema clients never fail at the Pydantic/MCP boundary. Specifically:
- `generate_cad_model` accepts **both** flat (`length_mm`, `width_mm`, `height_mm`) and nested (`parameters`) inputs, merging flat values before validation.
- Nested tool parameters (`parameters`, `constraints`, `material`, `boundary_faces`, `load`) expose typed inner `properties` (e.g., `magnitude`, `direction`, `face`, `e_mpa`, `nu`, `yield_mpa`) and top-level `required` fields in `mcp.list_tools()`.
- `run_static_fea` accepts `boundary_faces` as `str | list[str] | dict` and `load` as a single load object or a list of load objects.
- `mesh_size_mm` is validated with `math.isfinite(mesh_size_mm) and mesh_size_mm > 0` so `NaN`/`Inf` returns `VALIDATION_ERROR` immediately instead of failing inside Gmsh.

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

## Git Worktree & PR Workflow
- [ ] Create an isolated git worktree and branch before editing:
  `git worktree add ../wt-12-mcp-schema-parity -b feat/intent-003-12-mcp-schema-parity`
- [ ] Implement and verify all changes inside the worktree using `.venv311`.
- [ ] Push the branch and open a PR targeting `main` (or the active integration branch) with test results attached; remove the worktree after merge.

## Acceptance & Testing Criteria
- [ ] **Schema Inspection (`mcp.list_tools()`)**: Automated test verifies all 3 tools declare top-level `required` fields and typed inner `properties` for `parameters`, `constraints`, `material`, `boundary_faces`, and `load` (zero untyped bare `object` schemas).
- [ ] **Flat vs. Nested `generate_cad_model` Round-Trips**: Live `mcp.call_tool("generate_cad_model", ...)` tests succeed for both flat (`length_mm`, `width_mm`, `height_mm`) and nested (`parameters={...}`) payloads without `MISSING_CONSTRAINTS`.
- [ ] **Flexible `boundary_faces` & `load` Binding**: Live `mcp.call_tool("run_static_fea", ...)` tests verify plain string `boundary_faces="FACE_MIN_X"`, list `["FACE_MIN_X"]`, and dict forms are all accepted at the Pydantic boundary, and both single-load and list-of-loads payloads validate cleanly.
- [ ] **Numeric Hardening (`NaN` / `Inf` / `<= 0`)**: Passing `mesh_size_mm=float("nan")`, `float("inf")`, `0`, or `-1.0` returns `VALIDATION_ERROR` without spawning Gmsh.
- [ ] **Regression & Cleanliness**: Full `.venv311` test suite passes (`python -m unittest discover tests -v`) with zero leftover files in `artifacts/`.
