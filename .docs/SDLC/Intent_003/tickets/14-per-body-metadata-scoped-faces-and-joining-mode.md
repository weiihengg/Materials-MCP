# 14: Per-Body Metadata, Scoped Faces & `joining_mode` in `generate_complex_cad_model`

**What to build:** Add `joining_mode` (`"conformal"` | `"fuse"`, defaulting to `"conformal"`) to `generate_complex_cad_model` while keeping the 3-tool MCP surface minimal. Inspect all solids in `geometry.step` (`shape.solids()`) to emit:
- `bodies`: list of `{body_id, volume_mm3, bounding_box_mm, center_mm}` (`BODY_1`, `BODY_2`, ...)
- `joining_mode`: `"conformal"` or `"fuse"`
- `semantic_faces`: the 6 global bounding-box faces (`FACE_MIN_X`..`FACE_MAX_Z`) **plus** body-scoped faces (`BODY_1:FACE_MIN_Z`, ..., `BODY_N:FACE_MAX_Z`)
Include `bodies` in the Stage 1 summary and update `HANDSHAKE_INSTRUCTIONS` to guide AI clients on `joining_mode`, `BODY_X:FACE_*`, and per-body `material` inputs.

**Blocked by:** 13 (Orphan Run Directory Cleanup on `generate_complex_cad_model` Failure)

**Status:** ready-for-agent

## Git Worktree & PR Workflow
- [ ] Create an isolated git worktree and branch after Ticket 13 lands:
  `git worktree add ../wt-14-multibody-metadata -b feat/intent-003-14-multibody-metadata`
- [ ] Implement and verify all changes inside the worktree using `.venv311`.
- [ ] Push the branch and open a PR targeting `main` (or the active integration branch) with test results attached; remove the worktree after merge.

## Acceptance & Testing Criteria
- [ ] **Conformal Multi-Solid Mode**: `mcp.call_tool("generate_complex_cad_model", ...)` on a multi-solid assembly with `joining_mode="conformal"` (and default omitted) preserves `detected_solid_count > 1`, writes `bodies` (`BODY_1`..`BODY_N` with valid volume, bbox, and center) and `BODY_<i>:FACE_*` entries into `metadata.json`, and surfaces `bodies` in the Stage 1 response.
- [ ] **Fused Mode**: The same multi-solid assembly with `joining_mode="fuse"` performs a boolean union in `build123d` and produces `detected_solid_count = 1` with `joining_mode="fuse"` in `metadata.json`.
- [ ] **Scoped Face Completeness**: Every detected `BODY_<i>` has all 6 `BODY_<i>:FACE_MIN_X`..`BODY_<i>:FACE_MAX_Z` entries with non-degenerate centroids/normals alongside the 6 global faces.
- [ ] **Negative Validation & Handshake**: Invalid `joining_mode` values return `VALIDATION_ERROR`, and `HANDSHAKE_INSTRUCTIONS` documents `joining_mode`, `BODY_X:FACE_*`, and per-body `material`.
- [ ] **Regression & Cleanliness**: Full `.venv311` test suite passes with clean `artifacts/` teardown.
