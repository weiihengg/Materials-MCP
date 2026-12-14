"""
Ticket 17: Multi-Persona E2E MCP QA Gate for Intent 003.

Covers:
1. Strict Schema Client (list_tools schema parity, flat generate_cad_model, str boundary_faces)
2. Multi-Body Structural Engineer (5-body 4-legged table + 2-body multi-material over HTTP /mcp)
3. Hostile / Edge-Case Client (NaN mesh_size_mm, orphan run cleanup, disconnected rigid-body guard)
"""

import asyncio
import json
import shutil
import socket
import threading
import time
import unittest

import uvicorn
from mcp.client.session import ClientSession
from mcp.client.streamable_http import streamable_http_client

from src.paths import ARTIFACTS_DIR


_FOUR_LEGGED_TABLE_SCRIPT = '''
import build123d as b3d

leg1 = b3d.Pos(-35, -25, 15) * b3d.Box(8, 8, 30)
leg2 = b3d.Pos(35, -25, 15) * b3d.Box(8, 8, 30)
leg3 = b3d.Pos(-35, 25, 15) * b3d.Box(8, 8, 30)
leg4 = b3d.Pos(35, 25, 15) * b3d.Box(8, 8, 30)
top = b3d.Pos(0, 0, 34) * b3d.Box(80, 60, 8)
assembly = b3d.Compound(children=[leg1, leg2, leg3, leg4, top])
b3d.export_step(assembly, "geometry.step")
'''

_TWO_BODY_STEEL_AL_SCRIPT = '''
import build123d as b3d

base = b3d.Pos(0, 0, 10) * b3d.Box(40, 40, 20)
post = b3d.Pos(0, 0, 35) * b3d.Box(12, 12, 30)
assembly = b3d.Compound(children=[base, post])
b3d.export_step(assembly, "geometry.step")
'''

_DISCONNECTED_SCRIPT = '''
import build123d as b3d

base = b3d.Pos(0, 0, 10) * b3d.Box(40, 40, 20)
floating = b3d.Pos(0, 0, 45) * b3d.Box(12, 12, 20)
assembly = b3d.Compound(children=[base, floating])
b3d.export_step(assembly, "geometry.step")
'''


class TestIntent003MultiPersonaQaGate(unittest.TestCase):
    def setUp(self):
        self._test_user = "test_intent003_qa_gate"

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

    def test_01_multi_body_engineer_four_legged_table_e2e(self):
        from src.server import mcp

        cad_res = asyncio.run(
            mcp.call_tool(
                "generate_complex_cad_model",
                {
                    "object_name": "FourLeggedTable",
                    "description": "5-body four-legged table assembly with tabletop",
                    "constraints": {"length_mm": 80.0, "width_mm": 60.0, "height_mm": 38.0},
                    "part_count": 5,
                    "complexity_reason": "multi-joint assembly",
                    "cad_script": _FOUR_LEGGED_TABLE_SCRIPT,
                    "joining_mode": "conformal",
                    "user_id": self._test_user,
                },
            )
        )
        cad_items = cad_res.content if hasattr(cad_res, "content") else cad_res
        self.assertGreaterEqual(len(cad_items), 2, "Expected inline ImageContent preview.png")
        cad_payload = json.loads(cad_items[0].text)
        self.assertEqual(cad_payload["status"], "SUCCESS")
        self.assertEqual(cad_payload["detected_solid_count"], 5)
        self.assertEqual(len(cad_payload["bodies"]), 5)

        fea_res = asyncio.run(
            mcp.call_tool(
                "run_static_fea",
                {
                    "run_id": cad_payload["run_id"],
                    "material": "structural_steel",
                    "boundary_faces": [
                        "BODY_1:FACE_MIN_Z",
                        "BODY_2:FACE_MIN_Z",
                        "BODY_3:FACE_MIN_Z",
                        "BODY_4:FACE_MIN_Z",
                    ],
                    "load": {"face": "BODY_5:FACE_MAX_Z", "magnitude": 1000.0, "direction": "-Z"},
                    "mesh_size_mm": 6.0,
                    "user_id": self._test_user,
                },
            )
        )
        fea_items = fea_res.content if hasattr(fea_res, "content") else fea_res
        self.assertGreaterEqual(len(fea_items), 2, "Expected inline ImageContent fea_result.png")
        fea_payload = json.loads(fea_items[0].text)
        self.assertEqual(fea_payload["status"], "SUCCESS")
        results = fea_payload["results"]
        self.assertIn(results["verdict"], {"PASS", "FAIL"})
        self.assertLess(results["max_displacement_mm"], 5.0)
        self.assertIn("by_body", results)
        self.assertEqual(len(results["by_body"]), 5)

    def test_02_strict_schema_and_multimaterial_over_http_mcp(self):
        from src.server import mcp

        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]

        config = uvicorn.Config(mcp.streamable_http_app(), host="127.0.0.1", port=port, log_level="warning")
        server = uvicorn.Server(config)
        thread = threading.Thread(target=server.run, daemon=True)
        thread.start()

        deadline = time.time() + 10.0
        while not server.started and time.time() < deadline:
            time.sleep(0.05)
        self.assertTrue(server.started, "Uvicorn MCP server failed to start in time")

        async def _run_http_qa():
            async with streamable_http_client(f"http://127.0.0.1:{port}/mcp") as (read, write):
                async with ClientSession(read, write) as session:
                    await session.initialize()
                    tools_resp = await session.list_tools()
                    tools = {t.name: t.input_schema for t in tools_resp.tools}
                    self.assertEqual(
                        set(tools.keys()),
                        {"generate_cad_model", "generate_complex_cad_model", "run_static_fea"},
                    )
                    for tname in tools:
                        self.assertTrue(tools[tname].get("required"))

                    # Strict Schema Client: flat generate_cad_model + string boundary_faces
                    flat_cad = await session.call_tool(
                        "generate_cad_model",
                        {
                            "object_name": "HttpFlatBeam",
                            "length_mm": 80.0,
                            "width_mm": 15.0,
                            "height_mm": 10.0,
                            "user_id": self._test_user,
                        },
                    )
                    flat_payload = json.loads(flat_cad.content[0].text)
                    self.assertEqual(flat_payload["status"], "SUCCESS")

                    flat_fea = await session.call_tool(
                        "run_static_fea",
                        {
                            "run_id": flat_payload["run_id"],
                            "material": "structural_steel",
                            "boundary_faces": "FACE_MIN_X",
                            "load": {"face": "FACE_MAX_X", "magnitude": 100.0, "direction": "-Z"},
                            "mesh_size_mm": 5.0,
                            "user_id": self._test_user,
                        },
                    )
                    flat_fea_payload = json.loads(flat_fea.content[0].text)
                    self.assertEqual(flat_fea_payload["status"], "SUCCESS")

                    # Multi-Material Engineer over HTTP /mcp
                    mm_cad = await session.call_tool(
                        "generate_complex_cad_model",
                        {
                            "object_name": "HttpSteelAlPost",
                            "description": "Multi-joint steel base and aluminum post",
                            "constraints": {"length_mm": 40.0, "width_mm": 40.0, "height_mm": 50.0},
                            "part_count": 2,
                            "complexity_reason": "multi-joint assembly",
                            "cad_script": _TWO_BODY_STEEL_AL_SCRIPT,
                            "joining_mode": "conformal",
                            "user_id": self._test_user,
                        },
                    )
                    mm_cad_payload = json.loads(mm_cad.content[0].text)
                    self.assertEqual(mm_cad_payload["status"], "SUCCESS")

                    mm_fea = await session.call_tool(
                        "run_static_fea",
                        {
                            "run_id": mm_cad_payload["run_id"],
                            "material": {"BODY_1": "structural_steel", "BODY_2": "aluminum_6061_t6"},
                            "boundary_faces": "BODY_1:FACE_MIN_Z",
                            "load": {"face": "BODY_2:FACE_MAX_Z", "magnitude": 1500.0, "direction": "-Z"},
                            "mesh_size_mm": 5.0,
                            "user_id": self._test_user,
                        },
                    )
                    mm_fea_payload = json.loads(mm_fea.content[0].text)
                    self.assertEqual(mm_fea_payload["status"], "SUCCESS")
                    self.assertEqual(
                        set(mm_fea_payload["results"]["by_body"].keys()),
                        {"BODY_1", "BODY_2"},
                    )

        try:
            asyncio.run(_run_http_qa())
        finally:
            server.should_exit = True
            thread.join(timeout=5.0)

    def test_03_hostile_edge_case_client_persona(self):
        from src.server import mcp

        runs_root = ARTIFACTS_DIR / "users" / self._test_user / "runs"
        before_runs = set(p.name for p in runs_root.iterdir()) if runs_root.exists() else set()

        # 1. Failing cad_script leaves zero orphan dirs
        err_cad = self._extract_json(
            asyncio.run(
                mcp.call_tool(
                    "generate_complex_cad_model",
                    {
                        "object_name": "HostileSyntaxFail",
                        "description": "Custom multi-joint bracket",
                        "constraints": {"length_mm": 50.0, "width_mm": 30.0, "height_mm": 20.0},
                        "part_count": 12,
                        "complexity_reason": "multi-joint assembly",
                        "cad_script": "def bad(:\n  pass\n",
                        "user_id": self._test_user,
                    },
                )
            )
        )
        self.assertEqual(err_cad["status"], "ERROR")
        after_runs = set(p.name for p in runs_root.iterdir()) if runs_root.exists() else set()
        self.assertEqual(after_runs, before_runs)

        # 2. Disconnected floating assembly triggers RIGID_BODY_MOTION / SOLVER_DIVERGENCE
        disc_cad = self._extract_json(
            asyncio.run(
                mcp.call_tool(
                    "generate_complex_cad_model",
                    {
                        "object_name": "HostileDisconnected",
                        "description": "Multi-joint disconnected test",
                        "constraints": {"length_mm": 40.0, "width_mm": 40.0, "height_mm": 55.0},
                        "part_count": 2,
                        "complexity_reason": "multi-joint assembly",
                        "cad_script": _DISCONNECTED_SCRIPT,
                        "user_id": self._test_user,
                    },
                )
            )
        )
        self.assertEqual(disc_cad["status"], "SUCCESS")

        # 3. NaN mesh_size_mm returns VALIDATION_ERROR
        nan_fea = self._extract_json(
            asyncio.run(
                mcp.call_tool(
                    "run_static_fea",
                    {
                        "run_id": disc_cad["run_id"],
                        "material": "structural_steel",
                        "boundary_faces": "BODY_1:FACE_MIN_Z",
                        "load": {"face": "BODY_2:FACE_MAX_Z", "magnitude": 500.0, "direction": "-Z"},
                        "mesh_size_mm": float("nan"),
                        "user_id": self._test_user,
                    },
                )
            )
        )
        self.assertEqual(nan_fea["error_code"], "VALIDATION_ERROR")

        # 4. Disconnected solve rejects rigid-body flyaway
        disc_fea = self._extract_json(
            asyncio.run(
                mcp.call_tool(
                    "run_static_fea",
                    {
                        "run_id": disc_cad["run_id"],
                        "material": "structural_steel",
                        "boundary_faces": "BODY_1:FACE_MIN_Z",
                        "load": {"face": "BODY_2:FACE_MAX_Z", "magnitude": 500.0, "direction": "-Z"},
                        "mesh_size_mm": 5.0,
                        "user_id": self._test_user,
                    },
                )
            )
        )
        self.assertEqual(disc_fea["status"], "ERROR")
        self.assertIn(disc_fea["error_code"], ("RIGID_BODY_MOTION", "SOLVER_DIVERGENCE"))


if __name__ == "__main__":
    unittest.main()
