# 04: Reference MCP Client, README & Verification

**What to build:** Provide `scripts/mcp_client.py` (Streamable HTTP client connecting to `/mcp`, listing tools, calling `generate_cad_model` and `run_static_fea`) and `README.md` documenting setup, server hosting, AI agent config, client usage, and tests.

**Blocked by:** 03: Hostable Streamable HTTP MCP Server

**Status:** done

- [x] `scripts/mcp_client.py` executes the full CAD -> FEA loop against a live `/mcp` server on port `8327`.
- [x] `README.md` clearly documents prerequisites, server launch, agent config, client smoke test, and `unittest` execution.
- [x] Full test suite passes with zero regressions.
