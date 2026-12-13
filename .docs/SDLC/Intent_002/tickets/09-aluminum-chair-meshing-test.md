# 09: Aluminum Chair (> 10 Components) CAD & Gmsh `C3D10` Meshing Test

**What to build:** Dedicated integration test generating a > 10-component Aluminum Chair (legs, seat, backrest, armrests, supports, cross-braces) via the secondary CAD path and proving Gmsh second-order `C3D10` meshing succeeds with valid element quality before solving.

**Blocked by:** 08 (Expose `generate_complex_cad_model` MCP Tool, Routing & Constraint Gate Tests)

**Status:** ready-for-agent

- [ ] Test models a chair with > 10 joined components (4 legs, seat pan, backrest panel, backrest supports, 2 armrests, armrest posts, cross-braces) and explicit dimensions.
- [ ] Gmsh meshes the resulting `geometry.step` into second-order `C3D10` tetrahedral elements without meshing failures or degenerate elements.
- [ ] Semantic Faces for leg bases (anchors), seat surface, and backrest surface are resolved in `metadata.json`.
