"""Headless installation smoke tests for earthtojake/text-to-cad and core deps."""

import importlib
import os
import subprocess
import sys
import unittest

REQUIRED_MODULES = (
    "cad",
    "cadgen",
    "cad_server",
    "cad_mcp",
    "build123d",
    "gmsh",
    "matplotlib",
    "mcp",
    "httpx",
)


class TestTextToCadHeadlessInstall(unittest.TestCase):
    """Verify text-to-cad and core simulation dependencies import without X11."""

    def test_imports_in_headless_subprocess(self) -> None:
        env = os.environ.copy()
        for var in ("DISPLAY", "WAYLAND_DISPLAY", "XAUTHORITY"):
            env.pop(var, None)
        env["MPLBACKEND"] = "Agg"

        code = (
            "import importlib; "
            f"mods = {REQUIRED_MODULES!r}; "
            "[importlib.import_module(m) for m in mods]; "
            "print('HEADLESS_IMPORTS_OK')"
        )
        result = subprocess.run(
            [sys.executable, "-c", code],
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(
            result.returncode,
            0,
            msg=(
                f"Headless import failed (rc={result.returncode}).\n"
                f"STDOUT:\n{result.stdout}\nSTDERR:\n{result.stderr}"
            ),
        )
        self.assertIn("HEADLESS_IMPORTS_OK", result.stdout)

    def test_direct_module_imports(self) -> None:
        for module_name in REQUIRED_MODULES:
            with self.subTest(module=module_name):
                mod = importlib.import_module(module_name)
                self.assertIsNotNone(mod)


if __name__ == "__main__":
    unittest.main()
