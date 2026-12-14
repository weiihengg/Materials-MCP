"""Unit tests for the secondary text-to-cad Run Package seam and STEP/preview validation."""

from datetime import datetime
import json
from pathlib import Path
import re
import shutil
import unittest

import build123d as b3d

from src.cad.text_to_cad import generate_text_to_cad_model
from src.paths import ARTIFACTS_DIR


_SAMPLE_CAD_SCRIPT = '''"""Reproducible text-to-cad assembly script."""
import build123d as b3d
import cad


@cad.model(name="stepped_bracket_assembly")
def build():
    base = b3d.Box(120.0, 60.0, 12.0)
    left_rib = b3d.Pos(-40.0, 0.0, 26.0) * b3d.Box(12.0, 60.0, 40.0)
    right_rib = b3d.Pos(40.0, 0.0, 26.0) * b3d.Box(12.0, 60.0, 40.0)
    return b3d.Compound(children=[base, left_rib, right_rib])


if __name__ == "__main__":
    cad.model.export(build, "geometry.step", daemon=False)
'''

_BROKEN_CAD_SCRIPT = '''"""Broken CAD script for failure-path testing."""
raise RuntimeError("intentional cad failure")
'''


class TestTextToCadRunPackageSeam(unittest.TestCase):
    """Verify secondary text-to-cad runner produces a valid Run Package."""

    def setUp(self) -> None:
        self.test_user = "test_text_to_cad_seam_user"
        self._cleanup_test_user()

    def tearDown(self) -> None:
        self._cleanup_test_user()

    def _cleanup_test_user(self) -> None:
        user_root = ARTIFACTS_DIR / "users" / self.test_user
        if user_root.exists():
            shutil.rmtree(user_root, ignore_errors=True)

    def test_generates_semantic_run_package_step_metadata_and_preview(self) -> None:
        """Runner writes model.py, cad_run.log, geometry.step, metadata.json, and preview.png."""
        today = datetime.now().strftime("%Y%m%d")

        metadata = generate_text_to_cad_model(
            object_name="Stepped Bracket Assembly",
            cad_script=_SAMPLE_CAD_SCRIPT,
            description="3-part stepped bracket assembly with base and two vertical ribs",
            constraints={"length_mm": 120.0, "width_mm": 60.0, "height_mm": 52.0},
            complexity_reason="Multi-component joined assembly",
            user_id=self.test_user,
        )

        run_dir = Path(metadata["run_dir"])
        self.assertTrue(run_dir.is_dir())
        self.assertRegex(
            run_dir.name,
            rf"^{today}_\d{{3}}_stepped_bracket_assembly$",
        )

        model_py = run_dir / "model.py"
        run_log = run_dir / "cad_run.log"
        step_file = run_dir / "geometry.step"
        meta_file = run_dir / "metadata.json"
        preview_file = run_dir / "preview.png"

        for artifact in (model_py, run_log, step_file, meta_file, preview_file):
            self.assertTrue(artifact.exists(), f"Missing artifact: {artifact}")
            self.assertGreater(artifact.stat().st_size, 0, f"Empty artifact: {artifact}")

        script_text = model_py.read_text(encoding="utf-8")
        self.assertIn("import cad", script_text)
        self.assertIn("build123d", script_text)

        # Validate metadata.json fields
        persisted_meta = json.loads(meta_file.read_text(encoding="utf-8"))
        self.assertEqual(persisted_meta["backend"], "text-to-cad")
        self.assertEqual(persisted_meta["part_count"], 3)
        self.assertEqual(persisted_meta["detected_solid_count"], 3)
        self.assertIn("dimensions", persisted_meta)
        self.assertAlmostEqual(persisted_meta["dimensions"]["length_mm"], 120.0, places=2)
        self.assertAlmostEqual(persisted_meta["dimensions"]["width_mm"], 60.0, places=2)
        self.assertAlmostEqual(persisted_meta["dimensions"]["height_mm"], 52.0, places=2)

        face_ids = {face["face_id"] for face in persisted_meta["semantic_faces"]}
        self.assertEqual(
            face_ids,
            {
                "FACE_MIN_X",
                "FACE_MAX_X",
                "FACE_MIN_Y",
                "FACE_MAX_Y",
                "FACE_MIN_Z",
                "FACE_MAX_Z",
            },
        )

        # Validate geometry.step is a non-empty valid solid/assembly
        imported = b3d.import_step(str(step_file))
        self.assertIsNotNone(imported)
        solids = imported.solids()
        self.assertEqual(len(solids), 3)
        self.assertGreater(imported.volume, 0.0)

        # Validate preview.png is a valid PNG image
        png_bytes = preview_file.read_bytes()
        self.assertTrue(
            png_bytes.startswith(b"\x89PNG\r\n\x1a\n"),
            "preview.png does not have valid PNG signature",
        )

    def test_generates_deterministic_model_from_constraints_without_script(self) -> None:
        """When cad_script is omitted, runner generates a reproducible cad/build123d script from constraints."""
        metadata = generate_text_to_cad_model(
            object_name="Custom Frame",
            description="Multi-part frame envelope",
            constraints={"length_mm": 100.0, "width_mm": 40.0, "height_mm": 25.0},
            part_count=12,
            complexity_reason="> 10 joined components",
            user_id=self.test_user,
        )

        run_dir = Path(metadata["run_dir"])
        self.assertTrue((run_dir / "geometry.step").is_file())
        self.assertTrue((run_dir / "preview.png").is_file())
        self.assertEqual(metadata["backend"], "text-to-cad")
        self.assertEqual(metadata["part_count"], 12)
        self.assertAlmostEqual(metadata["dimensions"]["length_mm"], 100.0, places=2)

    def test_rejects_missing_object_name_or_missing_inputs(self) -> None:
        """Runner validates required object_name and script/constraints."""
        with self.assertRaises(ValueError):
            generate_text_to_cad_model(
                object_name="   ",
                cad_script=_SAMPLE_CAD_SCRIPT,
                user_id=self.test_user,
            )

        with self.assertRaises(ValueError):
            generate_text_to_cad_model(
                object_name="Empty Spec",
                user_id=self.test_user,
            )

    def test_raises_runtime_error_on_failing_cad_script(self) -> None:
        """Runner raises RuntimeError if model.py fails and still records cad_run.log."""
        with self.assertRaises(RuntimeError):
            generate_text_to_cad_model(
                object_name="Broken Part",
                cad_script=_BROKEN_CAD_SCRIPT,
                user_id=self.test_user,
            )


if __name__ == "__main__":
    unittest.main()
