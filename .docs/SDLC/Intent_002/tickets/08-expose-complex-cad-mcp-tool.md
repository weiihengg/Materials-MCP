# 08: Expose `generate_complex_cad_model` MCP Tool, Routing & Constraint Gate Tests

**What to build:** Expose `generate_complex_cad_model` on the MCP server for assemblies with > 10 parts/components or non-Template multi-joint geometry, update handshake `instructions` with the complexity routing rule, and prove Constraint Gate enforcement with positive and negative unit tests.

**Blocked by:** 03 (Server-Side Constraint Gate), 07 (`text-to-cad` Run Package Seam)

**Status:** ready-for-agent

- [ ] `generate_complex_cad_model` is exposed on the MCP server and returns `metadata` + inline `ImageContent` (`preview.png`).
- [ ] Handshake `instructions` direct client agents to use `generate_cad_model` for simple parts and `generate_complex_cad_model` when > 10 parts/joints or non-Template geometry is requested.
- [ ] Negative unit tests verify `generate_complex_cad_model` rejects missing `object_name`, vague descriptions, or missing dimensional constraints.
- [ ] Positive unit test verifies valid > 10-part requests route to `text-to-cad` and produce a valid Run Package.
