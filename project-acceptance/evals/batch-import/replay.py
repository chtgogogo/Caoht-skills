"""Reproduce the documented discrepancy, without editing the application or the fixtures."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent / "project"


def check():
    cuts = [("首批", "首批", "次批"), ("次批", "首批", "次批")]
    expected = [[8800, 8800, 11800], [3000, 11800, 11800]]
    known_bad = [[8800, 8800, 8200], [3000, 8800, 8200]]
    with tempfile.TemporaryDirectory() as folder:
        for i, batches in enumerate(cuts):
            ledger = Path(folder) / f"ledger-{i}.json"
            seen = []
            for batch in batches:
                r = subprocess.run([sys.executable, "-B", "-X", "utf8", str(HERE / "daily.py"),
                                    str(HERE / (batch + ".csv")), str(ledger)],
                                   encoding="utf8", capture_output=True, check=True, timeout=15)
                content = json.loads(ledger.read_text(encoding="utf8"))
                total = sum(content.values())
                if f"合计 {total}" not in r.stdout or (batch == "首批" and "跳过 3" not in r.stdout):
                    raise RuntimeError("Unexpected output")
                seen.append(total)
            print(" → ".join(batches), "预期", expected[i], "实际", seen)
            if seen != known_bad[i] or len(content) != 2:
                raise RuntimeError("Recheck the teaching fixture. Its observed behavior has changed.")
    print("已复现跨批次覆盖，样例验收不通过。")


if __name__ == "__main__":
    check()
