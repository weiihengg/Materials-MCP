"""
Gmsh tetrahedral mesher for Materials-MCP.
Generates a 3D mesh from geometry.step and maps Semantic Faces from metadata.json
to CalculiX node sets using geometric plane matching.
"""

import json
import math
import subprocess
import sys
import threading
from pathlib import Path
from typing import Any


def _lookup_face(metadata: dict[str, Any], face_id: str) -> dict[str, Any]:
    for face in metadata.get("semantic_faces", []):
        if face.get("face_id") == face_id:
            return face
    available = [f.get("face_id") for f in metadata.get("semantic_faces", [])]
    raise ValueError(f"Unknown semantic face {face_id!r}. Available: {available}")


def _nodes_on_face(
    nodes: dict[int, tuple[float, float, float]],
    face_meta: dict[str, Any],
    tol: float,
    allowed_nodes: set[int] | None = None,
) -> list[int]:
    """Select mesh nodes lying on the plane defined by face center and normal."""
    cx, cy, cz = face_meta["center_mm"]
    nx, ny, nz = face_meta["normal"]
    matched = []
    for nid, (x, y, z) in nodes.items():
        if allowed_nodes is not None and nid not in allowed_nodes:
            continue
        dist = abs((x - cx) * nx + (y - cy) * ny + (z - cz) * nz)
        if dist < tol:
            matched.append(nid)
    return sorted(matched)


def _body_id_for_face(face_id: str, face_meta: dict[str, Any]) -> str | None:
    if isinstance(face_meta.get("body_id"), str) and face_meta["body_id"]:
        return face_meta["body_id"]
    if ":" in face_id:
        prefix, _ = face_id.split(":", 1)
        if prefix.startswith("BODY_"):
            return prefix
    return None


def _mesh_in_process(
    step_path: Path,
    mesh_path: Path,
    fixed_metas: dict[str, dict[str, Any]],
    load_metas: dict[str, dict[str, Any]],
    mesh_size_mm: float,
    element_order: int = 1,
) -> dict[str, Any]:
    import gmsh

    gmsh.initialize()
    try:
        gmsh.option.setNumber("General.Terminal", 0)
        gmsh.open(str(step_path))

        volumes = gmsh.model.getEntities(3)
        volume_groups: list[tuple[str, list[int]]] = []
        if len(volumes) > 1:
            _out, out_map = gmsh.model.occ.fragment(volumes, [])
            gmsh.model.occ.synchronize()
            for idx, mapped_entities in enumerate(out_map, start=1):
                vol_tags = [tag for dim, tag in mapped_entities if dim == 3]
                if vol_tags:
                    volume_groups.append((f"BODY_{idx}", vol_tags))
        elif len(volumes) == 1:
            volume_groups.append(("BODY_1", [volumes[0][1]]))

        gmsh.option.setNumber("Mesh.CharacteristicLengthMax", float(mesh_size_mm))
        gmsh.option.setNumber("Mesh.ElementOrder", int(element_order))
        gmsh.model.mesh.generate(3)
        gmsh.write(str(mesh_path))

        node_tags, node_coords, _ = gmsh.model.mesh.getNodes()
        nodes: dict[int, tuple[float, float, float]] = {}
        for i, tag in enumerate(node_tags):
            nodes[int(tag)] = (
                float(node_coords[3 * i]),
                float(node_coords[3 * i + 1]),
                float(node_coords[3 * i + 2]),
            )

        elem_types, elem_tags_list, elem_node_tags_list = gmsh.model.mesh.getElements(dim=3)
        elements: dict[int, list[int]] = {}
        ccx_etype = None

        for etype, etags, enodes in zip(elem_types, elem_tags_list, elem_node_tags_list):
            if etype == 11:
                ccx_etype = "C3D10"
                nodes_per = 10
            elif etype == 4:
                ccx_etype = "C3D4"
                nodes_per = 4
            else:
                continue
            for j, etag in enumerate(etags):
                start = j * nodes_per
                elements[int(etag)] = [int(n) for n in enodes[start : start + nodes_per]]
            break

        if not elements or ccx_etype is None:
            raise RuntimeError("MESH_GENERATION_ERROR: Gmsh produced no 3D tetrahedral elements.")

        elements_by_body: dict[str, list[int]] = {}
        nodes_by_body: dict[str, set[int]] = {}
        for body_id, vol_tags in volume_groups:
            body_elem_ids: list[int] = []
            body_node_ids: set[int] = set()
            for vtag in vol_tags:
                v_etypes, v_etags_list, _ = gmsh.model.mesh.getElements(dim=3, tag=vtag)
                for etype, etags in zip(v_etypes, v_etags_list):
                    if etype in (4, 11):
                        for etag in etags:
                            eid = int(etag)
                            if eid in elements:
                                body_elem_ids.append(eid)
                                body_node_ids.update(elements[eid])
            if body_elem_ids:
                elements_by_body[body_id] = sorted(body_elem_ids)
                nodes_by_body[body_id] = body_node_ids
    finally:
        gmsh.finalize()

    tol = max(float(mesh_size_mm) * 0.1, 1e-3)
    all_fixed_nodes: set[int] = set()
    for ff, fmeta in fixed_metas.items():
        body_id = _body_id_for_face(ff, fmeta)
        allowed = nodes_by_body.get(body_id) if body_id is not None else None
        if body_id is not None and allowed is None:
            raise RuntimeError(f"MESH_GENERATION_ERROR: Body {body_id} has no meshed elements for {ff}")
        ff_nodes = _nodes_on_face(nodes, fmeta, tol, allowed_nodes=allowed)
        if not ff_nodes:
            raise RuntimeError(f"MESH_GENERATION_ERROR: No nodes matched fixed_face {ff}")
        all_fixed_nodes.update(ff_nodes)
    fixed_nodes = sorted(all_fixed_nodes)

    loaded_nodes_by_face: dict[str, list[int]] = {}
    all_loaded_nodes: set[int] = set()
    for lf, lmeta in load_metas.items():
        body_id = _body_id_for_face(lf, lmeta)
        allowed = nodes_by_body.get(body_id) if body_id is not None else None
        if body_id is not None and allowed is None:
            raise RuntimeError(f"MESH_GENERATION_ERROR: Body {body_id} has no meshed elements for {lf}")
        lf_nodes = _nodes_on_face(nodes, lmeta, tol, allowed_nodes=allowed)
        if not lf_nodes:
            raise RuntimeError(f"MESH_GENERATION_ERROR: No nodes matched load_face {lf}")
        loaded_nodes_by_face[lf] = lf_nodes
        all_loaded_nodes.update(lf_nodes)

    return {
        "nodes": nodes,
        "elements": elements,
        "elements_by_body": elements_by_body,
        "element_type": ccx_etype,
        "fixed_nodes": fixed_nodes,
        "loaded_nodes": sorted(all_loaded_nodes),
        "loaded_nodes_by_face": loaded_nodes_by_face,
    }


def mesh_step_file(
    step_path: Path,
    mesh_path: Path,
    metadata: dict[str, Any],
    fixed_face: str | list[str],
    load_face: str | list[str],
    mesh_size_mm: float = 3.0,
    element_order: int = 1,
) -> dict[str, Any]:
    """
    Mesh geometry.step into 3D tetrahedral elements and extract boundary node sets.
    """
    if not step_path.exists():
        raise FileNotFoundError(f"STEP file not found: {step_path}")
    if not math.isfinite(mesh_size_mm) or mesh_size_mm <= 0:
        raise ValueError(f"mesh_size_mm must be a positive finite number, got {mesh_size_mm}")
    if element_order not in (1, 2):
        raise ValueError(f"element_order must be 1 or 2, got {element_order}")

    target_fixed_faces = [fixed_face] if isinstance(fixed_face, str) else list(fixed_face)
    if not target_fixed_faces:
        raise ValueError("fixed_face must not be empty")
    target_load_faces = [load_face] if isinstance(load_face, str) else list(load_face)
    if not target_load_faces:
        raise ValueError("load_face must not be empty")
    for lf in target_load_faces:
        if lf in target_fixed_faces:
            raise ValueError(f"fixed_face and load_face cannot be identical ({lf})")

    fixed_metas = {ff: _lookup_face(metadata, ff) for ff in dict.fromkeys(target_fixed_faces)}
    load_metas = {lf: _lookup_face(metadata, lf) for lf in dict.fromkeys(target_load_faces)}

    if threading.current_thread() is threading.main_thread():
        return _mesh_in_process(
            step_path,
            mesh_path,
            fixed_metas,
            load_metas,
            mesh_size_mm,
            element_order=element_order,
        )

    # Gmsh registers SIGINT handlers on initialize(), which fails outside the main thread.
    payload = json.dumps(
        {
            "step_path": str(step_path),
            "mesh_path": str(mesh_path),
            "metadata": metadata,
            "fixed_face": target_fixed_faces,
            "load_face": target_load_faces,
            "mesh_size_mm": float(mesh_size_mm),
            "element_order": int(element_order),
        }
    )
    proc = subprocess.run(
        [sys.executable, "-m", "src.meshing.mesher"],
        input=payload,
        capture_output=True,
        text=True,
        timeout=120,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"MESH_GENERATION_ERROR: {proc.stderr.strip()}")
    raw = json.loads(proc.stdout)
    raw["nodes"] = {int(k): tuple(v) for k, v in raw["nodes"].items()}
    raw["elements"] = {int(k): v for k, v in raw["elements"].items()}
    return raw


if __name__ == "__main__":
    req = json.loads(sys.stdin.read())
    res = mesh_step_file(
        step_path=Path(req["step_path"]),
        mesh_path=Path(req["mesh_path"]),
        metadata=req["metadata"],
        fixed_face=req["fixed_face"],
        load_face=req["load_face"],
        mesh_size_mm=req["mesh_size_mm"],
        element_order=req.get("element_order", 1),
    )
    print(json.dumps(res))
