"""
End-to-end integration test for Ticket 05: Intent 001 Pipeline Verification.

Verifies the complete Intent 001 workflow:
  1. Handshake instructions (`mcp.instructions`) enforce upfront grilling and Visual Verification Gate.
  2. Under-constrained `generate_cad_model` calls are rejected with `MISSING_CONSTRAINTS`
     without creating orphaned Run Packages.
  3. Valid `generate_cad_model` (`object_name="cantilever_bracket"`) creates a semantic Run Package
     `YYYYMMDD_NNN_cantilever_bracket` containing `model.py`, `geometry.step`, `metadata.json`,
     and `preview.png`, and returns `[TextContent, ImageContent]`.
  4. Under-constrained `run_static_fea` calls are rejected with `MISSING_CONSTRAINTS`.
  5. Valid `run_static_fea` executes Gmsh `C3D10` meshing, CalculiX `ccx` solve, renders
     `fea_result.png`, and returns `[TextContent, ImageContent]` with Verdict, stress/displacement,
     Safety Factor, and `report.pdf` resource reference.
  6. All generated Run Packages are cleaned up in `tearDown()` so `artifacts/` stays clean.
"""

import base64
from datetime import datetime
import json
import shutil
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.paths import ARTIFACTS_DIR


class TestIntent001EndToEnd(unittest.TestCase):
    def setUp(self):
        self.test_user = "test_user_intent_001_e2e"
        self.user_root = ARTIFACTS_DIR / "users" / self.test_user
        self.runs_dir = self.user_root / "runs"
        if self.user_root.exists():
            shutil.rmtree(self.user_root)

    def tearDown(self):
        if self.user_root.exists():
            shutil.rmtree(self.user_root, ignore_errors=True)
        users_dir = ARTIFACTS_DIR / "users"
        if users_dir.exists() and not any(users_dir.iterdir()):
            users_dir.rmdir()

    def test_intent_001_full_cad_to_fea_pipeline(self):
        from mcp.types import ImageContent, TextContent
        from src.server import generate_cad_model, mcp, run_static_fea

        # 1. Inspect mcp.instructions for upfront grilling + Visual Verification Gate
        instructions = mcp.instructions or ""
        self.assertIn("Upfront Grilling", instructions)
        for required_term in ("object_name", "material", "boundary_faces", "load"):
            self.assertIn(required_term, instructions)
        self.assertIn("Visual Verification Gate", instructions)
        self.assertIn("preview.png", instructions)
        self.assertIn("run_static_fea", instructions)

        # 2. Under-constrained generate_cad_model is rejected with MISSING_CONSTRAINTS
        for bad_call in (
            {"object_name": "", "template": "beam_rectangular", "parameters": {"length_mm": 200.0, "width_mm": 25.0, "height_mm": 15.0}},
            {"object_name": "cantilever_bracket", "template": "beam_rectangular", "parameters": {"length_mm": 200.0}},
        ):
            err_items = generate_cad_model(user_id=self.test_user, **bad_call)
            self.assertEqual(len(err_items), 1)
            self.assertIsInstance(err_items[0], TextContent)
            err_payload = json.loads(err_items[0].text)
            self.assertEqual(err_payload["status"], "ERROR")
            self.assertEqual(err_payload["error_code"], "MISSING_CONSTRAINTS")

        self.assertFalse(
            self.runs_dir.exists() and any(self.runs_dir.iterdir()),
            "Rejected CAD calls must not leave orphaned Run Packages",
        )

        # 3. Stage 1: generate_cad_model with object_name="cantilever_bracket" and full constraints
        cad_items = generate_cad_model(
            object_name="cantilever_bracket",
            template="beam_rectangular",
            parameters={"length_mm": 200.0, "width_mm": 25.0, "height_mm": 15.0},
            user_id=self.test_user,
        )
        self.assertEqual(len(cad_items), 2)
        cad_text, cad_img = cad_items[0], cad_items[1]
        self.assertIsInstance(cad_text, TextContent)
        self.assertIsInstance(cad_img, ImageContent)

        cad_payload = json.loads(cad_text.text)
        self.assertEqual(cad_payload["status"], "SUCCESS")
        run_id = cad_payload["run_id"]

        today = datetime.now().strftime("%Y%m%d")
        self.assertRegex(run_id, rf"^{today}_\d{{3}}_cantilever_bracket$")

        run_dir = self.runs_dir / run_id
        self.assertTrue(run_dir.is_dir())
        for expected_file in ("model.py", "geometry.step", "metadata.json", "preview.png"):
            self.assertTrue((run_dir / expected_file).is_file(), f"Missing {expected_file} in {run_dir}")

        self.assertEqual(cad_img.mime_type, "image/png")
        cad_png = base64.b64decode(cad_img.data)
        self.assertTrue(cad_png.startswith(b"\x89PNG"))
        self.assertEqual((run_dir / "preview.png").read_bytes(), cad_png)

        # 4. Under-constrained run_static_fea is rejected with MISSING_CONSTRAINTS
        for bad_fea in (
            {"material": None, "boundary_faces": {"fixed_face": "FACE_MIN_X"}, "load": {"face": "FACE_MAX_X", "magnitude_n": 500.0, "direction": "-Y"}},
            {"material": "aluminum_6061_t6", "boundary_faces": {}, "load": {"face": "FACE_MAX_X", "magnitude_n": 500.0, "direction": "-Y"}},
            {"material": "aluminum_6061_t6", "boundary_faces": {"fixed_face": "FACE_MIN_X"}, "load": {}},
        ):
            fea_err = run_static_fea(run_id=run_id, user_id=self.test_user, **bad_fea)
            self.assertEqual(len(fea_err), 1)
            self.assertIsInstance(fea_err[0], TextContent)
            fea_err_payload = json.loads(fea_err[0].text)
            self.assertEqual(fea_err_payload["status"], "ERROR")
            self.assertEqual(fea_err_payload["error_code"], "MISSING_CONSTRAINTS")

        # 5. Stage 2: run_static_fea with full constraints
        fea_items = run_static_fea(
            run_id=run_id,
            material="aluminum_6061_t6",
            boundary_faces={"fixed_face": "FACE_MIN_X"},
            load={"face": "FACE_MAX_X", "magnitude_n": 500.0, "direction": "-Y"},
            mesh_size_mm=5.0,
            user_id=self.test_user,
        )
        self.assertEqual(len(fea_items), 2)
        fea_text, fea_img = fea_items[0], fea_items[1]
        self.assertIsInstance(fea_text, TextContent)
        self.assertIsInstance(fea_img, ImageContent)

        fea_payload = json.loads(fea_text.text)
        self.assertEqual(fea_payload["status"], "SUCCESS")

        # Verify Gmsh tetrahedral meshing and CalculiX ccx solve artifacts
        self.assertIn(fea_payload["mesh_summary"]["element_type"], {"C3D4", "C3D10"})
        self.assertGreater(fea_payload["mesh_summary"]["nodes"], 0)
        self.assertGreater(fea_payload["mesh_summary"]["elements"], 0)
        self.assertTrue((run_dir / "mesh.msh").is_file())
        self.assertTrue((run_dir / "simulation.inp").is_file())
        self.assertTrue((run_dir / "simulation.dat").is_file())
        self.assertGreater((run_dir / "simulation.dat").stat().st_size, 50)

        # Verify numerical results, Verdict, and report.pdf resource reference
        results = fea_payload["results"]
        self.assertGreater(results["max_von_mises_mpa"], 0.0)
        self.assertGreater(results["max_displacement_mm"], 0.0)
        self.assertGreater(results["safety_factor"], 0.0)
        self.assertIn(results["verdict"], {"PASS", "FAIL"})
        self.assertEqual(
            fea_payload["resources"]["report"],
            f"run://{self.test_user}/{run_id}/report.pdf",
        )

        # Verify fea_result.png creation and inline ImageContent
        fea_png_path = run_dir / "fea_result.png"
        self.assertTrue(fea_png_path.is_file())
        fea_png = base64.b64decode(fea_img.data)
        self.assertEqual(fea_img.mime_type, "image/png")
        self.assertTrue(fea_png.startswith(b"\x89PNG"))
        self.assertGreater(len(fea_png), 1000)
        self.assertEqual(fea_png_path.read_bytes(), fea_png)


if __name__ == "__main__":
    unittest.main()
