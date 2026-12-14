# Spec: Intent 002 — Secondary CAD Path via `earthtojake/text-to-cad` & Aluminum Chair Benchmark

## Problem Statement

1. **Complex Multi-Part Geometries Exceed Simple Templates**: The current parametric Template catalog only covers simple single-part shapes. When a user requests a complex multi-component assembly (more than 10 parts/components joined together, such as a chair with legs, seat, backrest, armrests, and braces), simple Templates cannot represent it.
2. **No Exposed MCP Tool for Complex Modeling**: Client agents have no dedicated MCP tool to route complex (> 10 part) requests through `earthtojake/text-to-cad` while preserving the Constraint Gate and `geometry.step` + `metadata.json` seam.
3. **Unverified End-to-End Complex Assembly Pipeline**: There is no automated benchmark verifying that a > 10-component assembly generated via the secondary path meshes cleanly in Gmsh, solves in CalculiX under multi-load conditions, and passes CI on `main`.

---

## Solution

1. **Install & Integrate `earthtojake/text-to-cad`**: Add `earthtojake/text-to-cad` as a headless secondary CAD engine feeding the same Run Package seam (`geometry.step`, `metadata.json`, `preview.png`).
2. **Complexity Routing & Exposed MCP Tool**: Expose a dedicated complex-CAD MCP tool on the server for assemblies exceeding 10 parts/joints or falling outside standard Templates, and update handshake `instructions` so client agents route accordingly while still enforcing the upfront Constraint Gate.
3. **Aluminum Chair Benchmark (> 10 Components, Dual Loads)**: Validate the entire modeling → meshing → FEA pipeline on an Aluminum chair with > 10 joined components, fixed leg anchors, and dual loads (downward seat force + backward backrest force).
4. **CI/CD Integration**: Update GitHub Actions on `main` to install/verify `text-to-cad` dependencies and run the complex-assembly modeling, meshing, and FEA tests.

---

## User Stories

1. As an engineer, I want `earthtojake/text-to-cad` available as a secondary CAD engine, so that I can model complex assemblies with more than 10 joined components.
2. As a client agent, I want a dedicated MCP tool for complex CAD generation, so that I can route > 10-part or non-Template requests without forcing them into simple Templates.
3. As a system operator, I want the MCP handshake `instructions` to explain when to use the primary Template tool vs. the secondary `text-to-cad` tool, so that client agents choose the right path.
4. As a system operator, I want the Constraint Gate to still block `text-to-cad` calls if `object_name`, dimensions, material, Semantic Face anchors, or loads are missing, so that complex models are never generated from vague prompts.
5. As an engineer, I want `text-to-cad` outputs to land in `YYYYMMDD_NNN_<object_slug>` with `geometry.step`, `metadata.json`, and `preview.png`, so that the Visual Verification Gate and Stage 2 FEA work identically to Template runs.
6. As an engineer, I want to benchmark the pipeline on an Aluminum chair (> 10 components: legs, seat, backrest, armrests, supports, braces) with dual loads on the seat and backrest, so that I have proof the secondary path meshes and solves reliably.
7. As a maintainer, I want GitHub Actions CI on `main` to verify `text-to-cad` dependencies and run modeling, meshing, and FEA tests without leaving dirty `artifacts/`, so that every merge to `main` is verified.

---

## Implementation Decisions

- **Dependency & Headless Integration**: Declare `earthtojake/text-to-cad` in project dependencies and configure it for headless execution with no X11/display requirements.
- **Complexity Routing Rule**: Standard parts use the primary Template tool (`generate_cad_model`); assemblies with **> 10 parts/components** to join or complex multi-joint geometries outside the 4 primitive families route to the secondary `text-to-cad` tool (`generate_complex_cad_model`).
- **Exposed Complex CAD Tool Interface**: Require `object_name`, detailed engineering `description`, explicit `constraints` (overall dimensions, component sizes/thicknesses, joint layout), and `part_count` / `complexity_reason`, validating all of them at the tool boundary.
- **Unified Seam**: Both CAD paths write a reproducible script/log, `geometry.step`, `metadata.json`, and `preview.png` into the `YYYYMMDD_NNN_<object_slug>` Run Package so `run_static_fea` requires no solver-interface changes.
- **Benchmark & CI Gating**: Include an end-to-end Aluminum Chair (> 10 components, Aluminum material, fixed leg bases, dual seat + backrest loads) test in the suite, with deterministic offline fixture support in CI if external API credentials are absent, and update CI to verify `text-to-cad` imports and run all modeling, meshing, and FEA checks on `main`.

---

## Testing Decisions

- **External Behavior Focus**: Test at the MCP tool boundary (`generate_complex_cad_model` validation & routing) and at the full Run Package seam (`geometry.step` → Gmsh `C3D10` → CalculiX `ccx` → Verdict + `ImageContent`).
- **Benchmark Coverage**: Verify the Aluminum Chair (> 10 components, dual seat + backrest loads) completes meshing and CalculiX solving cleanly without non-positive Jacobian or solver failures.
- **CI Reliability**: Ensure tests clean up generated Run Packages so the CI `artifacts/` cleanliness check passes.

---

## Out of Scope

- Replacing the primary parametric Template engine for simple parts.
- Fatigue analysis (`run_fatigue_fea`) or interactive 3D editing UIs.

---

## Further Notes

- The single high-level seam between `text-to-cad` and Stage 2 FEA is the Run Package (`geometry.step` + `metadata.json` + `preview.png`), matching `INTENT.md`.
