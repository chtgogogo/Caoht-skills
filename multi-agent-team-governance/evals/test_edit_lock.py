"""Exercise the public CLI in isolated temporary projects."""
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/edit_lock.py"


class LockContract(unittest.TestCase):
    def setUp(self):
        testdir = tempfile.TemporaryDirectory()
        self.addCleanup(testdir.cleanup)
        self.root = Path(testdir.name)
        self.target = "reports/result.md"

    def start(self, cmd, who="writer", *args, target=None):
        return subprocess.Popen([sys.executable, "-B", str(SCRIPT), cmd, "--root", str(self.root),
                                 "--target", target or self.target, "--holder", who, *map(str, args)],
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                encoding="utf-8", env={**os.environ, "PYTHONUTF8": "1"})

    def finish(self, proc):
        msg, _ = proc.communicate(timeout=20)
        return proc.returncode, msg

    def call(self, *args, rc=0, **kw):
        actual, msg = self.finish(self.start(*args, **kw))
        self.assertEqual(rc, actual, msg)
        return msg

    def take(self):
        return int(re.search(r"GEN=(\d+)", self.call("acquire")).group(1))

    def test_previous_session_is_fenced_after_release(self):
        gen = self.take()
        self.call("release", "writer", "--gen", gen)
        self.take()
        for action in ("guard", "heartbeat", "release"):
            self.call(action, "writer", "--gen", gen, rc=6)

    def test_concurrent_first_acquire(self):
        procs = [self.start("acquire", who) for who in ("one", "two")]
        results = [self.finish(p) for p in procs]
        self.assertEqual(sorted(r[0] for r in results), [0, 1], results)

    def test_role_name_cannot_renew_an_active_lease(self):
        self.take()
        self.call("acquire", rc=1)

    def test_normalized_target(self):
        self.take()
        self.call("acquire", "other", target="./reports/result.md", rc=1)

    def test_force_needs_reason(self):
        self.take()
        self.call("takeover", "other", "--force", rc=2)

    def test_lease_must_be_positive(self):
        self.call("acquire", "writer", "--lease", 0, rc=2)

    def test_takeover_invalidates_old_session(self):
        gen = self.take()
        self.call("takeover", "other", "--force", "--note", "isolated test")
        self.call("guard", "writer", "--gen", gen, rc=6)
        self.call("heartbeat", "other", "--gen", gen+1)
        self.call("guard", "other", "--gen", gen+1)
        self.call("release", "other", "--gen", gen+1)

    def test_queue_does_not_write_target(self):
        path = self.root / "draft.md"
        path.write_text("sample", encoding="utf-8")
        procs = [self.start("spool", "writer", "--file", path) for _ in range(2)]
        results = [self.finish(p) for p in procs]
        self.assertEqual([r[0] for r in results], [0, 0], results)
        items = list((self.root / ".治理锁/queue").rglob("*.md"))
        self.assertEqual(len(items), 2)
        self.assertTrue(all(p.read_text(encoding="utf-8").endswith("sample") for p in items))
        self.assertFalse((self.root / self.target).exists())
        self.call("queue", "writer", "--done", items[0].name)
        self.assertFalse(items[0].exists())
        self.assertTrue(items[1].exists())


if __name__ == "__main__":
    unittest.main(verbosity=2)
