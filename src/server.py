"""
Hostable FastMCP Streamable HTTP server for Materials-MCP (prototype).
Exposes the minimal 2-stage CAD -> Visual Verification -> Static FEA workflow:
  - generate_cad_model (returns metadata + inline ImageContent preview)
  - run_static_fea (runs Gmsh -> CalculiX ccx -> .dat parser)
  - run://{user_id}/{run_id}/{filename} MCP Resource
"""

import base64
import json
import math
import os
import re
from pathlib import Path
from typing import Any

import uvicorn
from mcp.server.mcpserver import MCPServer
from mcp.server.transport_security import TransportSecuritySettings
from mcp.types import ImageContent, TextContent
from pydantic import BaseModel, ConfigDict
from starlette.responses import JSONResponse

from src.cad import generate_rectangular_beam, generate_text_to_cad_model
from src.deck import write_calculix_deck
from src.meshing import mesh_step_file
from src.paths import _sanitize_object_slug, get_run_directory, resolve_run_directory
from src.preview import render_fea_result_image, render_step_preview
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

HANDSHAKE_INSTRUCTIONS = """\
Materials-MCP is a 2-stage CAD-to-FEA engineering engine. Follow this protocol strictly:

1. Upfront Grilling (Before Calling Any CAD or FEA Tool):
   Never guess or assume missing engineering parameters. Grill the user upfront until ALL of the following constraints are explicitly fixed before calling any CAD or FEA tool:
   - object_name: clear part/component name.
   - geometry & exact dimensions: shape/template and exact numeric dimensions (mm).
   - material: material name or explicit properties (Young's modulus E in MPa, Poisson's ratio nu, yield strength in MPa).
   - boundary_faces: exact anchor/support points mapped to semantic faces (e.g., FACE_MIN_X, FACE_MAX_X).
   - load: exact load magnitude (N), direction/axis, and application location (semantic face).

2. Stage 1 CAD Complexity Routing (Constraint Gate Applies to Both):
   - Use generate_cad_model for simple parametric parts matching a built-in template (<= 10 parts/components).
   - Use generate_complex_cad_model (backed by text-to-cad) when > 10 parts/components or multi-joint / non-Template geometry is requested.
   - Multi-body assemblies support joining_mode="conformal" (default, preserves distinct solids for multi-material FEA) or joining_mode="fuse" (boolean union into 1 welded solid).
   - Both tools enforce the upfront Constraint Gate; never call either until object_name, description/template, and exact numeric dimensions (mm) are confirmed.

3. Visual Verification Gate (Stage 1 -> Stage 2):
   - Stage 1: Call generate_cad_model or generate_complex_cad_model only after all parameters above are confirmed.
   - Present the generated preview.png to the user and obtain explicit visual confirmation of the geometry, detected bodies (BODY_1..BODY_N), and semantic face labels (global FACE_* or body-scoped BODY_X:FACE_*) before calling Stage 2 (run_static_fea).
   - For multi-body assemblies, run_static_fea accepts per-body material mappings (e.g. {"BODY_1": "structural_steel", "BODY_2": "aluminum_6061_t6"}) and body-scoped boundary_faces (e.g. ["BODY_1:FACE_MIN_Z", "BODY_2:FACE_MIN_Z"]).
   - Never run Stage 2 FEA without user confirmation of preview.png.
"""

mcp = MCPServer("Materials-MCP", instructions=HANDSHAKE_INSTRUCTIONS)


class CadParametersInput(BaseModel):
    model_config = ConfigDict(extra="allow")
    length_mm: float | None = None
    width_mm: float | None = None
    height_mm: float | None = None


class ComplexConstraintsInput(BaseModel):
    model_config = ConfigDict(extra="allow")
    length_mm: float | None = None
    width_mm: float | None = None
    height_mm: float | None = None


class MaterialInput(BaseModel):
    model_config = ConfigDict(extra="allow")
    e_mpa: float | None = None
    nu: float | None = None
    yield_mpa: float | None = None


class BoundaryFacesInput(BaseModel):
    model_config = ConfigDict(extra="allow")
    fixed_face: str | list[str] | None = None
    fixed: str | list[str] | None = None


class LoadInput(BaseModel):
    model_config = ConfigDict(extra="allow")
    face: str | None = None
    load_face: str | None = None
    location: str | None = None
    magnitude: float | None = None
    magnitude_n: float | None = None
    direction: str | list[float] | None = None
    fx_n: float | None = None
    fy_n: float | None = None
    fz_n: float | None = None


def _coerce_mapping(val: Any) -> Any:
    if isinstance(val, BaseModel):
        return val.model_dump(exclude_none=True)
    return val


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


def _error_json(error_code: str, message: str, missing: list[str] | None = None) -> str:
    payload: dict[str, Any] = {
        "status": "ERROR",
        "error_code": error_code,
        "message": message,
    }
    if missing:
        payload["missing_constraints"] = missing
    return json.dumps(payload)


def _cad_error(
    error_code: str, message: str, missing: list[str] | None = None
) -> list[TextContent | ImageContent]:
    return [TextContent(type="text", text=_error_json(error_code, message, missing=missing))]


class _ConstraintError(ValueError):
    """Raised when required engineering constraints are missing or incomplete."""

    def __init__(self, message: str, missing: list[str]):
        super().__init__(message)
        self.missing = missing


TEMPLATE_REQUIRED_PARAMS: dict[str, tuple[str, ...]] = {
    "beam_rectangular": ("length_mm", "width_mm", "height_mm"),
}

MATERIAL_PRESETS: dict[str, dict[str, float]] = {
    "aluminum_6061_t6": {"e_mpa": 68900.0, "nu": 0.33, "yield_mpa": 276.0},
    "structural_steel": {"e_mpa": 200000.0, "nu": 0.30, "yield_mpa": 250.0},
}

DIRECTION_VECTORS: dict[str, tuple[float, float, float]] = {
    "+X": (1.0, 0.0, 0.0),
    "X": (1.0, 0.0, 0.0),
    "-X": (-1.0, 0.0, 0.0),
    "+Y": (0.0, 1.0, 0.0),
    "Y": (0.0, 1.0, 0.0),
    "-Y": (0.0, -1.0, 0.0),
    "+Z": (0.0, 0.0, 1.0),
    "Z": (0.0, 0.0, 1.0),
    "-Z": (0.0, 0.0, -1.0),
}


def _is_finite_number(val: Any) -> bool:
    return not isinstance(val, bool) and isinstance(val, (int, float)) and math.isfinite(float(val))


def _validate_cad_constraints(
    object_name: Any,
    template: Any,
    parameters: Any,
) -> tuple[str, str, dict[str, float]]:
    """Validate CAD constraints before creating any Run Package directory."""
    missing: list[str] = []

    if not isinstance(object_name, str) or not object_name.strip():
        missing.append("object_name")
    else:
        try:
            _sanitize_object_slug(object_name)
        except ValueError:
            missing.append("object_name")

    if not isinstance(template, str) or not template.strip():
        missing.append("template")
        raise _ConstraintError(
            "Missing required CAD constraints: " + ", ".join(missing),
            missing=missing,
        )

    clean_template = template.strip()
    if clean_template not in TEMPLATE_REQUIRED_PARAMS:
        raise ValueError(f"Unsupported CAD template {clean_template!r}.")

    required_dims = TEMPLATE_REQUIRED_PARAMS[clean_template]
    if not isinstance(parameters, dict) or not parameters:
        missing.extend(f"parameters.{dim}" for dim in required_dims)
        raise _ConstraintError(
            "Missing required CAD constraints: " + ", ".join(missing),
            missing=missing,
        )

    parsed_params: dict[str, float] = {}
    for dim in required_dims:
        val = parameters.get(dim)
        if not _is_finite_number(val) or float(val) <= 0:
            missing.append(f"parameters.{dim}")
        else:
            parsed_params[dim] = float(val)

    if missing:
        raise _ConstraintError(
            "Missing or invalid CAD constraints: " + ", ".join(missing),
            missing=missing,
        )

    return object_name.strip(), clean_template, parsed_params


def _validate_single_material(material: Any, label: str = "material") -> dict[str, float]:
    """Validate material preset name or explicit {e_mpa, nu, yield_mpa} dict."""
    if material is None:
        raise _ConstraintError(f"Missing required constraint: {label}", [label])

    if isinstance(material, str):
        key = re.sub(r"[^a-z0-9]+", "_", material.strip().lower()).strip("_")
        if not key:
            raise _ConstraintError(f"Missing required constraint: {label}", [label])
        if key not in MATERIAL_PRESETS:
            raise _ConstraintError(
                f"Unknown material preset {material!r}; provide e_mpa, nu, and yield_mpa.",
                [f"{label}.e_mpa", f"{label}.nu", f"{label}.yield_mpa"],
            )
        return dict(MATERIAL_PRESETS[key])

    if not isinstance(material, dict) or not material:
        raise _ConstraintError(f"Missing required constraint: {label}", [label])

    missing: list[str] = []
    e_val = material.get("e_mpa")
    nu_val = material.get("nu")
    yield_val = material.get("yield_mpa")

    if not _is_finite_number(e_val) or float(e_val) <= 0:
        missing.append(f"{label}.e_mpa")
    if not _is_finite_number(nu_val) or not (0.0 < float(nu_val) < 0.5):
        missing.append(f"{label}.nu")
    if not _is_finite_number(yield_val) or float(yield_val) <= 0:
        missing.append(f"{label}.yield_mpa")

    if missing:
        raise _ConstraintError(
            "Missing or invalid material properties: " + ", ".join(missing),
            missing=missing,
        )

    return {
        "e_mpa": float(e_val),
        "nu": float(nu_val),
        "yield_mpa": float(yield_val),
    }


def _validate_material(
    material: Any,
    body_ids: list[str] | None = None,
) -> tuple[dict[str, float], dict[str, dict[str, float]] | None]:
    """Validate single material or per-body material mapping."""
    if isinstance(material, dict) and material:
        is_per_body = any(str(k).startswith("BODY_") for k in material) or (
            body_ids is not None and any(k in body_ids for k in material)
        )
        if is_per_body and not any(k in material for k in ("e_mpa", "nu", "yield_mpa")):
            per_body: dict[str, dict[str, float]] = {}
            for body_key, body_mat in material.items():
                per_body[str(body_key)] = _validate_single_material(
                    body_mat, label=f"material.{body_key}"
                )
            if body_ids:
                missing_bodies = [bid for bid in body_ids if bid not in per_body]
                if missing_bodies:
                    raise _ConstraintError(
                        "Missing material assignments for bodies: " + ", ".join(missing_bodies),
                        missing=[f"material.{bid}" for bid in missing_bodies],
                    )
            first_mat = next(iter(per_body.values()))
            return first_mat, per_body

    single = _validate_single_material(material, label="material")
    return single, None


def _validate_boundary_faces(boundary_faces: Any) -> str | list[str]:
    """Extract and validate one or more non-empty fixed Semantic Faces from boundary_faces."""
    faces: list[str] = []
    if isinstance(boundary_faces, str):
        face = boundary_faces.strip()
        if face:
            faces.append(face)
    elif isinstance(boundary_faces, list):
        faces = [item.strip() for item in boundary_faces if isinstance(item, str) and item.strip()]
    elif isinstance(boundary_faces, dict) and boundary_faces:
        raw = boundary_faces.get("fixed_face") or boundary_faces.get("fixed")
        if isinstance(raw, str) and raw.strip():
            faces.append(raw.strip())
        elif isinstance(raw, list):
            faces = [item.strip() for item in raw if isinstance(item, str) and item.strip()]

    if faces:
        deduped = list(dict.fromkeys(faces))
        return deduped[0] if len(deduped) == 1 else deduped

    raise _ConstraintError(
        "Missing required constraint: boundary_faces (fixed Semantic Face).",
        ["boundary_faces"],
    )


def _validate_single_load(load: Any) -> tuple[str, tuple[float, float, float]]:
    """Validate a single load dict: location (Semantic Face), magnitude (N), and direction."""
    if not isinstance(load, dict) or not load:
        raise _ConstraintError("Missing required constraint: load", ["load"])

    missing: list[str] = []
    raw_face = load.get("face") or load.get("load_face") or load.get("location")
    load_face = raw_face.strip() if isinstance(raw_face, str) else ""
    if not load_face:
        missing.append("load.face")

    has_components = any(k in load for k in ("fx_n", "fy_n", "fz_n"))
    if has_components:
        comp_vals: list[float] = []
        comp_ok = True
        for key in ("fx_n", "fy_n", "fz_n"):
            val = load.get(key, 0.0)
            if not _is_finite_number(val):
                comp_ok = False
                break
            comp_vals.append(float(val))
        if not comp_ok or math.sqrt(sum(v * v for v in comp_vals)) <= 0.0:
            missing.append("load.magnitude")
        if missing:
            raise _ConstraintError(
                "Missing or invalid load constraints: " + ", ".join(missing),
                missing=missing,
            )
        return load_face, (comp_vals[0], comp_vals[1], comp_vals[2])

    mag_raw = load.get("magnitude_n", load.get("magnitude"))
    if not _is_finite_number(mag_raw) or float(mag_raw) <= 0.0:
        missing.append("load.magnitude")

    dir_raw = load.get("direction")
    dir_vec: tuple[float, float, float] | None = None
    if isinstance(dir_raw, str):
        dir_vec = DIRECTION_VECTORS.get(dir_raw.strip().upper())
    elif isinstance(dir_raw, (list, tuple)) and len(dir_raw) == 3 and all(_is_finite_number(v) for v in dir_raw):
        dx, dy, dz = (float(v) for v in dir_raw)
        norm = math.sqrt(dx * dx + dy * dy + dz * dz)
        if norm > 0.0:
            dir_vec = (dx / norm, dy / norm, dz / norm)

    if dir_vec is None:
        missing.append("load.direction")

    if missing:
        raise _ConstraintError(
            "Missing or invalid load constraints: " + ", ".join(missing),
            missing=missing,
        )

    mag = float(mag_raw)
    assert dir_vec is not None
    return load_face, (mag * dir_vec[0], mag * dir_vec[1], mag * dir_vec[2])


def _validate_load(load: Any) -> list[tuple[str, tuple[float, float, float]]]:
    """Validate load as either a single load dict or a non-empty list of load dicts."""
    if isinstance(load, dict):
        return [_validate_single_load(load)]
    if isinstance(load, list):
        if not load:
            raise _ConstraintError("Missing required constraint: load", ["load"])
        return [_validate_single_load(item) for item in load]
    raise _ConstraintError("Missing required constraint: load", ["load"])


_VAGUE_DESCRIPTIONS = {
    "tbd",
    "todo",
    "n/a",
    "na",
    "none",
    "unknown",
    "something",
    "stuff",
    "thing",
    "part",
    "object",
    "model",
}

_NON_TEMPLATE_JUSTIFICATION_KEYWORDS = (
    "non-template",
    "non template",
    "multi-joint",
    "multi joint",
    "joint",
    "assembly",
    "custom",
    "complex",
    "truss",
    "frame",
    "lattice",
    "organic",
    "freeform",
    "curved",
    "compound",
    "loft",
    "sweep",
)


def _validate_complex_cad_constraints(
    object_name: Any,
    description: Any,
    constraints: Any,
    part_count: Any,
    complexity_reason: Any,
) -> tuple[str, str, dict[str, Any], int, str]:
    """Validate complex CAD constraints before creating any Run Package directory."""
    missing: list[str] = []

    if not isinstance(object_name, str) or not object_name.strip():
        missing.append("object_name")
    else:
        try:
            _sanitize_object_slug(object_name)
        except ValueError:
            missing.append("object_name")

    clean_desc = description.strip() if isinstance(description, str) else ""
    if len(clean_desc) < 10 or clean_desc.lower() in _VAGUE_DESCRIPTIONS:
        missing.append("description")

    axis_groups = (
        ("length_mm", ("length_mm", "x_mm", "x")),
        ("width_mm", ("width_mm", "y_mm", "y")),
        ("height_mm", ("height_mm", "z_mm", "z")),
    )
    parsed_constraints: dict[str, Any] = {}
    if not isinstance(constraints, dict) or not constraints:
        missing.extend(f"constraints.{axis}" for axis, _ in axis_groups)
    else:
        parsed_constraints = dict(constraints)
        for canonical_axis, aliases in axis_groups:
            matched_val = None
            for key in aliases:
                if key in constraints and constraints[key] is not None:
                    matched_val = constraints[key]
                    break
            if not _is_finite_number(matched_val) or float(matched_val) <= 0.0:
                missing.append(f"constraints.{canonical_axis}")
            else:
                parsed_constraints[canonical_axis] = float(matched_val)

    valid_part_count = (
        isinstance(part_count, int) and not isinstance(part_count, bool) and part_count > 0
    )
    if not valid_part_count:
        missing.append("part_count")

    clean_reason = complexity_reason.strip() if isinstance(complexity_reason, str) else ""
    if not clean_reason:
        missing.append("complexity_reason")
    elif valid_part_count and part_count <= 10:
        reason_lower = clean_reason.lower()
        if not any(kw in reason_lower for kw in _NON_TEMPLATE_JUSTIFICATION_KEYWORDS):
            missing.append("complexity_reason")

    if missing:
        raise _ConstraintError(
            "Missing or invalid complex CAD constraints: " + ", ".join(missing),
            missing=missing,
        )

    assert isinstance(object_name, str)
    assert isinstance(part_count, int)
    return object_name.strip(), clean_desc, parsed_constraints, part_count, clean_reason


@mcp.tool()
def generate_cad_model(
    object_name: str = "",
    template: str = "beam_rectangular",
    parameters: CadParametersInput | dict[str, Any] | None = None,
    length_mm: float | None = None,
    width_mm: float | None = None,
    height_mm: float | None = None,
    user_id: str = "default_user",
) -> list[TextContent | ImageContent]:
    """
    Stage 1: Generate a parametric CAD model (model.py + geometry.step + metadata.json)
    and return an inline preview.png image for visual verification before FEA.
    Requires object_name and complete template parameters. Accepts either nested
    `parameters` or flat `length_mm`/`width_mm`/`height_mm` arguments.
    """
    raw_params = _coerce_mapping(parameters)
    merged_params: dict[str, Any] = dict(raw_params) if isinstance(raw_params, dict) else {}
    for key, flat_val in (
        ("length_mm", length_mm),
        ("width_mm", width_mm),
        ("height_mm", height_mm),
    ):
        if flat_val is not None and key not in merged_params:
            merged_params[key] = flat_val

    try:
        clean_name, _clean_template, parsed_params = _validate_cad_constraints(
            object_name=object_name,
            template=template,
            parameters=merged_params if merged_params else raw_params,
        )
    except _ConstraintError as exc:
        return _cad_error("MISSING_CONSTRAINTS", str(exc), missing=exc.missing)
    except ValueError as exc:
        return _cad_error("VALIDATION_ERROR", str(exc))

    run_dir = get_run_directory(update_latest=False, user_id=user_id, object_name=clean_name)
    run_id = run_dir.name

    metadata = generate_rectangular_beam(
        run_dir=run_dir,
        length_mm=parsed_params["length_mm"],
        width_mm=parsed_params["width_mm"],
        height_mm=parsed_params["height_mm"],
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
def generate_complex_cad_model(
    object_name: str = "",
    description: str = "",
    constraints: ComplexConstraintsInput | dict[str, Any] | None = None,
    part_count: int | None = None,
    complexity_reason: str = "",
    cad_script: str | None = None,
    joining_mode: str = "conformal",
    user_id: str = "default_user",
) -> list[TextContent | ImageContent]:
    """
    Stage 1 (Complex Assemblies): Generate a multi-part (> 10 parts) or non-Template
    CAD model via the secondary `text-to-cad` backend (`model.py` + `geometry.step` +
    `metadata.json`) and return an inline `preview.png` image for visual verification
    before Stage 2 FEA.
    """
    try:
        clean_name, clean_desc, parsed_constraints, valid_count, clean_reason = (
            _validate_complex_cad_constraints(
                object_name=object_name,
                description=description,
                constraints=_coerce_mapping(constraints),
                part_count=part_count,
                complexity_reason=complexity_reason,
            )
        )
    except _ConstraintError as exc:
        return _cad_error("MISSING_CONSTRAINTS", str(exc), missing=exc.missing)

    try:
        metadata = generate_text_to_cad_model(
            object_name=clean_name,
            cad_script=cad_script,
            description=clean_desc,
            constraints=parsed_constraints,
            part_count=valid_count,
            complexity_reason=clean_reason,
            joining_mode=joining_mode,
            user_id=user_id,
            render_preview=True,
        )
    except ValueError as exc:
        return _cad_error("VALIDATION_ERROR", str(exc))
    except RuntimeError as exc:
        return _cad_error("TEXT_TO_CAD_ERROR", str(exc))

    run_id = metadata["run_id"]
    run_dir = Path(metadata["run_dir"])
    preview_path = run_dir / "preview.png"

    summary = {
        "run_id": run_id,
        "user_id": user_id,
        "status": "SUCCESS",
        "backend": metadata["backend"],
        "joining_mode": metadata["joining_mode"],
        "part_count": metadata["part_count"],
        "detected_solid_count": metadata["detected_solid_count"],
        "bodies": metadata["bodies"],
        "complexity_reason": metadata["complexity_reason"],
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
    if preview_path.exists():
        b64_png = base64.b64encode(preview_path.read_bytes()).decode("ascii")
        items.append(ImageContent(type="image", data=b64_png, mime_type="image/png"))
    return items


@mcp.tool()
def run_static_fea(
    run_id: str = "",
    material: MaterialInput | dict[str, Any] | str | None = None,
    boundary_faces: BoundaryFacesInput | dict[str, Any] | list[str] | str | None = None,
    load: LoadInput | list[LoadInput] | dict[str, Any] | list[dict[str, Any]] | None = None,
    mesh_size_mm: float = 3.0,
    user_id: str = "default_user",
) -> list[TextContent | ImageContent]:
    """
    Stage 2: Mesh a verified CAD Run Package, build simulation.inp, run CalculiX ccx,
    render an offscreen FEA result summary image, and return TextContent (Verdict,
    peak Von Mises stress, peak displacement, Safety Factor, report.pdf reference)
    alongside inline ImageContent (fea_result.png).
    Requires non-empty run_id, material, boundary_faces (Semantic Faces), and load.
    """
    if not isinstance(run_id, str) or not run_id.strip():
        return _cad_error("MISSING_CONSTRAINTS", "run_id is required.", missing=["run_id"])

    if not _is_finite_number(mesh_size_mm) or float(mesh_size_mm) <= 0.0:
        return _cad_error(
            "VALIDATION_ERROR",
            f"mesh_size_mm must be a positive finite number, got {mesh_size_mm!r}",
        )

    coerced_material = _coerce_mapping(material)
    coerced_boundary_faces = _coerce_mapping(boundary_faces)
    coerced_load = (
        [_coerce_mapping(item) for item in load]
        if isinstance(load, list)
        else _coerce_mapping(load)
    )

    try:
        mat_props, materials_by_body = _validate_material(coerced_material)
        fixed_face = _validate_boundary_faces(coerced_boundary_faces)
        loads = _validate_load(coerced_load)
    except _ConstraintError as exc:
        return _cad_error("MISSING_CONSTRAINTS", str(exc), missing=exc.missing)

    try:
        run_dir = resolve_run_directory(run_id=run_id, user_id=user_id)
    except (FileNotFoundError, ValueError) as exc:
        return _cad_error("FILE_NOT_FOUND", str(exc))

    step_path = run_dir / "geometry.step"
    meta_path = run_dir / "metadata.json"
    if not step_path.exists() or not meta_path.exists():
        return _cad_error("FILE_NOT_FOUND", f"Incomplete Run Package in {run_id}")

    metadata = json.loads(meta_path.read_text(encoding="utf-8"))
    body_ids = [b["body_id"] for b in metadata.get("bodies", []) if isinstance(b, dict) and "body_id" in b]
    if body_ids:
        try:
            mat_props, materials_by_body = _validate_material(coerced_material, body_ids=body_ids)
        except _ConstraintError as exc:
            return _cad_error("MISSING_CONSTRAINTS", str(exc), missing=exc.missing)

    bbox = metadata.get("bounding_box_mm") or {}
    bbox_diag = math.sqrt(
        float(bbox.get("x", 0.0)) ** 2
        + float(bbox.get("y", 0.0)) ** 2
        + float(bbox.get("z", 0.0)) ** 2
    )

    load_faces = [lf for lf, _ in loads]
    load_face_arg: str | list[str] = load_faces[0] if len(load_faces) == 1 else load_faces

    try:
        mesh_data = mesh_step_file(
            step_path=step_path,
            mesh_path=run_dir / "mesh.msh",
            metadata=metadata,
            fixed_face=fixed_face,
            load_face=load_face_arg,
            mesh_size_mm=mesh_size_mm,
        )
        inp_path = write_calculix_deck(
            inp_path=run_dir / "simulation.inp",
            mesh_data=mesh_data,
            material={"e_mpa": mat_props["e_mpa"], "nu": mat_props["nu"]},
            loads=loads,
            materials_by_body=materials_by_body,
        )
        dat_path = run_ccx(inp_path=inp_path)
        elements_by_body = mesh_data.get("elements_by_body")
        yield_by_body = None
        if materials_by_body:
            yield_by_body = {bid: m["yield_mpa"] for bid, m in materials_by_body.items()}
        elif elements_by_body and len(elements_by_body) > 1:
            yield_by_body = {bid: mat_props["yield_mpa"] for bid in elements_by_body}
        results = parse_dat_results(
            dat_path=dat_path,
            yield_mpa=mat_props["yield_mpa"],
            elements_by_body=elements_by_body,
            yield_by_body=yield_by_body,
            bbox_diagonal_mm=bbox_diag if bbox_diag > 0 else None,
        )
    except ValueError as exc:
        return _cad_error("VALIDATION_ERROR", str(exc))
    except RuntimeError as exc:
        msg = str(exc)
        if "RIGID_BODY_MOTION" in msg:
            code = "RIGID_BODY_MOTION"
        elif "MESH_GENERATION_ERROR" in msg:
            code = "MESH_GENERATION_ERROR"
        else:
            code = "SOLVER_DIVERGENCE"
        return _cad_error(code, msg)

    fea_img_path = run_dir / "fea_result.png"
    fixed_face_preview = fixed_face[0] if isinstance(fixed_face, list) else fixed_face
    fea_img_ok = render_fea_result_image(
        output_path=fea_img_path,
        results=results,
        step_path=step_path,
        fixed_face=fixed_face_preview,
        load_face=load_face_arg,
        load_vector=loads[0][1],
        run_id=run_id,
    )

    summary = {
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
            "fea_result": f"run://{user_id}/{run_id}/fea_result.png",
            "report": f"run://{user_id}/{run_id}/report.pdf",
        },
    }

    items: list[TextContent | ImageContent] = [
        TextContent(type="text", text=json.dumps(summary, indent=2))
    ]
    if fea_img_ok and fea_img_path.exists():
        b64_png = base64.b64encode(fea_img_path.read_bytes()).decode("ascii")
        items.append(ImageContent(type="image", data=b64_png, mime_type="image/png"))
    return items


_TOOL_REQUIRED_FIELDS = {
    "generate_cad_model": ["object_name"],
    "generate_complex_cad_model": ["object_name", "description", "constraints"],
    "run_static_fea": ["run_id", "material", "boundary_faces", "load"],
}
for _tool_name, _req_fields in _TOOL_REQUIRED_FIELDS.items():
    _tool_obj = mcp._tool_manager._tools.get(_tool_name)
    if _tool_obj is not None and isinstance(_tool_obj.parameters, dict):
        _tool_obj.parameters["required"] = list(_req_fields)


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
    app = mcp.streamable_http_app(
        transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False)
    )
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
