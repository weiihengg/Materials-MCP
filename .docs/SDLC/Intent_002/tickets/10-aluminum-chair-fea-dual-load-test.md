# 10: Aluminum Chair Dual-Load (Seat + Backrest) CalculiX FEA & Deliverable Test

**What to build:** End-to-end solver integration test applying Aluminum material properties, fixed leg anchors, and dual loads (downward seat force + backward backrest force simulating a human sitting and leaning back) through CalculiX `ccx`, verifying Verdict, `report.pdf`, and inline `ImageContent`.

**Blocked by:** 04 (Offscreen FEA Result Image & Inline `ImageContent` Hand-off), 09 (Aluminum Chair CAD & Gmsh `C3D10` Meshing Test)

**Status:** ready-for-agent

- [ ] `run_static_fea` applies Aluminum material constants, fixed boundary conditions on chair leg bases, and dual loads on the seat and backrest.
- [ ] CalculiX `ccx` completes without solver errors and produces valid Von Mises stress, peak displacement, Safety Factor, and PASS/FAIL Verdict.
- [ ] `report.pdf` is generated and the final FEA result image is returned inline via MCP `ImageContent`.
- [ ] Test cleans up generated Run Packages in `tearDown()` / `finally`.
