"""Synthetic history fixture files, written to a temp dir (never tests/fixtures)."""

import json
import sys
from datetime import datetime
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import gen_history as gh  # noqa: E402


@pytest.fixture(scope="module")
def history(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Fixture files written to a temp dir (never into tests/fixtures), seed 42, no git repo."""
    out = tmp_path_factory.mktemp("hist")
    plan = gh.build_plan(
        42, datetime.fromisoformat(gh.DEFAULT_END), ROOT / "examples" / "ordertrack"
    )
    ci = {"test_results": plan.test_results}
    (out / "test_results.json").write_text(json.dumps(ci))
    runs = [{**r, "head_sha": "x"} for r in plan.build_runs]
    (out / "build_runs.json").write_text(json.dumps({"workflow_runs": runs}))
    (out / "build_jobs.json").write_text(
        json.dumps({k: {"jobs": v} for k, v in plan.build_jobs.items()})
    )
    problems = [p for p in plan.ground_truth if p["id"] == "P10"]
    (out / "ground_truth.json").write_text(json.dumps({"problems": problems}))
    return out
