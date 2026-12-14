# 13: Orphan Run Directory Cleanup on `generate_complex_cad_model` Failure

**What to build:** Ensure `generate_text_to_cad_model` (and `generate_complex_cad_model`) tracks whether it created a new `run_dir` in `artifacts/` and automatically removes that directory if `model.py` fails (syntax error, non-zero exit code, timeout), produces a missing or empty `geometry.step`, or fails offscreen `preview.png` rendering—so failed CAD calls never leak orphan `YYYYMMDD_NNN_<object_slug>` directories.

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

## Git Worktree & PR Workflow
- [ ] Create an isolated git worktree and branch before editing:
  `git worktree add ../wt-13-orphan-cleanup -b feat/intent-003-13-orphan-cleanup`
- [ ] Implement and verify all changes inside the worktree using `.venv311`.
- [ ] Push the branch and open a PR targeting `main` (or the active integration branch) with test results attached; remove the worktree after merge.

## Acceptance & Testing Criteria
- [ ] **Syntax Error Cleanup**: Calling `generate_complex_cad_model` (via `mcp.call_tool`) with a syntactically invalid `cad_script` returns a structured CAD error and leaves zero new directories in `artifacts/`.
- [ ] **Non-Zero Exit Cleanup**: Calling `generate_complex_cad_model` with a script that raises a runtime exception / exits non-zero returns a structured CAD error and leaves zero new directories in `artifacts/`.
- [ ] **Missing / Empty STEP Cleanup**: Calling `generate_complex_cad_model` with a script that exits 0 without exporting `geometry.step` (or writes an empty file) returns a structured error and cleans up the created `run_dir`.
- [ ] **Preview Failure Cleanup**: Simulating a preview rendering failure during `generate_text_to_cad_model` cleans up the newly created `run_dir` before raising.
- [ ] **Positive Persistence & Suite Pass**: A valid `generate_complex_cad_model` call still persists its complete Run Package (`model.py`, `geometry.step`, `metadata.json`, `preview.png`), and the full `.venv311` test suite passes with clean `artifacts/` teardown.
