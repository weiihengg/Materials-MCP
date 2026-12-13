# 02: Static FEA Solver Pipeline

**What to build:** Consume `geometry.step` + `metadata.json` from a Run Package, mesh with Gmsh (`C3D10`/`C3D4`), match boundary/load node sets to Semantic Faces, write `simulation.inp`, run `ccx` synchronously with `CCX_TIMEOUT_SEC`, and parse `simulation.dat` into max displacement, max Von Mises stress, Safety Factor, and Verdict.

**Blocked by:** 01: Isolated Run Package & Parametric CAD Stage

**Status:** done

- [x] Cantilever beam (`200x25x15 mm`, Al 6061-T6, `500 N` transverse load) produces engineering-grade stress/displacement and `PASS` verdict.
- [x] Invalid semantic face names or missing `geometry.step` raise clear errors instead of silent bad decks.
