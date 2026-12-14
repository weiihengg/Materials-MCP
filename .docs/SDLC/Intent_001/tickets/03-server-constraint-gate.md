# 03: Server-Side Constraint Gate (`generate_cad_model` & `run_static_fea`)

**What to build:** Enforce server-side validation on both `generate_cad_model` and `run_static_fea` so under-constrained requests (missing `object_name`, incomplete Template dimensions, missing material, Semantic Face anchors, or load details) are rejected with structured missing-constraint errors.

**Blocked by:** 01 (Semantic Run Package Naming), 02 (MCP Handshake Grilling Instructions)

**Status:** ready-for-agent

- [ ] `generate_cad_model` requires a non-empty `object_name` and complete Template parameters, passing `object_name` through to Run Package naming.
- [ ] `run_static_fea` requires non-empty `material`, `boundary_faces` (Semantic Faces), and `load` (magnitude, direction, location).
- [ ] Incomplete or vague calls return structured missing-constraint errors without creating orphaned Run Packages or running the solver.
- [ ] Negative unit tests verify every missing-constraint rejection case for both tools.
