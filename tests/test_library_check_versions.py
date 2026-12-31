"""Regression checks for changelog version-heading parsing."""

import importlib.util
import os
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CHECK_PATH = Path(os.environ.get("LIBRARY_CHECK_PATH", ROOT / "library_check.py"))
SPEC = importlib.util.spec_from_file_location("library_check_under_test", CHECK_PATH)
if SPEC is None or SPEC.loader is None:
    raise RuntimeError("could not load library_check.py")
CHECK = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(CHECK)


def latest(text):
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "CHANGELOG.md"
        path.write_text(text, encoding="utf-8")
        return CHECK.changelog_latest(path)


class ChangelogVersionTests(unittest.TestCase):
    def test_semver_without_v_keeps_major_component(self):
        self.assertEqual(latest("## 1.30.0\n\nRelease notes\n"), "1.30.0")

    def test_semver_with_v(self):
        self.assertEqual(latest("## v1.30.0\n"), "1.30.0")

    def test_numbered_semver_headings(self):
        self.assertEqual(latest("## 1. v1.30.0\n"), "1.30.0")
        self.assertEqual(latest("## 2) 1.30.0\n"), "1.30.0")

    def test_two_component_version_and_date_heading(self):
        self.assertEqual(latest("## 1.2（记录）\n"), "1.2")
        self.assertIsNone(latest("## 2026-09-28\n"))

    def test_changed_version_is_detectable(self):
        current = "1.30.0"
        self.assertTrue(CHECK.same_version(current, latest("## 1.30.0\n")))
        self.assertFalse(CHECK.same_version(current, latest("## 1.29.0\n")))


if __name__ == "__main__":
    unittest.main()
