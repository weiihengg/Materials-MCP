"""
Tests for Ticket 16: Multi-Material CalculiX Deck, Per-Body Verdict & Rigid-Body Motion Guard.
"""

import asyncio
import json
import shutil
import unittest

from src.paths import ARTIFACTS_DIR, resolve_run_directory


_TOUCHING_STEEL_AL_SCRIPT = '''
import build123d as b3d

base = b3d.Pos(0, 0, 10) * b3d.Box(40, 40, 20)
post = b3d.Pos(0, 0, 35) * b3d.Box(12, 12, 30)
assembly = b3d.Compound(children=[base, post])
b3d.export_step(assembly, "geometry.step")
'''

_DISCONNECTED_FLOATING_SCRIPT = '''
import build123d as b3d

base = b3d.Pos(0, 0, 10) * b3d.Box(40, 40, 20)
floating = b3d.Pos(0, 0, 45) * b3d.Box(12, 12, 20)
assembly = b3d.Compound(children=[base, floating])
b3d.export_step(assembly, "geometry.step")
'''


class TestMultimaterialFeaGuard(unittest.TestCase):
    def setUp(self):
        self._test_user = "test_multimaterial_fea"

    def tearDown(self):
        user_dir = ARTIFACTS_DIR / "users" / self._test_user
        if user_dir.exists():
            shutil.rmtree(user_dir, ignore_errors=True)
        users_root = ARTIFACTS_DIR / "users"
        if users_root.exists() and not any(users_root.iterdir()):
            users_root.rmdir()

    def _extract_json(self, res) -> dict:
        items = res.content if hasattr(res, "content") else (res[0] if isinstance(res, tuple) else res)
        return json.loads(items[0].text)

    def test_two_body_multimaterial_fea_reports_per_body_safety_factors(self):
        from src.server import mcp

        cad_payload = self._extract_json(
            asyncio.run(
                mcp.call_tool(
                    "generate_complex_cad_model",
                    {
                        "object_name": "SteelBaseAluminumPost",
                        "description": "Multi-joint steel base and aluminum post assembly",
                        "constraints": {"length_mm": 40.0, "width_mm": 40.0, "height_mm": 50.0},
                        "part_count": 2,
                        "complexity_reason": "multi-joint assembly",
                        "cad_script": _TOUCHING_STEEL_AL_SCRIPT,
                        "joining_mode": "conformal",
                        "user_id": self._test_user,
                    },
                )
            )
        )
        self.assertEqual(cad_payload["status"], "SUCCESS")
        run_id = cad_payload["run_id"]

        fea_payload = self._extract_json(
            asyncio.run(
                mcp.call_tool(
                    "run_static_fea",
                    {
                        "run_id": run_id,
                        "material": {
                            "BODY_1": "structural_steel",
                            "BODY_2": "aluminum_6061_t6",
                        },
                        "boundary_faces": "BODY_1:FACE_MIN_Z",
                        "load": {"face": "BODY_2:FACE_MAX_Z", "magnitude": 1500.0, "direction": "-Z"},
                        "mesh_size_mm": 5.0,
                        "user_id": self._test_user,
                    },
                )
            )
        )
        self.assertEqual(fea_payload["status"], "SUCCESS")
        results = fea_payload["results"]
        self.assertIn("by_body", results)
        self.assertEqual(set(results["by_body"].keys()), {"BODY_1", "BODY_2"})
        self.assertEqual(results["by_body"]["BODY_1"]["yield_mpa"], 250.0)
        self.assertEqual(results["by_body"]["BODY_2"]["yield_mpa"], 276.0)
        min_body_sf = min(b["safety_factor"] for b in results["by_body"].values())
        self.assertAlmostEqual(results["safety_factor"], min_body_sf, places=2)

        run_dir = resolve_run_directory(run_id=run_id, user_id=self._test_user)
        inp_text = (run_dir / "simulation.inp").read_text(encoding="utf-8")
        self.assertIn("ELSET=ELSET_BODY_1", inp_text)
        self.assertIn("ELSET=ELSET_BODY_2", inp_text)
        self.assertIn("*MATERIAL, NAME=MAT_BODY_1", inp_text)
        self.assertIn("*MATERIAL, NAME=MAT_BODY_2", inp_text)
        self.assertIn("*ELSET, ELSET=Eall", inp_text)

    def test_disconnected_floating_body_triggers_rigid_body_motion_error(self):
        from src.server import mcp

        cad_payload = self._extract_json(
            asyncio.run(
                mcp.call_tool(
                    "generate_complex_cad_model",
                    {
                        "object_name": "DisconnectedFloating",
                        "description": "Multi-joint disconnected test assembly",
                        "constraints": {"length_mm": 40.0, "width_mm": 40.0, "height_mm": 55.0},
                        "part_count": 2,
                        "complexity_reason": "multi-joint assembly",
                        "cad_script": _DISCONNECTED_FLOATING_SCRIPT,
                        "joining_mode": "conformal",
                        "user_id": self._test_user,
                    },
                )
            )
        )
        self.assertEqual(cad_payload["status"], "SUCCESS")

        fea_payload = self._extract_json(
            asyncio.run(
                mcp.call_tool(
                    "run_static_fea",
                    {
                        "run_id": cad_payload["run_id"],
                        "material": "structural_steel",
                        "boundary_faces": "BODY_1:FACE_MIN_Z",
                        "load": {"face": "BODY_2:FACE_MAX_Z", "magnitude": 500.0, "direction": "-Z"},
                        "mesh_size_mm": 5.0,
                        "user_id": self._test_user,
                    },
                )
            )
        )
        self.assertEqual(fea_payload["status"], "ERROR")
        self.assertIn(fea_payload["error_code"], ("RIGID_BODY_MOTION", "SOLVER_DIVERGENCE"))


if __name__ == "__main__":
    unittest.main()
