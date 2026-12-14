# 16: Multi-Material CalculiX Deck, Per-Body Verdict & Rigid-Body Motion Guard

**What to build:** Complete Stage 2 multi-material FEA and solver safety hardening across the CalculiX deck builder, `.dat` result parser, and `run_static_fea`:
- `write_calculix_deck`: when `materials_by_body` is provided, emit per-body `*ELEMENT, ELSET=ELSET_<BODY_ID>`, `*MATERIAL, NAME=MAT_<BODY_ID>`, and `*SOLID SECTION` cards (plus `*ELSET, ELSET=Eall` union), keeping single-material decks unchanged.
- `parse_dat_results`: compute peak Von Mises stress and Safety Factor per body using each body's `yield_mpa`, and set the overall `safety_factor` to the minimum across all bodies.
- **Rigid-Body Motion Sanity Guard**: Detect disconnected or under-constrained bodies producing absurd rigid-body flyaway displacement (e.g., `max_displacement_mm` exceeding `10x` the model bounding-box diagonal or `1e5 mm`) and raise `RIGID_BODY_MOTION` / `SOLVER_DIVERGENCE` instead of returning a silent false `"PASS"`.
- Wire per-body `material` (`str | dict`), multi-face/body-scoped `boundary_faces`, and multi-load `load` in `run_static_fea`.

**Blocked by:** 12 (MCP Schema-to-Validator Parity & `NaN` Mesh Size Guard), 15 (Conformal Multi-Body Gmsh Meshing & Body-Scoped Node Sets)

**Status:** ready-for-agent

## Git Worktree & PR Workflow
- [ ] Create an isolated git worktree and branch after Tickets 12 and 15 land:
  `git worktree add ../wt-16-multimaterial-fea-guard -b feat/intent-003-16-multimaterial-fea-guard`
- [ ] Implement and verify all changes inside the worktree using `.venv311`.
- [ ] Push the branch and open a PR targeting `main` (or the active integration branch) with test results attached; remove the worktree after merge.

## Acceptance & Testing Criteria
- [ ] **2-Body Multi-Material Solve**: Running a touching 2-body assembly (e.g., `BODY_1` = `structural_steel`, `BODY_2` = `aluminum_6061_t6`) through `write_calculix_deck` → `ccx` → `parse_dat_results` emits distinct `ELSET_BODY_1` / `ELSET_BODY_2` and `MAT_BODY_1` / `MAT_BODY_2` cards, reports per-body peak Von Mises stress and per-body Safety Factors, and sets overall `safety_factor == min(body_sfs)`.
- [ ] **Single-Material Parity**: Single-material FEA runs produce unchanged `.inp` structure and verdict behavior.
- [ ] **Rigid-Body Flyaway Rejection (Negative Test)**: Simulating an unconstrained or disconnected floating multi-body assembly (producing astronomical rigid-body displacement) fails with `RIGID_BODY_MOTION` / `SOLVER_DIVERGENCE` and never returns `"PASS"`.
- [ ] **Multi-Face & Multi-Load Wiring**: `run_static_fea` accepts per-body `material` dict, list of `BODY_X:FACE_*` `boundary_faces`, and list of `load` definitions end-to-end.
- [ ] **Regression & Cleanliness**: Full `.venv311` test suite passes with clean `artifacts/` teardown.
