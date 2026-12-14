# 02: MCP Handshake Grilling Instructions

**What to build:** Configure the MCP server's initialization `instructions` so every connecting client agent is instructed at handshake to grill the user upfront until `object_name`, geometry dimensions, material, Semantic Face anchors, and loads are fully fixed before calling any CAD or FEA tool.

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

- [ ] FastMCP server initialization includes clear `instructions` detailing the upfront grilling protocol for Stage 1 and Stage 2 constraints.
- [ ] Handshake `instructions` preserve the Visual Verification Gate between Stage 1 CAD generation and Stage 2 FEA execution.
- [ ] Automated unit test inspects the server's `instructions` payload and verifies all required constraint categories are covered.
