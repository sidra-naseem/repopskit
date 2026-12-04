import json
import sys
from datetime import datetime
from pathlib import Path

import pytest
from typer.testing import CliRunner

from repopskit.cli import app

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


def config(tmp_path: Path) -> Path:
    cfg = tmp_path / "repopskit.yml"
    db = (tmp_path / "x.db").as_posix()
    cfg.write_text(f"version: 1\nrepo: o/r\nmetrics:\n  db_path: {db}\nflaky:\n  min_runs: 5\n")
    return cfg


def test_ml_flaky_prints_ranking_and_eval_marked_synthetic(history: Path, tmp_path: Path) -> None:
    truth = ROOT / "examples" / "ordertrack" / "planted_problems.json"
    res = CliRunner().invoke(
        app, ["ml", "flaky", "--fixtures", str(history), "--config", str(config(tmp_path)),
              "--truth", str(truth)],
    )  # fmt: skip
    assert res.exit_code == 0, res.output
    assert "SYNTHETIC" in res.output
    assert "precision=" in res.output and "rule      :" in res.output
    assert "test_upstream_latency_within_budget" in res.output


def test_ml_flaky_is_repeatable_and_ingest_idempotent(history: Path, tmp_path: Path) -> None:
    args = ["ml", "flaky", "--fixtures", str(history), "--config", str(config(tmp_path))]
    a = CliRunner().invoke(app, args)
    b = CliRunner().invoke(app, args)
    assert a.exit_code == 0 and a.output == b.output


def test_ml_flaky_missing_fixture_is_a_clean_error(tmp_path: Path) -> None:
    res = CliRunner().invoke(
        app, ["ml", "flaky", "--fixtures", str(tmp_path), "--config", str(config(tmp_path))]
    )
    assert res.exit_code == 2 and "cannot read" in res.output


def test_ml_anomaly_reports_planted_window_and_eval(history: Path, tmp_path: Path) -> None:
    res = CliRunner().invoke(
        app,
        ["ml", "anomaly", "--fixtures", str(history), "--config", str(config(tmp_path)), "--eval"],
    )
    assert res.exit_code == 0, res.output
    assert "planted slowdown runs flagged:" in res.output
    assert "SYNTHETIC" in res.output
