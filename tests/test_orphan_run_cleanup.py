"""
Tests for Ticket 13: Orphan Run Directory Cleanup on generate_complex_cad_model failure.
"""

import asyncio
import json
import shutil
import unittest
from unittest.mock import patch

from src.paths import ARTIFACTS_DIR, resolve_run_directory


class TestOrphanRunDirectoryCleanup(unittest.TestCase):
    def setUp(self):
        self._test_user = "test_orphan_cleanup"
        self._runs_root = ARTIFACTS_DIR / "users" / self._test_user / "runs"

    def tearDown(self):
        user_dir = ARTIFACTS_DIR / "users" / self._test_user
        if user_dir.exists():
            shutil.rmtree(user_dir, ignore_errors=True)
        users_root = ARTIFACTS_DIR / "users"
        if users_root.exists() and not any(users_root.iterdir()):
            users_root.rmdir()

    def _existing_runs(self) -> list[str]:
        if not self._runs_root.exists():
            return []
        return [p.name for p in self._runs_root.iterdir() if p.is_dir()]

    def _call_complex(self, cad_script: str | None) -> dict:
        from src.server import mcp

        res = asyncio.run(
            mcp.call_tool(
                "generate_complex_cad_model",
                {
                    "object_name": "OrphanTestPart",
                    "description": "Custom multi-joint bracket assembly",
                    "constraints": {"length_mm": 60.0, "width_mm": 30.0, "height_mm": 20.0},
                    "part_count": 12,
                    "complexity_reason": "multi-joint assembly",
                    "cad_script": cad_script,
                    "user_id": self._test_user,
                },
            )
        )
        items = res.content if hasattr(res, "content") else (res[0] if isinstance(res, tuple) else res)
        return json.loads(items[0].text)

    def test_syntax_error_leaves_zero_orphan_dirs(self):
        payload = self._call_complex("def broken(:\n  pass\n")
        self.assertEqual(payload["status"], "ERROR")
        self.assertEqual(payload["error_code"], "TEXT_TO_CAD_ERROR")
        self.assertEqual(self._existing_runs(), [])

    def test_nonzero_exit_leaves_zero_orphan_dirs(self):
        payload = self._call_complex("import sys\nsys.exit(2)\n")
        self.assertEqual(payload["status"], "ERROR")
        self.assertEqual(payload["error_code"], "TEXT_TO_CAD_ERROR")
        self.assertEqual(self._existing_runs(), [])

    def test_missing_step_file_leaves_zero_orphan_dirs(self):
        payload = self._call_complex("print('did not write geometry.step')\n")
        self.assertEqual(payload["status"], "ERROR")
        self.assertEqual(payload["error_code"], "TEXT_TO_CAD_ERROR")
        self.assertEqual(self._existing_runs(), [])

    def test_preview_failure_cleans_up_created_run_dir(self):
        with patch("src.cad.text_to_cad.render_step_preview", return_value=False):
            payload = self._call_complex(None)
        self.assertEqual(payload["status"], "ERROR")
        self.assertEqual(payload["error_code"], "TEXT_TO_CAD_ERROR")
        self.assertEqual(self._existing_runs(), [])

    def test_valid_run_persists_run_package(self):
        payload = self._call_complex(None)
        self.assertEqual(payload["status"], "SUCCESS")
        run_id = payload["run_id"]
        self.assertIn(run_id, self._existing_runs())
        run_dir = resolve_run_directory(run_id=run_id, user_id=self._test_user)
        self.assertTrue((run_dir / "geometry.step").exists())
        self.assertTrue((run_dir / "preview.png").exists())


if __name__ == "__main__":
    unittest.main()
