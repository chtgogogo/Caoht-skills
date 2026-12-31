"""Run with python -B evals/test_disk_contract.py. All data in disposable directories."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/disk_check.py"


class DiskContract(unittest.TestCase):
    def setUp(self):
        sandbox = tempfile.TemporaryDirectory()
        self.addCleanup(sandbox.cleanup)
        root = self.root = Path(sandbox.name).resolve()
        self.src = root / "源 路径"
        self.dest = root / "target"
        self.ledger = root / "transaction.json"
        for p in (self.src, self.dest):
            p.mkdir()
            (p / "data.txt").write_bytes(b"data")
        self.guard = root / "outside.bin"
        self.guard.write_bytes(b"untouched")
        self.record("copying")

    def record(self, stage, **kw):
        self.ledger.write_text(json.dumps(dict(stage=stage, src=str(self.src),
                                                dst=str(self.dest), **kw)), encoding="utf-8")

    def snap(self):
        return {str(p.relative_to(self.root)): p.read_bytes() if p.is_file() else None
                for p in self.root.rglob("*")}

    def run_cli(self, *args):
        result = subprocess.run([sys.executable, "-B", str(SCRIPT), "--no-personal-config",
                                  *map(str, args)], capture_output=True, timeout=30,
                                 env={**os.environ, "PYTHONUTF8": "1"})
        self.assertEqual(self.guard.read_bytes(), b"untouched")
        return result.returncode

    def rollback(self, *extra):
        return self.run_cli("--migrate", "--rollback", "--journal", self.ledger, *extra)

    @unittest.skipUnless(os.name == "nt", "Windows migration")
    def test_preview_is_read_only(self):
        before = self.snap()
        self.assertEqual(self.rollback(), 0)
        self.assertEqual(self.snap(), before)

    def test_ambiguous_mode_rejected(self):
        before = self.snap()
        self.assertEqual(self.run_cli("--clean", "--migrate", "--target", self.src), 2)
        self.assertEqual(self.snap(), before)

    @unittest.skipUnless(os.name == "nt", "Windows migration")
    def test_unknown_stage_keeps_record(self):
        self.record("unknown")
        before = self.snap()
        self.assertNotEqual(self.rollback("--apply"), 0)
        self.assertEqual(self.snap(), before)

    @unittest.skipUnless(os.name == "nt", "Windows migration")
    def test_modified_target_preserved(self):
        (self.dest / "added.txt").write_bytes(b"new")
        before = self.snap()
        self.assertNotEqual(self.rollback("--apply"), 0)
        self.assertEqual(self.snap(), before)

    @unittest.skipUnless(os.name == "nt", "Windows migration")
    def test_explicit_rollback_of_copy(self):
        self.assertEqual(self.rollback("--apply"), 0)
        self.assertFalse(self.ledger.exists())
        self.assertFalse(self.dest.exists())
        self.assertEqual((self.src / "data.txt").read_bytes(), b"data")

    @unittest.skipUnless(os.name == "nt", "Windows migration")
    def test_renamed_source_recovered(self):
        old = Path(str(self.src) + ".__migrating_old__")
        self.src.rename(old)
        self.record("source_renamed", old_path=str(old))
        self.assertEqual(self.rollback("--apply"), 0)
        self.assertEqual((self.src / "data.txt").read_bytes(), b"data")
        self.assertEqual((self.dest / "data.txt").read_bytes(), b"data")
        self.assertFalse(self.ledger.exists())

    @unittest.skipUnless(os.name == "nt", "Windows migration")
    def test_source_unavailable_preserves_copy(self):
        self.src.rename(self.root / "different")
        before = self.snap()
        self.assertNotEqual(self.rollback("--apply"), 0)
        self.assertEqual(self.snap(), before)


if __name__ == "__main__":
    unittest.main(verbosity=2)
