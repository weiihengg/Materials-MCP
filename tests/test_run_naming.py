"""
Unit tests for semantic Run Package naming (YYYYMMDD_NNN_<object_slug>).
"""

from datetime import datetime
import re
import shutil
import unittest

from src.paths import ARTIFACTS_DIR, get_run_directory, resolve_run_directory


class TestSemanticRunNaming(unittest.TestCase):
    def setUp(self):
        self.user_a = "test_naming_user_a"
        self.user_b = "test_naming_user_b"
        self.created_paths = []
        self._cleanup_test_users()

    def tearDown(self):
        for path in self.created_paths:
            if path.exists():
                shutil.rmtree(path, ignore_errors=True)
        self._cleanup_test_users()

    def _cleanup_test_users(self):
        for user_id in (self.user_a, self.user_b):
            user_root = ARTIFACTS_DIR / "users" / user_id
            if user_root.exists():
                shutil.rmtree(user_root, ignore_errors=True)

    def test_semantic_format_and_daily_counter_increment(self):
        """Verify YYYYMMDD_NNN_<object_slug> format and sequential daily counter."""
        today = datetime.now().strftime("%Y%m%d")

        run1 = get_run_directory(user_id=self.user_a, object_name="chair")
        run2 = get_run_directory(user_id=self.user_a, object_name="Oak Door")

        self.assertTrue(run1.is_dir())
        self.assertTrue(run2.is_dir())
        self.assertEqual(run1.name, f"{today}_001_chair")
        self.assertEqual(run2.name, f"{today}_002_oak_door")

    def test_counter_is_scoped_per_user(self):
        """Verify daily counter NNN is independent per user runs directory."""
        today = datetime.now().strftime("%Y%m%d")

        run_a1 = get_run_directory(user_id=self.user_a, object_name="chair")
        run_a2 = get_run_directory(user_id=self.user_a, object_name="table")
        run_b1 = get_run_directory(user_id=self.user_b, object_name="lamp")

        self.assertEqual(run_a1.name, f"{today}_001_chair")
        self.assertEqual(run_a2.name, f"{today}_002_table")
        self.assertEqual(run_b1.name, f"{today}_001_lamp")

    def test_slug_sanitization(self):
        """Verify lowercase, special char replacement, and underscore trimming."""
        today = datetime.now().strftime("%Y%m%d")

        cases = [
            ("Oak Door", "oak_door"),
            ("L-Bracket (v2)!", "l_bracket_v2"),
            ("  --Steel__Beam--  ", "steel_beam"),
            ("Cantilever 123", "cantilever_123"),
        ]
        for idx, (raw_name, expected_slug) in enumerate(cases, start=1):
            run_dir = get_run_directory(user_id=self.user_a, object_name=raw_name)
            self.assertEqual(run_dir.name, f"{today}_{idx:03d}_{expected_slug}")

    def test_rejects_empty_or_invalid_object_names_and_path_traversal(self):
        """Verify empty, symbol-only, and path-traversal object names raise ValueError."""
        invalid_names = ["", "   ", "---", "!!!", "../escape", "foo/bar", "foo\\bar", ".."]
        for bad_name in invalid_names:
            with self.subTest(object_name=bad_name):
                with self.assertRaises(ValueError):
                    get_run_directory(user_id=self.user_a, object_name=bad_name)

        with self.assertRaises(ValueError):
            resolve_run_directory(run_id="../escape", user_id=self.user_a)

    def test_latest_symlink_updates_to_new_run_package(self):
        """Verify latest symlink in user's runs directory points to newest Run Package."""
        run1 = get_run_directory(user_id=self.user_a, object_name="chair", update_latest=True)
        latest_link = run1.parent / "latest"
        self.assertTrue(latest_link.is_symlink())
        self.assertEqual(latest_link.resolve(), run1.resolve())

        run2 = get_run_directory(user_id=self.user_a, object_name="oak_door", update_latest=True)
        self.assertTrue(latest_link.is_symlink())
        self.assertEqual(latest_link.resolve(), run2.resolve())

    def test_backward_compatibility_without_object_name(self):
        """Verify omitting object_name preserves legacy timestamped run_YYYYMMDD_... naming."""
        run_dir = get_run_directory(update_latest=False, user_id=self.user_a)
        self.assertTrue(run_dir.is_dir())
        self.assertRegex(run_dir.name, r"^run_\d{8}_\d{6}_\d{6}$")

        # Also verify global call without user_id or object_name works and is cleaned up
        global_run = get_run_directory(update_latest=False)
        self.created_paths.append(global_run)
        self.assertTrue(global_run.is_dir())
        self.assertRegex(global_run.name, r"^run_\d{8}_\d{6}_\d{6}$")


if __name__ == "__main__":
    unittest.main()
