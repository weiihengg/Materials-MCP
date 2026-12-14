# 17: Multi-Persona E2E MCP QA Gate (4-Legged Table, Multi-Material & HTTP `/mcp`)

**What to build:** Add an automated end-to-end MCP server test suite and run the mandatory multi-persona QA gate (Strict Schema Client, Multi-Body Structural Engineer, Hostile / Edge-Case Client) covering `mcp.list_tools()`, `mcp.call_tool()`, and Streamable HTTP `/mcp` round-trips for all Intent 003 capabilities with clean `artifacts/` teardown.

**Blocked by:** 12, 13, 14, 15, 16

**Status:** ready-for-agent

## Git Worktree & PR Workflow
- [ ] Create an isolated git worktree and branch after Tickets 12–16 land:
  `git worktree add ../wt-17-intent003-qa-gate -b feat/intent-003-17-intent003-qa-gate`
- [ ] Implement and run the full QA gate inside the worktree using `.venv311`.
- [ ] Push the branch and open a PR targeting `main` (or the active integration branch) with full QA output attached; remove the worktree after merge.

## Acceptance & Testing Criteria
- [ ] **Strict Schema Client Persona**: Verifies `mcp.list_tools()` inner `properties`/`required` parity, flat & nested `generate_cad_model` calls, and `str`/`list[str]`/`dict` `boundary_faces` calls over MCP and HTTP `/mcp`.
- [ ] **Multi-Body Structural Engineer Persona — 4-Legged Table**: Runs a 5-body **4-legged table** (4 legs + tabletop) through `call_tool("generate_complex_cad_model")` → `call_tool("run_static_fea")` with multi-leg `BODY_<i>:FACE_MIN_Z` supports and tabletop load, verifying conformal mesh load transfer, bounded displacement, valid verdict, and inline `ImageContent`.
- [ ] **Multi-Body Structural Engineer Persona — 2-Body Multi-Material Assembly**: Runs a steel base + aluminum post assembly end-to-end over Stage 1 → Stage 2, verifying per-body Safety Factors and minimum-SF overall verdict.
- [ ] **Hostile / Edge-Case Client Persona**: Verifies `mesh_size_mm=NaN` returns `VALIDATION_ERROR`, failing `cad_script` leaves zero orphan directories in `artifacts/`, and a disconnected floating multi-body assembly triggers `RIGID_BODY_MOTION` / `SOLVER_DIVERGENCE` instead of `"PASS"`.
- [ ] **CI & Cleanliness**: Full `.venv311` test suite (`python -m unittest discover tests -v`) passes completely with zero leftover directories in `artifacts/`.
