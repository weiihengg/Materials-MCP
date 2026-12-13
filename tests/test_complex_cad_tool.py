"""
TDD tests for Ticket 08: Expose `generate_complex_cad_model` MCP Tool,
Complexity Routing in Handshake Instructions, and Constraint Gate Enforcement.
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


class TestComplexCadTool(unittest.TestCase):
    def setUp(self):
        self.test_user = "test_user_complex_cad_08"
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

    def test_tool_is_registered_on_mcp_server(self):
        from src.server import mcp

        tool_names = set(mcp._tool_manager._tools.keys())
        self.assertIn("generate_complex_cad_model", tool_names)

    def test_handshake_instructions_explain_complexity_routing(self):
        from src.server import mcp

        text = mcp.instructions
        text_lower = text.lower()
        self.assertIn("generate_cad_model", text)
        self.assertIn("generate_complex_cad_model", text)
        self.assertIn("text-to-cad", text_lower)
        self.assertIn("10", text)
        self.assertTrue(
            "non-template" in text_lower or "multi-joint" in text_lower,
            "Instructions must mention non-Template or multi-joint routing criteria",
        )

    def test_rejects_missing_or_empty_object_name_without_orphan(self):
        from src.server import generate_complex_cad_model

        for bad_name in ("", "   ", "---", "../escape", "foo/bar"):
            with self.subTest(object_name=bad_name):
                items = generate_complex_cad_model(
                    object_name=bad_name,
                    description="12-part aluminum truss frame assembly with gusset plates",
                    constraints={"length_mm": 300.0, "width_mm": 120.0, "height_mm": 80.0},
                    part_count=12,
                    complexity_reason="12-part structural truss assembly",
                    user_id=self.test_user,
                )
                self.assertEqual(len(items), 1)
                payload = json.loads(items[0].text)
                self.assertEqual(payload["status"], "ERROR")
                self.assertEqual(payload["error_code"], "MISSING_CONSTRAINTS")
                self.assertIn("object_name", payload.get("missing_constraints", []))
                self._assert_no_run_packages()

    def test_rejects_vague_or_empty_description_without_orphan(self):
        from src.server import generate_complex_cad_model

        for bad_desc in ("", "   ", "tbd", "bracket", "unknown"):
            with self.subTest(description=bad_desc):
                items = generate_complex_cad_model(
                    object_name="Truss Frame",
                    description=bad_desc,
                    constraints={"length_mm": 300.0, "width_mm": 120.0, "height_mm": 80.0},
                    part_count=12,
                    complexity_reason="12-part structural truss assembly",
                    user_id=self.test_user,
                )
                self.assertEqual(len(items), 1)
                payload = json.loads(items[0].text)
                self.assertEqual(payload["status"], "ERROR")
                self.assertEqual(payload["error_code"], "MISSING_CONSTRAINTS")
                self.assertIn("description", payload.get("missing_constraints", []))
                self._assert_no_run_packages()

    def test_rejects_missing_or_incomplete_constraints_without_orphan(self):
        from src.server import generate_complex_cad_model

        bad_constraints = [
            None,
            {},
            {"length_mm": 300.0},
            {"length_mm": 300.0, "width_mm": 120.0},
            {"length_mm": 300.0, "width_mm": 120.0, "height_mm": -5.0},
            {"length_mm": "300mm", "width_mm": 120.0, "height_mm": 80.0},
        ]
        for bad in bad_constraints:
            with self.subTest(constraints=bad):
                items = generate_complex_cad_model(
                    object_name="Truss Frame",
                    description="12-part aluminum truss frame assembly with gusset plates",
                    constraints=bad,
                    part_count=12,
                    complexity_reason="12-part structural truss assembly",
                    user_id=self.test_user,
                )
                self.assertEqual(len(items), 1)
                payload = json.loads(items[0].text)
                self.assertEqual(payload["status"], "ERROR")
                self.assertEqual(payload["error_code"], "MISSING_CONSTRAINTS")
                self._assert_no_run_packages()

    def test_rejects_low_part_count_without_non_template_justification_or_missing_metadata(self):
        from src.server import generate_complex_cad_model

        cases = [
            {"part_count": None, "complexity_reason": "12-part assembly"},
            {"part_count": 0, "complexity_reason": "multi-joint assembly"},
            {"part_count": 12, "complexity_reason": ""},
            {"part_count": 5, "complexity_reason": "simple rectangular block"},
        ]
        for case in cases:
            with self.subTest(case=case):
                items = generate_complex_cad_model(
                    object_name="Truss Frame",
                    description="12-part aluminum truss frame assembly with gusset plates",
                    constraints={"length_mm": 300.0, "width_mm": 120.0, "height_mm": 80.0},
                    part_count=case["part_count"],
                    complexity_reason=case["complexity_reason"],
                    user_id=self.test_user,
                )
                self.assertEqual(len(items), 1)
                payload = json.loads(items[0].text)
                self.assertEqual(payload["status"], "ERROR")
                self.assertEqual(payload["error_code"], "MISSING_CONSTRAINTS")
                self._assert_no_run_packages()

    def test_positive_complex_request_routes_to_text_to_cad_and_returns_preview(self):
        from src.server import generate_complex_cad_model

        items = generate_complex_cad_model(
            object_name="Modular Truss Assembly",
            description="12-part modular aluminum truss assembly with gusseted end plates",
            constraints={"length_mm": 240.0, "width_mm": 80.0, "height_mm": 60.0},
            part_count=12,
            complexity_reason="12-part multi-joint truss assembly exceeding template scope",
            user_id=self.test_user,
        )
        self.assertEqual(len(items), 2)
        text_item, img_item = items[0], items[1]

        payload = json.loads(text_item.text)
        self.assertEqual(payload["status"], "SUCCESS")
        self.assertEqual(payload["backend"], "text-to-cad")
        self.assertEqual(payload["part_count"], 12)

        today = datetime.now().strftime("%Y%m%d")
        run_id = payload["run_id"]
        self.assertRegex(run_id, rf"^{today}_\d{{3}}_modular_truss_assembly$")

        run_dir = self.runs_dir / run_id
        self.assertTrue((run_dir / "model.py").exists())
        self.assertTrue((run_dir / "geometry.step").exists())
        self.assertTrue((run_dir / "metadata.json").exists())
        self.assertTrue((run_dir / "preview.png").exists())

        self.assertEqual(img_item.mime_type, "image/png")
        raw_png = base64.b64decode(img_item.data)
        self.assertTrue(raw_png.startswith(b"\x89PNG"))


if __name__ == "__main__":
    unittest.main()
