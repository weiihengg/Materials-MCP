# Spec: Intent 001 — Semantic Run Naming, Constraint Gate & FEA Visual Deliverable

## Problem Statement

1. **Unidentifiable Run Packages**: Run Packages are currently named with raw timestamps, making it impossible to tell at a glance what object (e.g., chair, door, bracket) a simulation belongs to.
2. **Under-Constrained Client Requests**: Client agents can invoke CAD or FEA tools with vague or incomplete requirements (missing dimensions, material, Semantic Faces for anchors, or load details), leading to blind guesses or failed simulations.
3. **Missing Solver Visual Deliverable**: While Stage 1 returns a geometry verification image inline to the client, Stage 2 (`run_static_fea`) does not return a final FEA result visualization image inline to the client alongside the Verdict.

---

## Solution

1. **Semantic Run Naming**: Name every Run Package deterministically as `YYYYMMDD_NNN_<object_slug>` using a per-user daily sequential counter and a required `object_name` input.
2. **Two-Layer Constraint Gate**:
   - **Handshake Instructions**: Configure the MCP server's initialization `instructions` so the client agent grills the user upfront until `object_name`, Template/dimensions, material, Semantic Face anchors, and loads are all fixed.
   - **Server-Side Validation**: Enforce required inputs on both CAD generation and static FEA tools, rejecting incomplete calls with structured missing-constraint errors.
3. **Inline FEA Result Image**: Render an offscreen FEA result visualization image after the CalculiX solve and return it inline via MCP `ImageContent` together with the numerical Verdict and PDF report reference.
4. **CI/CD Verification**: Run automated modeling, meshing, and FEA solve tests on every push and pull request to `main`, plus workspace cleanliness checks.

---

## User Stories

1. As an engineer, I want every Run Package folder named `YYYYMMDD_NNN_<object_slug>`, so that I can immediately identify which object each simulation belongs to.
2. As an engineer, I want a daily sequential run counter per user, so that multiple iterations on the same day stay ordered and collision-free.
3. As an engineer, I want the `latest` symlink to continue pointing to my newest Run Package, so that quick inspection workflows keep working.
4. As a system operator, I want the MCP server to instruct client agents during the initialization handshake to grill users for all constraints upfront, so that no simulation starts with guessed parameters.
5. As a system operator, I want the CAD generation tool to require `object_name` and complete Template parameters, so that under-constrained geometry requests are blocked server-side.
6. As a system operator, I want the static FEA tool to require material, Semantic Face anchors, and load magnitude/direction/location, so that under-constrained simulations are blocked with actionable error messages.
7. As an engineer, I want to still inspect the Visual Verification Gate image before Stage 2 runs, so that I confirm geometry and Semantic Faces before solving.
8. As an engineer, I want Stage 2 (`run_static_fea`) to render an offscreen FEA result image and return it inline to my client, so that I can visually inspect stress and displacement results immediately.
9. As a maintainer, I want CI on `main` to run automated modeling, meshing, and FEA solve tests and verify `artifacts/` cleanliness, so that regressions never ship.

---

## Implementation Decisions

- **Run Package Naming Seam**: Extend the path-resolution module to accept an `object_name`, sanitize it to a lowercase alphanumeric/underscore slug, compute the next zero-padded 3-digit daily counter (`NNN`) within the user's runs directory, and create `YYYYMMDD_NNN_<object_slug>`.
- **Handshake Instructions Seam**: Populate the FastMCP server's `instructions` parameter so every connecting client receives the upfront grilling protocol and complexity-routing rules during the MCP `initialize` handshake.
- **Server-Side Constraint Gate**: Validate `object_name` and all required Template parameters at the CAD tool boundary, and validate `material`, `boundary_faces`, and `load` fields at the FEA tool boundary, returning structured missing-constraint errors when anything is absent.
- **FEA Result Image Seam**: Extend the headless offscreen renderer (using `matplotlib` Agg) to produce a post-solve FEA result summary image inside the Run Package, and return it as an inline `ImageContent` item from `run_static_fea` alongside the `TextContent` Verdict and report reference.
- **CI/CD Pipeline**: Keep `main` gated by full bytecode compilation, dependency checks, `unittest` discovery (covering CAD, meshing, FEA solve, and constraint gates), and post-test `artifacts/` cleanliness verification.

---

## Testing Decisions

- **External Behavior Focus**: Test the public path-resolution API, MCP server tool boundaries, and end-to-end CAD → Gmsh → CalculiX pipeline rather than internal helper functions.
- **Test Modules**:
  - Run Package naming tests (format, daily counter increment, slug sanitization, `latest` symlink, cleanup).
  - Constraint Gate tests (missing `object_name`, incomplete Template parameters, missing FEA constraints, handshake `instructions` presence).
  - End-to-end FEA deliverable test (confirming `run_static_fea` produces and returns inline `ImageContent` + Verdict + `report.pdf`).
- **Prior Art**: Follow the existing `unittest` suite pattern in `tests/` with `tearDown()` cleanup of temporary Run Packages.

---

## Out of Scope

- Multi-part `text-to-cad` routing and the Aluminum Chair benchmark (covered in Intent 002).
- Fatigue analysis (`run_fatigue_fea`) and interactive GUI viewers.

---

## Further Notes

- Testing seams are kept at the highest level: path resolution for Run Package naming, MCP tool/server initialization for the Constraint Gate and inline `ImageContent`, and the full CAD-to-FEA pipeline for end-to-end verification.
