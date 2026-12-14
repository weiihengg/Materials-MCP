# 05: Intent 001 End-to-End Pipeline Verification

**What to build:** Automated end-to-end integration test proving the complete Intent 001 workflow from Stage 1 CAD generation (`YYYYMMDD_NNN_<object_slug>`) through the Visual Verification Gate to Stage 2 Gmsh `C3D10` meshing, CalculiX `ccx` solve, `report.pdf` generation, and inline `ImageContent` delivery.

**Blocked by:** 04 (Offscreen FEA Result Image & Inline `ImageContent` Hand-off)

**Status:** ready-for-agent

- [ ] Integration test runs Stage 1 (`generate_cad_model`) with a named object and full constraints, verifying `geometry.step`, `metadata.json`, `preview.png`, and `YYYYMMDD_NNN_<object_slug>` folder naming.
- [ ] Integration test runs Stage 2 (`run_static_fea`) on the generated Run Package and verifies Gmsh meshing, CalculiX solve, `report.pdf`, and inline `ImageContent` return.
- [ ] Test cleans up all generated Run Packages in `tearDown()` / `finally`, leaving `artifacts/` clean.
