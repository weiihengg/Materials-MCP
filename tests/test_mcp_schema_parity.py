"""
Tests for Ticket 12: MCP Schema-to-Validator Parity & NaN Mesh Size Guard.
"""

import asyncio
import json
import shutil
import unittest
from pathlib import Path

from src.paths import ARTIFACTS_DIR, resolve_run_directory


class TestMcpSchemaParity(unittest.TestCase):
    def setUp(self):
        self._created_runs: list[tuple[str, str]] = []
        self._test_user = "test_schema_parity"

    def tearDown(self):
        for user_id, run_id in self._created_runs:
            try:
                run_dir = resolve_run_directory(run_id=run_id, user_id=user_id)
                shutil.rmtree(run_dir, ignore_errors=True)
            except Exception:
                pass
        user_dir = ARTIFACTS_DIR / "users" / self._test_user
        if user_dir.exists():
            shutil.rmtree(user_dir, ignore_errors=True)
        users_root = ARTIFACTS_DIR / "users"
        if users_root.exists() and not any(users_root.iterdir()):
            users_root.rmdir()

    def _extract_json(self, result) -> dict:
        items = result.content if hasattr(result, "content") else (result[0] if isinstance(result, tuple) else result)
        return json.loads(items[0].text)

    def test_list_tools_exposes_required_and_typed_nested_schemas(self):
        from src.server import mcp

        tools = {t.name: t.input_schema for t in asyncio.run(mcp.list_tools())}
        self.assertEqual(
            set(tools.keys()),
            {"generate_cad_model", "generate_complex_cad_model", "run_static_fea"},
        )

        # Top-level required fields declared on all 3 tools
        self.assertIn("object_name", tools["generate_cad_model"].get("required", []))
        self.assertEqual(
            set(tools["generate_complex_cad_model"].get("required", [])),
            {"object_name", "description", "constraints"},
        )
        self.assertEqual(
            set(tools["run_static_fea"].get("required", [])),
            {"run_id", "material", "boundary_faces", "load"},
        )

        # Flat parameter fields exposed on generate_cad_model
        cad_props = tools["generate_cad_model"]["properties"]
        for dim in ("length_mm", "width_mm", "height_mm", "parameters"):
            self.assertIn(dim, cad_props)

        # Typed inner properties exposed via $defs
        cad_defs = tools["generate_cad_model"].get("$defs", {})
        self.assertIn("CadParametersInput", cad_defs)
        self.assertIn("length_mm", cad_defs["CadParametersInput"]["properties"])

        complex_defs = tools["generate_complex_cad_model"].get("$defs", {})
        self.assertIn("ComplexConstraintsInput", complex_defs)
        self.assertIn("length_mm", complex_defs["ComplexConstraintsInput"]["properties"])

        fea_defs = tools["run_static_fea"].get("$defs", {})
        self.assertIn("MaterialInput", fea_defs)
        for field in ("e_mpa", "nu", "yield_mpa"):
            self.assertIn(field, fea_defs["MaterialInput"]["properties"])

        self.assertIn("LoadInput", fea_defs)
        for field in ("face", "magnitude", "direction"):
            self.assertIn(field, fea_defs["LoadInput"]["properties"])

        self.assertIn("BoundaryFacesInput", fea_defs)
        self.assertIn("fixed_face", fea_defs["BoundaryFacesInput"]["properties"])

        # boundary_faces allows plain string at schema level
        bf_anyof = tools["run_static_fea"]["properties"]["boundary_faces"]["anyOf"]
        self.assertTrue(any(opt.get("type") == "string" for opt in bf_anyof))

    def test_generate_cad_model_flat_and_nested_via_call_tool(self):
        from src.server import mcp

        # Flat parameters
        flat_res = asyncio.run(
            mcp.call_tool(
                "generate_cad_model",
                {
                    "object_name": "FlatBeam",
                    "template": "beam_rectangular",
                    "length_mm": 100.0,
                    "width_mm": 20.0,
                    "height_mm": 10.0,
                    "user_id": self._test_user,
                },
            )
        )
        flat_payload = self._extract_json(flat_res)
        self.assertEqual(flat_payload["status"], "SUCCESS")
        self._created_runs.append((self._test_user, flat_payload["run_id"]))

        # Nested parameters
        nested_res = asyncio.run(
            mcp.call_tool(
                "generate_cad_model",
                {
                    "object_name": "NestedBeam",
                    "template": "beam_rectangular",
                    "parameters": {"length_mm": 100.0, "width_mm": 20.0, "height_mm": 10.0},
                    "user_id": self._test_user,
                },
            )
        )
        nested_payload = self._extract_json(nested_res)
        self.assertEqual(nested_payload["status"], "SUCCESS")
        self._created_runs.append((self._test_user, nested_payload["run_id"]))

    def test_run_static_fea_accepts_string_boundary_faces_and_rejects_nan_mesh_size(self):
        from src.server import mcp

        cad_res = asyncio.run(
            mcp.call_tool(
                "generate_cad_model",
                {
                    "object_name": "SchemaBeam",
                    "length_mm": 80.0,
                    "width_mm": 15.0,
                    "height_mm": 10.0,
                    "user_id": self._test_user,
                },
            )
        )
        cad_payload = self._extract_json(cad_res)
        run_id = cad_payload["run_id"]
        self._created_runs.append((self._test_user, run_id))

        # Plain string boundary_faces accepted at MCP call_tool boundary
        fea_res = asyncio.run(
            mcp.call_tool(
                "run_static_fea",
                {
                    "run_id": run_id,
                    "material": "structural_steel",
                    "boundary_faces": "FACE_MIN_X",
                    "load": {"face": "FACE_MAX_X", "magnitude": 100.0, "direction": "-Z"},
                    "mesh_size_mm": 5.0,
                    "user_id": self._test_user,
                },
            )
        )
        fea_payload = self._extract_json(fea_res)
        self.assertEqual(fea_payload["status"], "SUCCESS")

        # NaN / Inf / non-positive mesh_size_mm returns VALIDATION_ERROR cleanly
        for bad_mesh in (float("nan"), float("inf"), 0.0, -2.0):
            err_res = asyncio.run(
                mcp.call_tool(
                    "run_static_fea",
                    {
                        "run_id": run_id,
                        "material": "structural_steel",
                        "boundary_faces": "FACE_MIN_X",
                        "load": {"face": "FACE_MAX_X", "magnitude": 100.0, "direction": "-Z"},
                        "mesh_size_mm": bad_mesh,
                        "user_id": self._test_user,
                    },
                )
            )
            err_payload = self._extract_json(err_res)
            self.assertEqual(err_payload["status"], "ERROR")
            self.assertEqual(err_payload["error_code"], "VALIDATION_ERROR")


if __name__ == "__main__":
    unittest.main()
