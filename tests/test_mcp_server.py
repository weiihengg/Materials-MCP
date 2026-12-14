"""
TDD tests for Ticket 03: Hostable Streamable HTTP MCP Server (src/server.py).
Tests the public MCP tool, resource, and auth seams.
"""

import base64
import json
import shutil
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.paths import ARTIFACTS_DIR


class TestTicket03McpServer(unittest.TestCase):
    def setUp(self):
        self.test_user = "test_user_mcp_03"
        self.user_root = ARTIFACTS_DIR / "users" / self.test_user
        if self.user_root.exists():
            shutil.rmtree(self.user_root)

    def tearDown(self):
        if self.user_root.exists():
            shutil.rmtree(self.user_root)
        users_dir = ARTIFACTS_DIR / "users"
        if users_dir.exists() and not any(users_dir.iterdir()):
            users_dir.rmdir()

    def test_01_generate_cad_and_run_static_fea_and_read_resources(self):
        from src.server import generate_cad_model, read_run_resource, run_static_fea

        cad_items = generate_cad_model(
            object_name="Test Cantilever Beam",
            template="beam_rectangular",
            parameters={
                "length_mm": 200.0,
                "width_mm": 25.0,
                "height_mm": 15.0,
            },
            user_id=self.test_user,
        )
        self.assertEqual(len(cad_items), 2)
        text_item, img_item = cad_items[0], cad_items[1]

        cad_payload = json.loads(text_item.text)
        self.assertEqual(cad_payload["status"], "SUCCESS")
        run_id = cad_payload["run_id"]
        self.assertEqual(len(cad_payload["semantic_faces"]), 6)

        self.assertEqual(img_item.mime_type, "image/png")
        raw_png = base64.b64decode(img_item.data)
        self.assertTrue(raw_png.startswith(b"\x89PNG"))

        fea_items = run_static_fea(
            run_id=run_id,
            material={"e_mpa": 68900.0, "nu": 0.33, "yield_mpa": 276.0},
            boundary_faces={"fixed_face": "FACE_MIN_X"},
            load={"face": "FACE_MAX_X", "magnitude_n": 500.0, "direction": "-Y"},
            mesh_size_mm=5.0,
            user_id=self.test_user,
        )
        self.assertEqual(len(fea_items), 2)
        fea_text_item, fea_img_item = fea_items[0], fea_items[1]
        fea_payload = json.loads(fea_text_item.text)
        self.assertEqual(fea_payload["status"], "SUCCESS")
        self.assertIn(fea_payload["results"]["verdict"], {"PASS", "FAIL"})
        self.assertIn(f"run://{self.test_user}/{run_id}/simulation.dat", fea_payload["resources"]["dat"])
        self.assertIn("report.pdf", fea_payload["resources"]["report"])
        self.assertEqual(fea_img_item.mime_type, "image/png")
        self.assertTrue(base64.b64decode(fea_img_item.data).startswith(b"\x89PNG"))

        step_content = read_run_resource(user_id=self.test_user, run_id=run_id, filename="geometry.step")
        self.assertIn("ISO-10303-21", step_content)

        dat_content = read_run_resource(user_id=self.test_user, run_id=run_id, filename="simulation.dat")
        self.assertGreater(len(dat_content), 50)

    def test_02_missing_run_id_returns_structured_error(self):
        from src.server import run_static_fea

        err_items = run_static_fea(
            run_id="run_does_not_exist",
            material={"e_mpa": 68900.0, "nu": 0.33, "yield_mpa": 276.0},
            boundary_faces={"fixed_face": "FACE_MIN_X"},
            load={"face": "FACE_MAX_X", "magnitude_n": 500.0, "direction": "-Y"},
            user_id=self.test_user,
        )
        self.assertEqual(len(err_items), 1)
        err_payload = json.loads(err_items[0].text)
        self.assertEqual(err_payload["status"], "ERROR")
        self.assertEqual(err_payload["error_code"], "FILE_NOT_FOUND")

    def test_03_bearer_auth_middleware(self):
        from starlette.applications import Starlette
        from starlette.responses import PlainTextResponse
        from starlette.routing import Route
        from starlette.testclient import TestClient
        from src.server import BearerAuthMiddleware

        async def ok(_request):
            return PlainTextResponse("ok")

        app = BearerAuthMiddleware(Starlette(routes=[Route("/mcp", ok)]), token="secret123")
        client = TestClient(app)

        self.assertEqual(client.get("/mcp").status_code, 401)
        self.assertEqual(client.get("/mcp", headers={"Authorization": "Bearer wrong"}).status_code, 401)
        self.assertEqual(client.get("/mcp", headers={"Authorization": "Bearer secret123"}).status_code, 200)

    def test_04_live_streamable_http_client_smoke(self):
        import asyncio
        import socket
        import threading
        import time
        import uvicorn
        from src.server import mcp
        from scripts.mcp_client import run_smoke_workflow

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

        try:
            summary = asyncio.run(
                run_smoke_workflow(
                    url=f"http://127.0.0.1:{port}/mcp",
                    user_id=self.test_user,
                    mesh_size_mm=5.0,
                )
            )
            self.assertEqual(
                set(summary["tools"]),
                {"generate_cad_model", "generate_complex_cad_model", "run_static_fea"},
            )
            self.assertGreater(summary["inline_png_bytes"], 1000)
            self.assertGreater(summary["fea_inline_png_bytes"], 1000)
            self.assertIn(summary["fea"]["results"]["verdict"], {"PASS", "FAIL"})
        finally:
            server.should_exit = True
            thread.join(timeout=5.0)


if __name__ == "__main__":
    unittest.main()
