"""
Tests for Ticket 14: Per-Body Metadata, Scoped Faces & joining_mode in generate_complex_cad_model.
"""

import asyncio
import json
import shutil
import unittest

from src.paths import ARTIFACTS_DIR, resolve_run_directory


_TWO_BODY_SCRIPT = '''
import build123d as b3d

base = b3d.Pos(0, 0, 10) * b3d.Box(40, 40, 20)
post = b3d.Pos(0, 0, 35) * b3d.Box(10, 10, 30)
assembly = b3d.Compound(children=[base, post])
b3d.export_step(assembly, "geometry.step")
'''


class TestMultibodyMetadata(unittest.TestCase):
    def setUp(self):
        self._test_user = "test_multibody_metadata"
        self._created_runs: list[str] = []

    def tearDown(self):
        user_dir = ARTIFACTS_DIR / "users" / self._test_user
        if user_dir.exists():
            shutil.rmtree(user_dir, ignore_errors=True)
        users_root = ARTIFACTS_DIR / "users"
        if users_root.exists() and not any(users_root.iterdir()):
            users_root.rmdir()

    def _call_complex(self, **kwargs) -> dict:
        from src.server import mcp

        args = {
            "object_name": "TwoBodyPost",
            "description": "Multi-joint base and vertical post assembly",
            "constraints": {"length_mm": 40.0, "width_mm": 40.0, "height_mm": 50.0},
            "part_count": 2,
            "complexity_reason": "multi-joint assembly",
            "cad_script": _TWO_BODY_SCRIPT,
            "user_id": self._test_user,
        }
        args.update(kwargs)
        res = asyncio.run(mcp.call_tool("generate_complex_cad_model", args))
        items = res.content if hasattr(res, "content") else (res[0] if isinstance(res, tuple) else res)
        return json.loads(items[0].text)

    def test_conformal_mode_preserves_bodies_and_scoped_faces(self):
        payload = self._call_complex(joining_mode="conformal")
        self.assertEqual(payload["status"], "SUCCESS")
        self.assertEqual(payload["joining_mode"], "conformal")
        self.assertEqual(payload["detected_solid_count"], 2)
        self.assertEqual(len(payload["bodies"]), 2)
        self.assertEqual([b["body_id"] for b in payload["bodies"]], ["BODY_1", "BODY_2"])

        face_ids = {f["face_id"] for f in payload["semantic_faces"]}
        for prefix in ("", "BODY_1:", "BODY_2:"):
            for face in ("FACE_MIN_X", "FACE_MAX_X", "FACE_MIN_Y", "FACE_MAX_Y", "FACE_MIN_Z", "FACE_MAX_Z"):
                self.assertIn(f"{prefix}{face}", face_ids)

        run_dir = resolve_run_directory(run_id=payload["run_id"], user_id=self._test_user)
        meta = json.loads((run_dir / "metadata.json").read_text(encoding="utf-8"))
        self.assertEqual(meta["joining_mode"], "conformal")
        self.assertEqual(len(meta["bodies"]), 2)

    def test_fuse_mode_unions_solids_to_single_body(self):
        payload = self._call_complex(joining_mode="fuse")
        self.assertEqual(payload["status"], "SUCCESS")
        self.assertEqual(payload["joining_mode"], "fuse")
        self.assertEqual(payload["detected_solid_count"], 1)
        self.assertEqual(len(payload["bodies"]), 1)
        self.assertEqual(payload["bodies"][0]["body_id"], "BODY_1")

    def test_invalid_joining_mode_returns_validation_error(self):
        payload = self._call_complex(joining_mode="weld_invalid")
        self.assertEqual(payload["status"], "ERROR")
        self.assertEqual(payload["error_code"], "VALIDATION_ERROR")

    def test_handshake_instructions_mention_multibody_guidance(self):
        from src.server import HANDSHAKE_INSTRUCTIONS

        self.assertIn("joining_mode", HANDSHAKE_INSTRUCTIONS)
        self.assertIn("BODY_X:FACE_*", HANDSHAKE_INSTRUCTIONS)
        self.assertIn("BODY_1", HANDSHAKE_INSTRUCTIONS)


if __name__ == "__main__":
    unittest.main()
