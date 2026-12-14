"""
Integration test for Ticket 10: Aluminum Chair Dual-Load (Seat + Backrest) CalculiX FEA & Deliverable Test.

Verifies that:
1. `generate_complex_cad_model` generates the 14-part welded aluminum chair
   (`object_name="aluminum_chair"`) in an isolated user Run Package.
2. `run_static_fea` accepts `material="aluminum_6061_t6"`, fixed leg bases
   (`FACE_MIN_Z`), and dual loads (downward -Z 750 N on `FACE_MAX_Z` +
   backward +Y 250 N on `FACE_MAX_Y`).
3. CalculiX `ccx` completes without solver errors and returns `[TextContent, ImageContent]`
   with valid `max_von_mises_mpa`, `max_displacement_mm`, `safety_factor`,
   `verdict` (`PASS`/`FAIL`), `report.pdf` resource URI, and non-empty inline PNG
   `ImageContent` (`fea_result.png`).
4. Run Packages are cleaned up in `tearDown()`.
"""

import base64
import json
import math
import shutil
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.paths import ARTIFACTS_DIR
from tests.test_aluminum_chair_meshing import ALUMINUM_CHAIR_CAD_SCRIPT


class TestAluminumChairFeaDualLoad(unittest.TestCase):
    """End-to-end CAD + dual-load CalculiX FEA test for the 14-part aluminum chair."""

    def setUp(self) -> None:
        self.test_user = "test_user_aluminum_chair_10"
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

    def test_aluminum_chair_dual_load_static_fea(self) -> None:
        from src.server import generate_complex_cad_model, run_static_fea

        cad_items = generate_complex_cad_model(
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
        self.assertEqual(len(cad_items), 2)
        cad_payload = json.loads(cad_items[0].text)
        self.assertEqual(cad_payload["status"], "SUCCESS")
        run_id = cad_payload["run_id"]
        run_dir = self.runs_dir / run_id

        fea_items = run_static_fea(
            run_id=run_id,
            material="aluminum_6061_t6",
            boundary_faces={"fixed_face": "FACE_MIN_Z"},
            load=[
                {"face": "FACE_MAX_Z", "magnitude_n": 750.0, "direction": "-Z"},
                {"face": "FACE_MAX_Y", "magnitude_n": 250.0, "direction": "+Y"},
            ],
            mesh_size_mm=20.0,
            user_id=self.test_user,
        )

        self.assertEqual(len(fea_items), 2, f"Expected [TextContent, ImageContent], got: {fea_items}")
        fea_payload = json.loads(fea_items[0].text)
        self.assertEqual(fea_payload["status"], "SUCCESS", f"FEA failed: {fea_payload}")

        results = fea_payload["results"]
        self.assertTrue(math.isfinite(results["max_von_mises_mpa"]))
        self.assertGreater(results["max_von_mises_mpa"], 0.0)
        self.assertTrue(math.isfinite(results["max_displacement_mm"]))
        self.assertGreater(results["max_displacement_mm"], 0.0)
        self.assertTrue(math.isfinite(results["safety_factor"]))
        self.assertGreater(results["safety_factor"], 0.0)
        self.assertIn(results["verdict"], ("PASS", "FAIL"))

        resources = fea_payload["resources"]
        self.assertEqual(resources["report"], f"run://{self.test_user}/{run_id}/report.pdf")
        self.assertEqual(resources["fea_result"], f"run://{self.test_user}/{run_id}/fea_result.png")

        self.assertTrue((run_dir / "simulation.inp").is_file())
        self.assertTrue((run_dir / "simulation.dat").is_file())
        fea_img_path = run_dir / "fea_result.png"
        self.assertTrue(fea_img_path.is_file())
        self.assertGreater(fea_img_path.stat().st_size, 0)

        self.assertEqual(fea_items[1].type, "image")
        self.assertEqual(fea_items[1].mime_type, "image/png")
        raw_png = base64.b64decode(fea_items[1].data)
        self.assertTrue(raw_png.startswith(b"\x89PNG"))


if __name__ == "__main__":
    unittest.main()
