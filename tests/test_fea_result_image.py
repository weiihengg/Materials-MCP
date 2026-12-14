"""
TDD tests for Ticket 04: Offscreen FEA Result Image & Inline ImageContent Hand-off.
Verifies:
  1. Headless offscreen FEA result renderer produces fea_result.png using matplotlib Agg
     with zero X11 dependencies and closes all figure handles cleanly.
  2. run_static_fea returns [TextContent, ImageContent] with peak Von Mises stress,
     peak displacement, Safety Factor, Verdict, report.pdf reference, and valid PNG bytes.
"""

import base64
import json
import shutil
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.paths import ARTIFACTS_DIR


class TestTicket04FeaResultImage(unittest.TestCase):
    def setUp(self):
        self.test_user = "test_user_fea_img_04"
        self.user_root = ARTIFACTS_DIR / "users" / self.test_user
        if self.user_root.exists():
            shutil.rmtree(self.user_root)

    def tearDown(self):
        if self.user_root.exists():
            shutil.rmtree(self.user_root, ignore_errors=True)
        users_dir = ARTIFACTS_DIR / "users"
        if users_dir.exists() and not any(users_dir.iterdir()):
            users_dir.rmdir()

    def test_01_render_fea_result_image_headless_and_closes_figures(self):
        import matplotlib
        import matplotlib.pyplot as plt
        from src.cad import generate_rectangular_beam
        from src.paths import get_run_directory
        from src.preview import render_fea_result_image

        run_dir = get_run_directory(
            update_latest=False,
            user_id=self.test_user,
            object_name="FEA Render Unit Beam",
        )
        generate_rectangular_beam(
            run_dir=run_dir,
            length_mm=150.0,
            width_mm=20.0,
            height_mm=10.0,
        )

        out_png = run_dir / "fea_result.png"
        sample_results = {
            "max_displacement_mm": 0.1423,
            "max_von_mises_mpa": 45.6,
            "yield_mpa": 276.0,
            "required_safety_factor": 2.0,
            "safety_factor": 6.05,
            "verdict": "PASS",
        }

        figs_before = set(plt.get_fignums())
        ok = render_fea_result_image(
            output_path=out_png,
            results=sample_results,
            step_path=run_dir / "geometry.step",
            fixed_face="FACE_MIN_X",
            load_face="FACE_MAX_X",
            load_vector=(0.0, -500.0, 0.0),
            run_id=run_dir.name,
        )
        figs_after = set(plt.get_fignums())

        self.assertTrue(ok)
        self.assertEqual(matplotlib.get_backend().lower(), "agg")
        self.assertEqual(figs_before, figs_after, "Figure handles were not closed cleanly")
        self.assertTrue(out_png.is_file())
        raw = out_png.read_bytes()
        self.assertGreater(len(raw), 1000)
        self.assertTrue(raw.startswith(b"\x89PNG"))

    def test_02_run_static_fea_returns_text_and_inline_image_content(self):
        from mcp.types import ImageContent, TextContent
        from src.server import generate_cad_model, run_static_fea

        cad_items = generate_cad_model(
            object_name="Inline FEA Beam",
            template="beam_rectangular",
            parameters={
                "length_mm": 200.0,
                "width_mm": 25.0,
                "height_mm": 15.0,
            },
            user_id=self.test_user,
        )
        self.assertEqual(len(cad_items), 2)
        cad_payload = json.loads(cad_items[0].text)
        run_id = cad_payload["run_id"]

        fea_items = run_static_fea(
            run_id=run_id,
            material={"e_mpa": 68900.0, "nu": 0.33, "yield_mpa": 276.0},
            boundary_faces={"fixed_face": "FACE_MIN_X"},
            load={"face": "FACE_MAX_X", "magnitude_n": 500.0, "direction": "-Y"},
            mesh_size_mm=5.0,
            user_id=self.test_user,
        )

        self.assertIsInstance(fea_items, list)
        self.assertEqual(len(fea_items), 2)

        text_item, img_item = fea_items[0], fea_items[1]
        self.assertIsInstance(text_item, TextContent)
        self.assertIsInstance(img_item, ImageContent)

        payload = json.loads(text_item.text)
        self.assertEqual(payload["status"], "SUCCESS")
        self.assertIn("results", payload)
        results = payload["results"]
        self.assertIn("max_von_mises_mpa", results)
        self.assertIn("max_displacement_mm", results)
        self.assertIn("safety_factor", results)
        self.assertIn(results["verdict"], {"PASS", "FAIL"})
        self.assertIn("report.pdf", text_item.text)

        self.assertEqual(img_item.mime_type, "image/png")
        decoded_png = base64.b64decode(img_item.data)
        self.assertGreater(len(decoded_png), 1000)
        self.assertTrue(decoded_png.startswith(b"\x89PNG"))

        fea_png_path = self.user_root / "runs" / run_id / "fea_result.png"
        self.assertTrue(fea_png_path.is_file())
        self.assertEqual(fea_png_path.read_bytes(), decoded_png)


if __name__ == "__main__":
    unittest.main()
