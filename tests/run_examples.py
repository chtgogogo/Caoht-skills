"""Offline regressions. Each command receives a temporary copy of one skill."""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]


@dataclass(frozen=True)
class Case:
    package: str
    args: tuple[str, ...]
    rc: int = 0
    check: str = ""


def cases():
    for package, scripts in (
        ("ever-spec", "catalog comment_quarantine dag doc_lint evidence_chain java_dep_graph "
                      "reanchor reconcile spec_check trace_matrix"),
        ("delivery-pipeline", "check_dead_paths depends_snapshot pipeline_state "
                              "security_scan spec_check trace_matrix"),
    ):
        for item in scripts.split():
            yield Case(package, (f"scripts/{item}.py", "selftest"))
    yield Case("delivery-pipeline", ("scripts/depends_snapshot.py", "check"))
    spec = ("scripts/spec_check.py", "check", "--root")
    yield Case("ever-spec", spec + ("examples/最小项目", "--json"), check="spec")
    yield Case("ever-spec", ("examples/最小项目/tests/test_note.py",))
    yield Case("ever-spec", spec + ("not-present",), rc=2, check="missing")
    for cmd in ("check", "selftest"):
        yield Case("agent-failure-playbook", ("scripts/fm_catalog.py", cmd))
        yield Case("plan-review", ("scripts/qbank.py", cmd))
    yield Case("agent-failure-playbook", ("scripts/guard_sim.py",))
    yield Case("pitfall-log", ("scripts/pitfall_log.py", "selftest"))
    yield Case("plan-review", ("scripts/qbank.py", "select", "--profile", "通用"))
    yield Case("llmwiki-knowledge-base-intake", ("scripts/kb_intake.py", "selftest"))
    yield Case("llmwiki-knowledge-base-intake", ("scripts/kb_intake.py", "diagnose",
                                                "--vault", "templates/最小可运行库"))
    yield Case("github-repo-extract", ("scripts/check_encoding.py", "--selftest"))
    yield Case("coding-behavior", ("scripts/_validate_self.py",))
    yield Case("testing-discipline", ("scripts/td_selftest.py", "--out", "../evidence"))
    yield Case("disk-cache-discipline", ("evals/test_disk_contract.py",), check="unit")
    yield Case("multi-agent-team-governance", ("evals/test_edit_lock.py",), check="unit")
    yield Case("project-acceptance", ("evals/test_profile.py",), check="unit")
    yield Case("project-acceptance", ("evals/batch-import/replay.py",), check="batch")
    yield Case("memory-scoring-lifecycle", ("tools/skill_selfcheck.py",), rc=2, check="manifest")
    yield Case("memory-scoring-lifecycle", ("-m", "unittest", "discover", "-s", "evals",
                                           "-p", "test_*.py"), check="unit")
    yield Case("useskill", ("scripts/selftest_trigger_ruler.py",))
    yield Case("useskill", ("scripts/gen_trigger_catalog.py", "--mount", str(ROOT),
                           "--out", "routes.txt"), check="routes")


def verify(kind: str, text: str, folder: Path):
    if kind == "unit":
        run = re.search(r"Ran (\d+) tests? in ", text)
        skipped = re.search(r"skipped=(\d+)", text)
        count = int(run[1]) if run else 0
        missing = int(skipped[1]) if skipped else 0
        if count <= missing or not re.search(r"^OK(?:\s|$)", text, re.M):
            raise ValueError("No successful unit test was executed")
        return f"ran={count} skipped={missing}"
    if kind == "missing" and "not-present" not in text:
        raise ValueError("A different error may have returned code 2")
    if kind == "manifest" and not ("[MANIFEST]" in text and "红 0 / 黄 1" in text):
        raise ValueError("The only expected warning is the absent optional host manifest")
    if kind == "spec":
        result = json.loads(text)
        if result.get("red") != 0 or not result.get("assertions"):
            raise ValueError("The example project was not checked successfully")
        return f"warnings={result['warn']}"
    if kind == "batch" and not all(str(n) in text for n in (11800, 8200, 8800)):
        raise ValueError("Batch totals missing from replay")
    if kind == "routes":
        data = (folder / "routes.txt").read_text(encoding="utf-8")
        found = re.findall(r"^name: (.+)$", data, re.M)
        required = sorted(path.parent.name for path in ROOT.glob("*/SKILL.md"))
        if not required or sorted(found) != required:
            raise ValueError("Catalog differs from available skills")
    return ""


def execute(case: Case):
    title = f"{case.package} {Path(case.args[0]).name} {' '.join(case.args[1:2])}"
    try:
        with TemporaryDirectory(prefix="skill-") as td:
            directory = Path(td) / case.package
            shutil.copytree(ROOT / case.package, directory,
                            ignore=shutil.ignore_patterns("*.local.*", "__pycache__", "*.pyc"))
            env = dict(os.environ, TEMP=td, TMP=td, TMPDIR=td, PYTHONDONTWRITEBYTECODE="1",
                       PYTHONUTF8="1", PYTHONIOENCODING="utf-8")
            run = subprocess.run([sys.executable, "-B", "-X", "utf8", *case.args],
                                 cwd=directory, env=env, timeout=240, encoding="utf-8",
                                 errors="replace", stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
            if run.returncode != case.rc:
                return False, f"{title} (exit {run.returncode}, expected {case.rc})\n{run.stdout[-1400:]}"
            note = verify(case.check, run.stdout, directory)
            return True, f"{title} (exit {case.rc}) {note}".strip()
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as exc:
        return False, f"{title}: {exc}"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--jobs", type=int, choices=range(1, 9), default=2)
    args = parser.parse_args()
    tasks = list(cases())
    if not tasks:
        parser.error("No cases found")
    passed = 0
    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        for ok, message in pool.map(execute, tasks):
            print("PASS" if ok else "FAIL", message, flush=True)
            passed += int(ok)
    print(f"{passed}/{len(tasks)} checks matched expected results")
    return int(passed != len(tasks))


if __name__ == "__main__":
    raise SystemExit(main())
