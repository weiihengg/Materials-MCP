# 11: CI/CD `main` Branch Gate (`.github/workflows/ci.yml`)

**What to build:** Update GitHub Actions CI so every push and pull request to `main` installs `text-to-cad` dependencies, verifies all system/Python imports, runs the full modeling, meshing, and FEA test suite (Intents 001 & 002), and fails if `artifacts/` is left non-empty.

**Blocked by:** 05 (Intent 001 End-to-End Pipeline Verification), 10 (Aluminum Chair Dual-Load CalculiX FEA & Deliverable Test)

**Status:** ready-for-agent

- [ ] `.github/workflows/ci.yml` installs `text-to-cad` and verifies imports alongside `gmsh`, `build123d`, `matplotlib`, `mcp`, and `httpx`.
- [ ] CI runs `compileall`, `pip check`, and full `unittest discover tests -v` on pushes and PRs to `main`.
- [ ] Post-test `artifacts/` cleanliness check passes with zero leftover files.
