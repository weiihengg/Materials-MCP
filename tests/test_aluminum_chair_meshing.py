"""
Integration test for Ticket 09: Aluminum Chair (> 10 Components) CAD & Gmsh C3D10 Meshing.

Verifies that:
1. `generate_complex_cad_model` generates a > 10-component welded aluminum chair
   (14 joined components fused into a single connected watertight solid) in a
   `YYYYMMDD_NNN_aluminum_chair` Run Package with `geometry.step`, `metadata.json`,
   `model.py`, and `preview.png`.
2. `src.meshing.mesher.mesh_step_file` meshes `geometry.step` into second-order
   `C3D10` tetrahedral elements with positive element count, resolved boundary
   node sets (`FACE_MIN_Z`, `FACE_MAX_Y`), and zero degenerate/zero-volume elements.
"""

import base64
from datetime import datetime
import json
import shutil
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.meshing.mesher import mesh_step_file
from src.paths import ARTIFACTS_DIR


ALUMINUM_CHAIR_CAD_SCRIPT = '''"""14-component welded aluminum chair fused into a single watertight solid."""
import build123d as b3d
import cad


def _box_at(dx: float, dy: float, dz: float, cx: float, cy: float, cz: float) -> b3d.Solid:
    return b3d.Pos(cx, cy, cz) * b3d.Box(dx, dy, dz)


@cad.model(name="aluminum_chair")
def build():
    # 1-4: Four 30x30 mm legs (Z: 0..445 mm, overlapping 5 mm into seat pan)
    parts = [
        _box_at(30.0, 30.0, 445.0, -205.0, -205.0, 222.5),  # Front-Left Leg
        _box_at(30.0, 30.0, 445.0, 205.0, -205.0, 222.5),   # Front-Right Leg
        _box_at(30.0, 30.0, 445.0, -205.0, 205.0, 222.5),   # Rear-Left Leg
        _box_at(30.0, 30.0, 445.0, 205.0, 205.0, 222.5),    # Rear-Right Leg
        # 5: Seat pan (460x460x20 mm, Z: 440..460 mm)
        _box_at(460.0, 460.0, 20.0, 0.0, 0.0, 450.0),
        # 6-7: Two side cross-braces connecting front & rear legs (Z: 137.5..162.5 mm)
        _box_at(25.0, 390.0, 25.0, -205.0, 0.0, 150.0),     # Left Cross-Brace
        _box_at(25.0, 390.0, 25.0, 205.0, 0.0, 150.0),      # Right Cross-Brace
        # 8-9: Two rear backrest posts (Z: 455..860 mm, overlapping seat pan)
        _box_at(30.0, 30.0, 405.0, -205.0, 215.0, 657.5),   # Left Backrest Post
        _box_at(30.0, 30.0, 405.0, 205.0, 215.0, 657.5),    # Right Backrest Post
        # 10: Backrest panel (X: -200..200 mm, Z: 680..850 mm, overlapping posts)
        _box_at(400.0, 20.0, 170.0, 0.0, 215.0, 765.0),
        # 11-12: Two front armrest posts (Z: 455..645 mm, overlapping seat pan)
        _box_at(30.0, 30.0, 190.0, -215.0, -180.0, 550.0),  # Left Front Armrest Post
        _box_at(30.0, 30.0, 190.0, 215.0, -180.0, 550.0),   # Right Front Armrest Post
        # 13-14: Two armrests connecting front armrest posts to backrest posts (Z: 640..660 mm)
        _box_at(30.0, 410.0, 20.0, -215.0, 10.0, 650.0),    # Left Armrest
        _box_at(30.0, 410.0, 20.0, 215.0, 10.0, 650.0),     # Right Armrest
    ]
    fused = parts[0]
    for part in parts[1:]:
        fused = fused + part
    return fused


if __name__ == "__main__":
    cad.model.export(build, "geometry.step", daemon=False)
'''


def _tet_volume(
    p0: tuple[float, float, float],
    p1: tuple[float, float, float],
    p2: tuple[float, float, float],
    p3: tuple[float, float, float],
) -> float:
    """Compute unsigned volume of a tetrahedron from its 4 corner vertices."""
    ax, ay, az = p1[0] - p0[0], p1[1] - p0[1], p1[2] - p0[2]
    bx, by, bz = p2[0] - p0[0], p2[1] - p0[1], p2[2] - p0[2]
    cx, cy, cz = p3[0] - p0[0], p3[1] - p0[1], p3[2] - p0[2]
    cxp = by * cz - bz * cy
    cyp = bz * cx - bx * cz
    czp = bx * cy - by * cx
    return abs(ax * cxp + ay * cyp + az * czp) / 6.0


class TestAluminumChairMeshing(unittest.TestCase):
    """End-to-end CAD generation + Gmsh C3D10 meshing test for a 14-part aluminum chair."""

    def setUp(self) -> None:
        self.test_user = "test_user_aluminum_chair_09"
        self.user_root = ARTIFACTS_DIR / "users" / self.test_user
        self.runs_dir = self.user_root / "runs"
        if self.user_root.exists():
            shutil.rmtree(self.user_root, ignore_errors=True)

    def tearDown(self) -> None:
        if self.user_root.exists():
            shutil.rmtree(self.user_root, ignore_errors=True)
        users_dir = ARTIFACTS_DIR / "users"
        if users_dir.exists() and not any(users_dir.iterdir()):
            users_dir.rmdir()

    def test_aluminum_chair_cad_and_c3d10_meshing(self) -> None:
        from src.server import generate_complex_cad_model

        items = generate_complex_cad_model(
            object_name="aluminum_chair",
            description=(
                "14-part welded aluminum chair assembly with 4 legs, 2 cross-braces, "
                "seat pan, 2 backrest posts, backrest panel, 2 front armrest posts, and 2 armrests"
            ),
            constraints={"length_mm": 460.0, "width_mm": 460.0, "height_mm": 860.0},
            part_count=14,
            complexity_reason="14-part multi-joint welded aluminum chair exceeding 10-part template scope",
            cad_script=ALUMINUM_CHAIR_CAD_SCRIPT,
            user_id=self.test_user,
        )

        self.assertEqual(len(items), 2)
        payload = json.loads(items[0].text)
        self.assertEqual(payload["status"], "SUCCESS")
        self.assertEqual(payload["backend"], "text-to-cad")
        self.assertEqual(payload["part_count"], 14)
        self.assertGreater(payload["part_count"], 10)
        self.assertEqual(payload["detected_solid_count"], 1)

        today = datetime.now().strftime("%Y%m%d")
        run_id = payload["run_id"]
        self.assertRegex(run_id, rf"^{today}_\d{{3}}_aluminum_chair$")

        run_dir = self.runs_dir / run_id
        step_path = run_dir / "geometry.step"
        meta_path = run_dir / "metadata.json"
        preview_path = run_dir / "preview.png"
        model_path = run_dir / "model.py"

        for artifact in (model_path, step_path, meta_path, preview_path):
            self.assertTrue(artifact.exists(), f"Missing artifact: {artifact}")
            self.assertGreater(artifact.stat().st_size, 0, f"Empty artifact: {artifact}")

        self.assertEqual(items[1].mime_type, "image/png")
        self.assertTrue(base64.b64decode(items[1].data).startswith(b"\x89PNG"))

        metadata = json.loads(meta_path.read_text(encoding="utf-8"))
        self.assertEqual(metadata["backend"], "text-to-cad")
        self.assertGreater(metadata["part_count"], 10)
        self.assertEqual(metadata["detected_solid_count"], 1)
        self.assertAlmostEqual(metadata["dimensions"]["length_mm"], 460.0, places=2)
        self.assertAlmostEqual(metadata["dimensions"]["width_mm"], 460.0, places=2)
        self.assertAlmostEqual(metadata["dimensions"]["height_mm"], 860.0, places=2)

        face_ids = {f["face_id"] for f in metadata["semantic_faces"]}
        for required_face in ("FACE_MIN_Z", "FACE_MAX_Y", "FACE_MAX_Z"):
            self.assertIn(required_face, face_ids)

        mesh_path = run_dir / "mesh.msh"
        mesh_data = mesh_step_file(
            step_path=step_path,
            mesh_path=mesh_path,
            metadata=metadata,
            fixed_face="FACE_MIN_Z",
            load_face="FACE_MAX_Y",
            mesh_size_mm=20.0,
            element_order=2,
        )

        self.assertTrue(mesh_path.exists())
        self.assertGreater(mesh_path.stat().st_size, 0)
        self.assertEqual(mesh_data["element_type"], "C3D10")
        self.assertGreater(len(mesh_data["nodes"]), 0)
        self.assertGreater(len(mesh_data["elements"]), 0)
        self.assertGreater(len(mesh_data["fixed_nodes"]), 0)
        self.assertGreater(len(mesh_data["loaded_nodes"]), 0)

        nodes = mesh_data["nodes"]
        min_vol = float("inf")
        for elem_id, elem_nodes in mesh_data["elements"].items():
            self.assertEqual(len(elem_nodes), 10, f"Element {elem_id} does not have 10 nodes")
            vol = _tet_volume(
                nodes[elem_nodes[0]],
                nodes[elem_nodes[1]],
                nodes[elem_nodes[2]],
                nodes[elem_nodes[3]],
            )
            self.assertGreater(vol, 1e-6, f"Degenerate/zero-volume element {elem_id}: vol={vol}")
            if vol < min_vol:
                min_vol = vol
        self.assertGreater(min_vol, 1e-6)


if __name__ == "__main__":
    unittest.main()
