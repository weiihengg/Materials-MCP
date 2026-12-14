# 04: Offscreen FEA Result Image & Inline `ImageContent` Hand-off

**What to build:** Render a headless offscreen FEA result visualization image after CalculiX completes and return it inline from `run_static_fea` via MCP `ImageContent` alongside the numerical Verdict and `report.pdf` reference so the client always receives the visual solver result.

**Blocked by:** 03 (Server-Side Constraint Gate)

**Status:** ready-for-agent

- [ ] Headless offscreen renderer (using `matplotlib` Agg, zero X11 dependencies) produces an FEA result summary image inside the Run Package.
- [ ] `run_static_fea` returns the FEA result image inline via MCP `ImageContent` together with `TextContent` containing peak Von Mises stress, peak displacement, Safety Factor, Verdict, and `report.pdf` path/resource.
- [ ] Unit/integration test asserts `run_static_fea` output contains valid `ImageContent` (non-empty PNG) and `TextContent` Verdict.
