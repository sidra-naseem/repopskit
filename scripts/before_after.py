# ruff: noqa: E501
"""Before/after run: RepOpsKit detectors and the local test suite on a planted vs a clean OrderTrack.

    python scripts/before_after.py [--runs 5] [--flaky-runs 15]

Writes out/before_after.md and out/before_after.json (both gitignored). Everything is measured on
this machine, offline: detector output uses recorded PyPI/OSV fixtures, timings are wall seconds of
`pytest` in each copy. Nothing here is a GitHub CI number.
"""

from __future__ import annotations

import argparse
import json
import platform
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WORK = ROOT / "out" / "ba"
CFG = WORK / "repopskit.yml"


def count_updates(text: str) -> int:
    return len(re.findall(r"^\S+ \S+ -> \S+ \(", text, re.M))


def count_vulns(text: str) -> tuple[int, int]:
    """(advisories, reachable advisories) from `cve scan` output."""
    found = len(re.findall(r"^\S+ \S+ (?:GHSA|PYSEC|CVE)-", text, re.M))
    return found, len(re.findall(r"reachability: reachable", text))


def parse_pytest(text: str) -> dict[str, int]:
    """Count outcome characters on the progress lines (the suite's pytest.ini runs quietly enough
    that no summary line is printed)."""
    marks = "".join(
        m.group(1) for m in re.finditer(r"^([.FEsx]+)(?:\s+\[\s*\d+%\])?\s*$", text, re.M)
    )
    return {"passed": marks.count("."), "failed": marks.count("F"), "error": marks.count("E")}


def cli(*args: str) -> str:
    code = "from repopskit.cli import app; app()"
    r = subprocess.run([sys.executable, "-c", code, *args], capture_output=True, text=True,
                       cwd=ROOT, check=False)  # fmt: skip
    return r.stdout + r.stderr


def run_pytest(cwd: Path, *args: str) -> tuple[float, str]:
    t0 = time.perf_counter()
    r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", *args],
                       capture_output=True, text=True, cwd=cwd, check=False)  # fmt: skip
    return time.perf_counter() - t0, (r.stdout + r.stderr).strip()


def prepare() -> None:
    if WORK.exists():
        shutil.rmtree(WORK)
    WORK.mkdir(parents=True)
    CFG.write_text("version: 1\nrepo: o/r\naudit:\n  path: out/ba/audit.jsonl\n", encoding="utf-8")
    for name in ("clean", "planted"):
        shutil.copytree(ROOT / "examples" / "ordertrack", WORK / name,
                        ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache"))  # fmt: skip
    subprocess.run([sys.executable, str(ROOT / "scripts" / "plant_problems.py"), "--target",
                    str(WORK / "planted")], check=True, capture_output=True)  # fmt: skip


def measure(name: str, runs: int, flaky_runs: int) -> dict[str, object]:
    d = WORK / name
    req = str(d / "requirements.txt")
    deps = cli(
        "deps",
        "scan",
        "--requirements",
        req,
        "--fixtures",
        "tests/fixtures/pypi",
        "--config",
        str(CFG),
    )
    cve = cli("cve", "scan", "--requirements", req, "--fixtures", "tests/fixtures/osv", "--source", str(d), "--config", str(CFG))  # fmt: skip
    vulns, reachable = count_vulns(cve)
    times, results = [], []
    for _ in range(runs):
        secs, text = run_pytest(d)
        times.append(round(secs, 2))
        results.append(parse_pytest(text))
    reg = d / "tests" / "test_regressions.py"
    fails: dict[str, int] = {}
    if reg.exists():
        for _ in range(flaky_runs):
            _, text = run_pytest(d, "tests/test_regressions.py")
            for t in re.findall(r"^FAILED \S+::(\w+)", text, re.M):
                fails[t] = fails.get(t, 0) + 1
    return {"updatable_pins": count_updates(deps), "advisories": vulns, "reachable": reachable,
            "suite_seconds": times, "suite_results": results, "regression_runs": flaky_runs if reg.exists() else 0,
            "regression_failures": fails}  # fmt: skip


def table(res: dict[str, dict[str, object]]) -> str:
    a, b = res["clean"], res["planted"]
    med = lambda v: sorted(v)[len(v) // 2]  # noqa: E731
    rows = [
        ("pins with an available update (`deps scan`, recorded PyPI data for 2 packages only)", a["updatable_pins"], b["updatable_pins"]),
        ("known advisories (`cve scan`, recorded OSV data)", a["advisories"], b["advisories"]),
        ("of which reachable", a["reachable"], b["reachable"]),
        ("local suite, median wall seconds", med(a["suite_seconds"]), med(b["suite_seconds"])),  # type: ignore[arg-type]
        ("local suite, all wall seconds", a["suite_seconds"], b["suite_seconds"]),
        ("local suite, outcomes per run", a["suite_results"], b["suite_results"]),
        ("regression tests: runs", a["regression_runs"], b["regression_runs"]),
        ("regression tests: failures per test", a["regression_failures"] or "none", b["regression_failures"] or "none"),
    ]  # fmt: skip
    lines = ["| measurement | clean | planted |", "|---|---|---|"]
    return "\n".join(lines + [f"| {m} | {x} | {y} |" for m, x, y in rows])


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--runs", type=int, default=5)
    ap.add_argument("--flaky-runs", type=int, default=15)
    a = ap.parse_args()
    prepare()
    res = {n: measure(n, a.runs, a.flaky_runs) for n in ("clean", "planted")}
    env = f"{platform.platform()}, Python {platform.python_version()}"
    (ROOT / "out" / "before_after.json").write_text(json.dumps(res, indent=1), encoding="utf-8")
    text = (f"# Before/after: clean vs planted OrderTrack\n\nMeasured {time.strftime('%Y-%m-%d')} on {env}. "
            f"Offline. Suite timings are wall seconds on this machine (not GitHub CI); "
            f"planted flaky tests fail at random, so planted outcomes vary per run.\n\n{table(res)}\n")  # fmt: skip
    (ROOT / "out" / "before_after.md").write_text(text, encoding="utf-8", newline="\n")
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
