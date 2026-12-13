"""
TDD integration & unit tests for Ticket 01 (Run isolation + CAD) and Ticket 02 (Static FEA pipeline).
Tests public seams: src.paths, src.cad, and the FEA pipeline.
"""

import json
import shutil
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.paths import ARTIFACTS_DIR, get_run_directory, resolve_run_directory


class TestTicket01RunIsolationAndCad(unittest.TestCase):
    def setUp(self):
        self.test_user = "test_user_tdd_01"
        self.user_root = ARTIFACTS_DIR / "users" / self.test_user
        if self.user_root.exists():
            shutil.rmtree(self.user_root)

    def tearDown(self):
        if self.user_root.exists():
            shutil.rmtree(self.user_root)
        users_dir = ARTIFACTS_DIR / "users"
        if users_dir.exists() and not any(users_dir.iterdir()):
            users_dir.rmdir()

    def test_01_user_scoped_run_directory_and_resolve(self):
        run_dir = get_run_directory(run_id="run_tdd_001", update_latest=False, user_id=self.test_user)
        self.assertTrue(run_dir.exists())
        self.assertEqual(run_dir, self.user_root / "runs" / "run_tdd_001")

        resolved = resolve_run_directory(run_id="run_tdd_001", user_id=self.test_user)
        self.assertEqual(resolved, run_dir.resolve())

    def test_02_resolve_rejects_path_traversal(self):
        with self.assertRaises(ValueError):
            resolve_run_directory(run_id="../escape", user_id=self.test_user)

        with self.assertRaises(ValueError):
            resolve_run_directory(run_id="run_tdd_001", user_id="../evil")

    def test_03_generate_rectangular_beam_writes_script_step_and_metadata(self):
        from src.cad import generate_rectangular_beam

        run_dir = get_run_directory(run_id="run_tdd_cad", update_latest=False, user_id=self.test_user)
        meta = generate_rectangular_beam(run_dir, length_mm=200.0, width_mm=25.0, height_mm=15.0)

        self.assertTrue((run_dir / "model.py").exists())
        self.assertTrue((run_dir / "geometry.step").exists())
        self.assertTrue((run_dir / "metadata.json").exists())

        disk_meta = json.loads((run_dir / "metadata.json").read_text())
        self.assertEqual(meta["bounding_box_mm"], {"x": 200.0, "y": 25.0, "z": 15.0})
        self.assertAlmostEqual(disk_meta["volume_mm3"], 75000.0, places=1)

        face_ids = {f["face_id"] for f in disk_meta["semantic_faces"]}
        self.assertEqual(
            face_ids,
            {"FACE_MIN_X", "FACE_MAX_X", "FACE_MIN_Y", "FACE_MAX_Y", "FACE_MIN_Z", "FACE_MAX_Z"},
        )


class TestTicket02StaticFeaPipeline(unittest.TestCase):
    def setUp(self):
        self.test_user = "test_user_tdd_02"
        self.user_root = ARTIFACTS_DIR / "users" / self.test_user
        if self.user_root.exists():
            shutil.rmtree(self.user_root)

    def tearDown(self):
        if self.user_root.exists():
            shutil.rmtree(self.user_root)
        users_dir = ARTIFACTS_DIR / "users"
        if users_dir.exists() and not any(users_dir.iterdir()):
            users_dir.rmdir()

    def test_01_cantilever_beam_static_fea_produces_valid_verdict(self):
        from src.cad import generate_rectangular_beam
        from src.meshing import mesh_step_file
        from src.deck import write_calculix_deck
        from src.solver import run_ccx
        from src.results import parse_dat_results

        run_dir = get_run_directory(run_id="run_tdd_fea", update_latest=False, user_id=self.test_user)
        metadata = generate_rectangular_beam(run_dir, length_mm=200.0, width_mm=25.0, height_mm=15.0)

        mesh_data = mesh_step_file(
            step_path=run_dir / "geometry.step",
            mesh_path=run_dir / "mesh.msh",
            metadata=metadata,
            fixed_face="FACE_MIN_X",
            load_face="FACE_MAX_X",
            mesh_size_mm=5.0,
        )
        self.assertGreater(len(mesh_data["fixed_nodes"]), 0)
        self.assertGreater(len(mesh_data["loaded_nodes"]), 0)

        inp_path = write_calculix_deck(
            inp_path=run_dir / "simulation.inp",
            mesh_data=mesh_data,
            material={"e_mpa": 68900.0, "nu": 0.33, "yield_mpa": 276.0},
            load_vector=(0.0, -500.0, 0.0),
        )
        dat_path = run_ccx(inp_path=inp_path, timeout_sec=60)
        results = parse_dat_results(dat_path=dat_path, yield_mpa=276.0)

        self.assertTrue((run_dir / "mesh.msh").exists())
        self.assertTrue((run_dir / "simulation.inp").exists())
        self.assertTrue((run_dir / "simulation.dat").exists())
        self.assertGreater(results["max_displacement_mm"], 0.1)
        self.assertGreater(results["max_von_mises_mpa"], 10.0)
        self.assertGreater(results["safety_factor"], 0.5)
        self.assertIn(results["verdict"], {"PASS", "FAIL"})

    def test_02_invalid_semantic_face_raises_value_error(self):
        from src.cad import generate_rectangular_beam
        from src.meshing import mesh_step_file

        run_dir = get_run_directory(run_id="run_tdd_badface", update_latest=False, user_id=self.test_user)
        metadata = generate_rectangular_beam(run_dir, length_mm=100.0, width_mm=20.0, height_mm=10.0)

        with self.assertRaises(ValueError):
            mesh_step_file(
                step_path=run_dir / "geometry.step",
                mesh_path=run_dir / "mesh.msh",
                metadata=metadata,
                fixed_face="FACE_DOES_NOT_EXIST",
                load_face="FACE_MAX_X",
                mesh_size_mm=5.0,
            )


if __name__ == "__main__":
    unittest.main()
