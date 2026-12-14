"""
Tests for Ticket 15: Conformal Multi-Body Gmsh Meshing & Body-Scoped Node Sets.
"""

import shutil
import unittest
from pathlib import Path

from src.cad.text_to_cad import generate_text_to_cad_model
from src.meshing.mesher import mesh_step_file
from src.paths import ARTIFACTS_DIR, resolve_run_directory


_TOUCHING_TWO_BODY_SCRIPT = '''
import build123d as b3d

base = b3d.Pos(0, 0, 10) * b3d.Box(40, 40, 20)
post = b3d.Pos(0, 0, 35) * b3d.Box(10, 10, 30)
assembly = b3d.Compound(children=[base, post])
b3d.export_step(assembly, "geometry.step")
'''

_TWO_LEGS_SCRIPT = '''
import build123d as b3d

leg1 = b3d.Pos(-15, 0, 15) * b3d.Box(10, 10, 30)
leg2 = b3d.Pos(15, 0, 15) * b3d.Box(10, 10, 30)
assembly = b3d.Compound(children=[leg1, leg2])
b3d.export_step(assembly, "geometry.step")
'''


class TestConformalMeshing(unittest.TestCase):
    def setUp(self):
        self._test_user = "test_conformal_meshing"

    def tearDown(self):
        user_dir = ARTIFACTS_DIR / "users" / self._test_user
        if user_dir.exists():
            shutil.rmtree(user_dir, ignore_errors=True)
        users_root = ARTIFACTS_DIR / "users"
        if users_root.exists() and not any(users_root.iterdir()):
            users_root.rmdir()

    def test_touching_two_body_conformal_mesh_shares_interface_nodes(self):
        meta = generate_text_to_cad_model(
            object_name="TouchingTwoBody",
            cad_script=_TOUCHING_TWO_BODY_SCRIPT,
            joining_mode="conformal",
            user_id=self._test_user,
            render_preview=False,
        )
        run_dir = resolve_run_directory(run_id=meta["run_id"], user_id=self._test_user)
        mesh_data = mesh_step_file(
            step_path=run_dir / "geometry.step",
            mesh_path=run_dir / "mesh.msh",
            metadata=meta,
            fixed_face="BODY_1:FACE_MIN_Z",
            load_face="BODY_2:FACE_MAX_Z",
            mesh_size_mm=5.0,
            element_order=2,
        )
        self.assertEqual(mesh_data["element_type"], "C3D10")
        elems_by_body = mesh_data["elements_by_body"]
        self.assertEqual(set(elems_by_body.keys()), {"BODY_1", "BODY_2"})
        self.assertEqual(
            len(elems_by_body["BODY_1"]) + len(elems_by_body["BODY_2"]),
            len(mesh_data["elements"]),
        )

        b1_nodes = {n for eid in elems_by_body["BODY_1"] for n in mesh_data["elements"][eid]}
        b2_nodes = {n for eid in elems_by_body["BODY_2"] for n in mesh_data["elements"][eid]}
        shared_nodes = b1_nodes & b2_nodes
        self.assertGreater(len(shared_nodes), 0, "Conformal interface must share nodes between BODY_1 and BODY_2")

        # Body-scoped fixed/load node sets must stay inside their respective body's nodes
        self.assertTrue(set(mesh_data["fixed_nodes"]).issubset(b1_nodes))
        self.assertTrue(set(mesh_data["loaded_nodes"]).issubset(b2_nodes))

    def test_multi_fixed_faces_and_body_scoped_filtering(self):
        meta = generate_text_to_cad_model(
            object_name="TwoLegs",
            cad_script=_TWO_LEGS_SCRIPT,
            joining_mode="conformal",
            user_id=self._test_user,
            render_preview=False,
        )
        run_dir = resolve_run_directory(run_id=meta["run_id"], user_id=self._test_user)
        mesh_data = mesh_step_file(
            step_path=run_dir / "geometry.step",
            mesh_path=run_dir / "mesh.msh",
            metadata=meta,
            fixed_face=["BODY_1:FACE_MIN_Z", "BODY_2:FACE_MIN_Z"],
            load_face=["BODY_1:FACE_MAX_Z", "BODY_2:FACE_MAX_Z"],
            mesh_size_mm=5.0,
            element_order=1,
        )
        b1_nodes = {n for eid in mesh_data["elements_by_body"]["BODY_1"] for n in mesh_data["elements"][eid]}
        b2_nodes = {n for eid in mesh_data["elements_by_body"]["BODY_2"] for n in mesh_data["elements"][eid]}

        # Both bodies' bottom faces are fixed, and load nodes per face stay isolated to each body
        self.assertTrue(any(n in b1_nodes for n in mesh_data["fixed_nodes"]))
        self.assertTrue(any(n in b2_nodes for n in mesh_data["fixed_nodes"]))
        self.assertTrue(set(mesh_data["loaded_nodes_by_face"]["BODY_1:FACE_MAX_Z"]).issubset(b1_nodes))
        self.assertFalse(set(mesh_data["loaded_nodes_by_face"]["BODY_1:FACE_MAX_Z"]) & b2_nodes)
        self.assertTrue(set(mesh_data["loaded_nodes_by_face"]["BODY_2:FACE_MAX_Z"]).issubset(b2_nodes))


if __name__ == "__main__":
    unittest.main()
