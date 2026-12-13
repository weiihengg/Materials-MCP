"""
Reference Streamable HTTP MCP client for Materials-MCP.
Connects to the hosted /mcp server on port 8327, lists tools,
runs Stage 1 (generate_cad_model), verifies inline ImageContent,
and runs Stage 2 (run_static_fea).
"""

import asyncio
import base64
import json
import os
from typing import Any

import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client


async def run_smoke_workflow(
    url: str | None = None,
    auth_token: str | None = None,
    user_id: str = "default_user",
    mesh_size_mm: float = 5.0,
) -> dict[str, Any]:
    target_url = url or os.environ.get("MCP_URL", "http://127.0.0.1:8327/mcp")
    token = auth_token if auth_token is not None else os.environ.get("MCP_AUTH_TOKEN", "").strip()

    headers = {"Authorization": f"Bearer {token}"} if token else {}
    async with httpx.AsyncClient(headers=headers, timeout=180.0) as http_client:
        async with streamable_http_client(target_url, http_client=http_client) as (
            read_stream,
            write_stream,
        ):
            async with ClientSession(read_stream, write_stream) as session:
                await session.initialize()

                tools_resp = await session.list_tools()
                tool_names = [t.name for t in tools_resp.tools]
                print(f"Connected to {target_url}. Tools: {tool_names}")

                cad_resp = await session.call_tool(
                    "generate_cad_model",
                    arguments={
                        "object_name": "Smoke Test Beam",
                        "template": "beam_rectangular",
                        "parameters": {
                            "length_mm": 200.0,
                            "width_mm": 25.0,
                            "height_mm": 15.0,
                        },
                        "user_id": user_id,
                    },
                )
                cad_summary = json.loads(cad_resp.content[0].text)
                run_id = cad_summary["run_id"]
                has_image = len(cad_resp.content) > 1 and getattr(cad_resp.content[1], "mime_type", None) == "image/png"
                img_bytes = base64.b64decode(cad_resp.content[1].data) if has_image else b""
                print(f"Stage 1 complete: run_id={run_id}, inline_png={len(img_bytes)} bytes")

                fea_resp = await session.call_tool(
                    "run_static_fea",
                    arguments={
                        "run_id": run_id,
                        "material": {"e_mpa": 68900.0, "nu": 0.33, "yield_mpa": 276.0},
                        "boundary_faces": {"fixed_face": "FACE_MIN_X"},
                        "load": {"face": "FACE_MAX_X", "magnitude_n": 500.0, "direction": "-Y"},
                        "mesh_size_mm": mesh_size_mm,
                        "user_id": user_id,
                    },
                )
                fea_summary = json.loads(fea_resp.content[0].text)
                if "results" not in fea_summary:
                    raise RuntimeError(f"run_static_fea failed: {fea_summary}")
                has_fea_image = len(fea_resp.content) > 1 and getattr(fea_resp.content[1], "mime_type", None) == "image/png"
                fea_img_bytes = base64.b64decode(fea_resp.content[1].data) if has_fea_image else b""
                print(
                    f"Stage 2 complete (inline_png={len(fea_img_bytes)} bytes):",
                    json.dumps(fea_summary["results"], indent=2),
                )

                return {
                    "tools": tool_names,
                    "cad": cad_summary,
                    "inline_png_bytes": len(img_bytes),
                    "fea_inline_png_bytes": len(fea_img_bytes),
                    "fea": fea_summary,
                }


if __name__ == "__main__":
    asyncio.run(run_smoke_workflow())
