"""
Hostable FastMCP Streamable HTTP server for Materials-MCP (prototype).
Exposes the minimal 2-stage CAD -> Visual Verification -> Static FEA workflow:
  - generate_cad_model (returns metadata + inline ImageContent preview)
  - run_static_fea (runs Gmsh -> CalculiX ccx -> .dat parser)
  - run://{user_id}/{run_id}/{filename} MCP Resource
"""

import base64
import json
import os
from pathlib import Path
from typing import Any

import uvicorn
from mcp.server.mcpserver import MCPServer
from mcp.types import ImageContent, TextContent
from starlette.responses import JSONResponse

from src.cad import generate_rectangular_beam
from src.deck import write_calculix_deck
from src.meshing import mesh_step_file
from src.paths import get_run_directory, resolve_run_directory
from src.preview import render_step_preview
from src.results import parse_dat_results
from src.solver import run_ccx

DEFAULT_HOST = os.environ.get("MCP_HOST", "0.0.0.0")
DEFAULT_PORT = int(os.environ.get("MCP_PORT", "8327"))

ALLOWED_RESOURCE_FILES = {
    "geometry.step",
    "simulation.dat",
    "simulation.inp",
    "model.py",
    "metadata.json",
}

mcp = MCPServer("Materials-MCP")


class BearerAuthMiddleware:
    """Optional ASGI Bearer token guard when MCP_AUTH_TOKEN is configured."""

    def __init__(self, app: Any, token: str):
        self.app = app
        self.expected = f"Bearer {token}"

    async def __call__(self, scope, receive, send):
        if scope.get("type") == "http":
            headers = {
                k.decode("latin1").lower(): v.decode("latin1")
                for k, v in scope.get("headers", [])
            }
            if headers.get("authorization") != self.expected:
                resp = JSONResponse({"error": "Unauthorized"}, status_code=401)
                await resp(scope, receive, send)
                return
        await self.app(scope, receive, send)


def _error_json(error_code: str, message: str) -> str:
    return json.dumps({"status": "ERROR", "error_code": error_code, "message": message})


@mcp.tool()
def generate_cad_model(
    length_mm: float = 200.0,
    width_mm: float = 25.0,
    height_mm: float = 15.0,
    user_id: str = "default_user",
) -> list[TextContent | ImageContent]:
    """
    Stage 1: Generate a parametric rectangular beam (model.py + geometry.step + metadata.json)
    and return an inline preview.png image for visual verification before FEA.
    """
    run_dir = get_run_directory(update_latest=False, user_id=user_id)
    run_id = run_dir.name

    metadata = generate_rectangular_beam(
        run_dir=run_dir,
        length_mm=length_mm,
        width_mm=width_mm,
        height_mm=height_mm,
    )

    preview_path = run_dir / "preview.png"
    preview_ok = render_step_preview(
        step_path=run_dir / "geometry.step",
        output_path=preview_path,
        semantic_faces=metadata["semantic_faces"],
        label_faces=True,
        view_mode="single",
        export_individual=False,
    )

    summary = {
        "run_id": run_id,
        "user_id": user_id,
        "status": "SUCCESS",
        "geometry_summary": {
            "bounding_box_mm": metadata["bounding_box_mm"],
            "volume_mm3": metadata["volume_mm3"],
        },
        "semantic_faces": metadata["semantic_faces"],
        "resources": {
            "step": f"run://{user_id}/{run_id}/geometry.step",
            "metadata": f"run://{user_id}/{run_id}/metadata.json",
            "script": f"run://{user_id}/{run_id}/model.py",
        },
        "agent_instructions": (
            "Display the preview image to the user and confirm fixed_face and load_face "
            "using semantic_faces before calling run_static_fea."
        ),
    }

    items: list[TextContent | ImageContent] = [
        TextContent(type="text", text=json.dumps(summary, indent=2))
    ]
    if preview_ok and preview_path.exists():
        b64_png = base64.b64encode(preview_path.read_bytes()).decode("ascii")
        items.append(ImageContent(type="image", data=b64_png, mime_type="image/png"))
    return items


@mcp.tool()
def run_static_fea(
    run_id: str,
    fixed_face: str = "FACE_MIN_X",
    load_face: str = "FACE_MAX_X",
    fx_n: float = 0.0,
    fy_n: float = -500.0,
    fz_n: float = 0.0,
    e_mpa: float = 68900.0,
    nu: float = 0.33,
    yield_mpa: float = 276.0,
    mesh_size_mm: float = 3.0,
    user_id: str = "default_user",
) -> str:
    """
    Stage 2: Mesh a verified CAD Run Package, build simulation.inp, run CalculiX ccx,
    and return peak displacement, Von Mises stress, Safety Factor, and PASS/FAIL Verdict.
    """
    try:
        run_dir = resolve_run_directory(run_id=run_id, user_id=user_id)
    except (FileNotFoundError, ValueError) as exc:
        return _error_json("FILE_NOT_FOUND", str(exc))

    step_path = run_dir / "geometry.step"
    meta_path = run_dir / "metadata.json"
    if not step_path.exists() or not meta_path.exists():
        return _error_json("FILE_NOT_FOUND", f"Incomplete Run Package in {run_id}")

    metadata = json.loads(meta_path.read_text(encoding="utf-8"))

    try:
        mesh_data = mesh_step_file(
            step_path=step_path,
            mesh_path=run_dir / "mesh.msh",
            metadata=metadata,
            fixed_face=fixed_face,
            load_face=load_face,
            mesh_size_mm=mesh_size_mm,
        )
        inp_path = write_calculix_deck(
            inp_path=run_dir / "simulation.inp",
            mesh_data=mesh_data,
            material={"e_mpa": e_mpa, "nu": nu, "yield_mpa": yield_mpa},
            load_vector=(fx_n, fy_n, fz_n),
        )
        dat_path = run_ccx(inp_path=inp_path)
        results = parse_dat_results(dat_path=dat_path, yield_mpa=yield_mpa)
    except ValueError as exc:
        return _error_json("VALIDATION_ERROR", str(exc))
    except RuntimeError as exc:
        msg = str(exc)
        code = "MESH_GENERATION_ERROR" if "MESH_GENERATION_ERROR" in msg else "SOLVER_DIVERGENCE"
        return _error_json(code, msg)

    return json.dumps(
        {
            "run_id": run_id,
            "user_id": user_id,
            "status": "SUCCESS",
            "results": results,
            "mesh_summary": {
                "element_type": mesh_data["element_type"],
                "nodes": len(mesh_data["nodes"]),
                "elements": len(mesh_data["elements"]),
            },
            "resources": {
                "step": f"run://{user_id}/{run_id}/geometry.step",
                "inp": f"run://{user_id}/{run_id}/simulation.inp",
                "dat": f"run://{user_id}/{run_id}/simulation.dat",
            },
        },
        indent=2,
    )


@mcp.resource("run://{user_id}/{run_id}/{filename}")
def read_run_resource(user_id: str, run_id: str, filename: str) -> str:
    """Expose text-based engineering artifacts from a Run Package via MCP Resources."""
    if filename not in ALLOWED_RESOURCE_FILES:
        raise ValueError(f"Unsupported artifact {filename!r}. Allowed: {sorted(ALLOWED_RESOURCE_FILES)}")
    run_dir: Path = resolve_run_directory(run_id=run_id, user_id=user_id)
    target = run_dir / filename
    if not target.exists():
        raise FileNotFoundError(f"Artifact not found: {filename} in {run_id}")
    return target.read_text(encoding="utf-8", errors="replace")


def create_app():
    """Build the Starlette/ASGI Streamable HTTP app with optional Bearer auth."""
    app = mcp.streamable_http_app()
    token = os.environ.get("MCP_AUTH_TOKEN", "").strip()
    if token:
        app = BearerAuthMiddleware(app, token=token)
    return app


def main() -> None:
    uvicorn.run(
        create_app(),
        host=os.environ.get("MCP_HOST", "0.0.0.0"),
        port=int(os.environ.get("MCP_PORT", "8327")),
    )


if __name__ == "__main__":
    main()
