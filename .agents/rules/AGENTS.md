# Materials-MCP Workspace Rules

These rules apply to all AI agents and subagents operating inside the `Materials-MCP` workspace.

## Core Directives:
1. **Never Write Run Data to `src/`**: All simulation runs, generated scripts (`model.py`), STEP CAD models, meshes, and FEA decks must live exclusively in `artifacts/run_YYYYMMDD_HHMMSS/` resolved by `src.paths.get_run_directory()`.
2. **The JSON-to-Script Invariant**: Always write a standalone, runnable `model.py` into the target run directory and execute it locally using subprocess. Never generate geometry purely in-memory without creating this audit file.
3. **Staged CAD-to-FEA Verification**: Never run FEA simulations directly without the CAD visual verification gate. Stage 1 generates the model and renders `preview.png` with semantic faces. Stage 2 executes the solve after user confirmation.
4. **Context Window Protection**: Never expose 50 flat tool schemas. Use the progressive disclosure catalog (`list_geometry_templates` -> `get_template_schema` -> `generate_cad_model`).
5. **Headless Offscreen Rendering**: All 3D previews must be rendered offscreen using `matplotlib` Agg. Do not introduce X11 or display server dependencies.
6. **Reference Specifications**: Follow [INTENT.md](file:///home/ubuntu/Personal%20Projects/Materials-MCP/INTENT.md) and [MCP_INTENT.md](file:///home/ubuntu/Personal%20Projects/Materials-MCP/MCP_INTENT.md) as the ultimate ground truth.
7. **MCP Schema-to-Validator Parity**: Every parameter required or checked by an internal validator MUST be explicitly declared in the exposed MCP tool signature and `input_schema`. Never assume direct Python unit tests cover MCP wire serialization—always test `mcp.list_tools()` schemas and real `call_tool()` / ASGI HTTP round-trips.
8. **Mandatory Multi-Persona MCP QA Gate & `.agents/qa_logs/` Audit**: Every build must be tested thoroughly in `.venv311` (`/home/ubuntu/Personal Projects/Materials-MCP/.venv311/bin/python -m unittest discover tests -v`) AND verified end-to-end through the live MCP server (`mcp.list_tools()`, `mcp.call_tool()`, and Streamable HTTP `/mcp`) using **independent persona subagents** (e.g., Strict Schema Client, Multi-Body Structural Engineer, Hostile / Edge-Case Client). All QA subagent results, observed metrics, and pass/fail verdicts MUST be logged under `.agents/qa_logs/<build_or_intent>_qa_YYYYMMDD.md` during the build. Any flagged issue must be fixed and re-verified before completion, leaving `artifacts/` clean.

9. **Live Server Parity & Post-Merge Restart**: Never declare work complete while changes remain unmerged in worktrees or while a stale server process is still listening on `MCP_PORT` (`8327`). Always merge PRs into `main`, restart the live server on `8327` using `.venv311/bin/python -m src.server`, and verify `list_tools()` directly against `http://127.0.0.1:8327/mcp`.
