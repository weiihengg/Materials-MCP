# 01: Isolated Run Package & Parametric CAD Stage

**What to build:** Provision `user_id`-scoped Run Packages (`artifacts/users/{user_id}/runs/run_YYYYMMDD_HHMMSS/`), write a standalone `model.py` (`build123d` rectangular beam), execute it to export `geometry.step`, and emit `metadata.json` with 6 Semantic Faces (`FACE_MIN_X`..`FACE_MAX_Z`).

**Blocked by:** None (can start immediately)

**Status:** done

- [x] `get_run_directory(..., user_id=...)` isolates runs per user while preserving backward-compatible `user_id=None` behavior.
- [x] `resolve_run_directory(run_id, user_id)` locates existing runs and rejects path-traversal attempts.
- [x] `generate_rectangular_beam` writes runnable `model.py`, exports `geometry.step`, and writes `metadata.json` with bounding box, volume, and 6 Semantic Faces.
