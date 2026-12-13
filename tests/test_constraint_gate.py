"""
TDD tests for Ticket 03: Server-Side Constraint Gate (generate_cad_model & run_static_fea).
Verifies that under-constrained requests are rejected with structured MISSING_CONSTRAINTS errors
without creating orphaned Run Packages or running the solver, and that valid requests succeed
with semantic Run Package naming (YYYYMMDD_NNN_<object_slug>).
"""

from datetime import datetime
import json
import re
import shutil
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.paths import ARTIFACTS_DIR


class TestConstraintGate(unittest.TestCase):
    def setUp(self):
        self.test_user = "test_user_constraint_gate"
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

    def _assert_no_run_packages(self):
        if self.runs_dir.exists():
            entries = [p for p in self.runs_dir.iterdir() if p.is_dir()]
            self.assertEqual(entries, [], f"Orphaned Run Packages created: {entries}")

    def test_generate_cad_rejects_missing_or_invalid_object_name_without_orphan_dir(self):
        from src.server import generate_cad_model

        valid_params = {"length_mm": 200.0, "width_mm": 25.0, "height_mm": 15.0}
        for bad_name in ("", "   ", "---", "../escape", "foo/bar"):
            with self.subTest(object_name=bad_name):
                items = generate_cad_model(
                    object_name=bad_name,
                    template="beam_rectangular",
                    parameters=valid_params,
                    user_id=self.test_user,
                )
                self.assertEqual(len(items), 1)
                payload = json.loads(items[0].text)
                self.assertEqual(payload["status"], "ERROR")
                self.assertEqual(payload["error_code"], "MISSING_CONSTRAINTS")
                self._assert_no_run_packages()

    def test_generate_cad_rejects_missing_or_incomplete_parameters_without_orphan_dir(self):
        from src.server import generate_cad_model

        bad_param_cases = [
            None,
            {},
            {"length_mm": 200.0},
            {"length_mm": 200.0, "width_mm": 25.0},
            {"length_mm": 200.0, "width_mm": 25.0, "height_mm": None},
            {"length_mm": -10.0, "width_mm": 25.0, "height_mm": 15.0},
            {"length_mm": "200mm", "width_mm": 25.0, "height_mm": 15.0},
        ]
        for bad_params in bad_param_cases:
            with self.subTest(parameters=bad_params):
                items = generate_cad_model(
                    object_name="Cantilever Beam",
                    template="beam_rectangular",
                    parameters=bad_params,
                    user_id=self.test_user,
                )
                self.assertEqual(len(items), 1)
                payload = json.loads(items[0].text)
                self.assertEqual(payload["status"], "ERROR")
                self.assertEqual(payload["error_code"], "MISSING_CONSTRAINTS")
                self._assert_no_run_packages()

    def test_generate_cad_with_valid_constraints_creates_semantic_run_package(self):
        from src.server import generate_cad_model

        items = generate_cad_model(
            object_name="Oak Shelf Bracket",
            template="beam_rectangular",
            parameters={"length_mm": 200.0, "width_mm": 25.0, "height_mm": 15.0},
            user_id=self.test_user,
        )
        self.assertEqual(len(items), 2)
        payload = json.loads(items[0].text)
        self.assertEqual(payload["status"], "SUCCESS")

        today = datetime.now().strftime("%Y%m%d")
        run_id = payload["run_id"]
        self.assertRegex(run_id, rf"^{today}_\d{{3}}_oak_shelf_bracket$")
        run_dir = self.runs_dir / run_id
        self.assertTrue(run_dir.is_dir())
        self.assertTrue((run_dir / "model.py").is_file())
        self.assertTrue((run_dir / "geometry.step").is_file())
        self.assertTrue((run_dir / "preview.png").is_file())

    def test_run_static_fea_rejects_missing_or_incomplete_material(self):
        from src.server import run_static_fea

        valid_bc = {"fixed_face": "FACE_MIN_X"}
        valid_load = {"face": "FACE_MAX_X", "magnitude_n": 500.0, "direction": "-Y"}

        bad_materials = [
            None,
            "",
            "   ",
            {},
            {"e_mpa": 68900.0, "nu": 0.33},  # missing yield_mpa
            {"e_mpa": 68900.0, "yield_mpa": 276.0},  # missing nu
            {"nu": 0.33, "yield_mpa": 276.0},  # missing e_mpa
            {"e_mpa": -100.0, "nu": 0.33, "yield_mpa": 276.0},
            "unobtainium_unknown",
        ]
        for bad_mat in bad_materials:
            with self.subTest(material=bad_mat):
                items = run_static_fea(
                    run_id="20261213_001_dummy",
                    material=bad_mat,
                    boundary_faces=valid_bc,
                    load=valid_load,
                    user_id=self.test_user,
                )
                self.assertEqual(len(items), 1)
                resp = json.loads(items[0].text)
                self.assertEqual(resp["status"], "ERROR")
                self.assertEqual(resp["error_code"], "MISSING_CONSTRAINTS")

    def test_run_static_fea_rejects_missing_or_empty_boundary_faces(self):
        from src.server import run_static_fea

        valid_mat = {"e_mpa": 68900.0, "nu": 0.33, "yield_mpa": 276.0}
        valid_load = {"face": "FACE_MAX_X", "magnitude_n": 500.0, "direction": "-Y"}

        for bad_bc in (None, "", {}, [], {"fixed_face": ""}, {"fixed": []}):
            with self.subTest(boundary_faces=bad_bc):
                items = run_static_fea(
                    run_id="20261213_001_dummy",
                    material=valid_mat,
                    boundary_faces=bad_bc,
                    load=valid_load,
                    user_id=self.test_user,
                )
                self.assertEqual(len(items), 1)
                resp = json.loads(items[0].text)
                self.assertEqual(resp["status"], "ERROR")
                self.assertEqual(resp["error_code"], "MISSING_CONSTRAINTS")

    def test_run_static_fea_rejects_missing_or_incomplete_load(self):
        from src.server import run_static_fea

        valid_mat = {"e_mpa": 68900.0, "nu": 0.33, "yield_mpa": 276.0}
        valid_bc = {"fixed_face": "FACE_MIN_X"}

        bad_loads = [
            None,
            {},
            {"face": "FACE_MAX_X", "magnitude_n": 500.0},  # missing direction
            {"face": "FACE_MAX_X", "direction": "-Y"},  # missing magnitude
            {"magnitude_n": 500.0, "direction": "-Y"},  # missing face/location
            {"face": "", "magnitude_n": 500.0, "direction": "-Y"},  # empty face
            {"face": "FACE_MAX_X", "magnitude_n": 0.0, "direction": "-Y"},  # zero magnitude
            {"face": "FACE_MAX_X", "fx_n": 0.0, "fy_n": 0.0, "fz_n": 0.0},  # zero vector
            {"face": "FACE_MAX_X", "magnitude_n": 500.0, "direction": [0.0, 0.0, 0.0]},  # zero dir
        ]
        for bad_load in bad_loads:
            with self.subTest(load=bad_load):
                items = run_static_fea(
                    run_id="20261213_001_dummy",
                    material=valid_mat,
                    boundary_faces=valid_bc,
                    load=bad_load,
                    user_id=self.test_user,
                )
                self.assertEqual(len(items), 1)
                resp = json.loads(items[0].text)
                self.assertEqual(resp["status"], "ERROR")
                self.assertEqual(resp["error_code"], "MISSING_CONSTRAINTS")


if __name__ == "__main__":
    unittest.main()
