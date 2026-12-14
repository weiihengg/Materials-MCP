# 15: Conformal Multi-Body Gmsh Meshing & Body-Scoped Node Sets

**What to build:** Extend the Gmsh mesher (`mesh_step_file`) to support conformal multi-body assemblies and body-scoped boundary/load face targeting:
- When a STEP model contains multiple 3D volumes, invoke `gmsh.model.occ.fragment(volumes, [])` + `gmsh.model.occ.synchronize()` prior to 3D tetrahedral meshing so touching interfaces share conformal mesh nodes.
- Track 3D element IDs per body (`elements_by_body: dict[str, list[int]]`).
- Support `fixed_face: str | list[str]` and `load_face: str | list[str]`, resolving both global faces (`FACE_*`) and body-scoped face IDs (`BODY_X:FACE_*`) filtered strictly to nodes belonging to `BODY_X`'s elements.

**Blocked by:** 14 (Per-Body Metadata, Scoped Faces & `joining_mode` in `generate_complex_cad_model`)

**Status:** ready-for-agent

## Git Worktree & PR Workflow
- [ ] Create an isolated git worktree and branch after Ticket 14 lands:
  `git worktree add ../wt-15-conformal-meshing -b feat/intent-003-15-conformal-meshing`
- [ ] Implement and verify all changes inside the worktree using `.venv311`.
- [ ] Push the branch and open a PR targeting `main` (or the active integration branch) with test results attached; remove the worktree after merge.

## Acceptance & Testing Criteria
- [ ] **Conformal Interface Sharing**: Meshing a touching 2-body STEP assembly (e.g., base + post) produces a valid second-order `C3D10` mesh where `BODY_1` and `BODY_2` share boundary nodes at the touching interface while retaining distinct `elements_by_body["BODY_1"]` and `elements_by_body["BODY_2"]` lists covering all 3D elements.
- [ ] **Multi-Face & Body-Scoped Node Sets**: Passing `fixed_face=["BODY_1:FACE_MIN_Z", "BODY_2:FACE_MIN_Z"]` (and multi-face `load_face`) returns non-empty node sets where every node in `BODY_X:FACE_*` belongs to `elements_by_body["BODY_X"]` and excludes nodes from other bodies' faces at the same global coordinate.
- [ ] **Error Handling**: Referencing an unknown `BODY_X:FACE_*` or empty node set raises a clear meshing/validation error rather than silently writing an empty BC set.
- [ ] **Single-Body Regression**: Existing single-body meshing tests continue to pass without behavior changes, and `.venv311` test suite passes with clean `artifacts/` teardown.
