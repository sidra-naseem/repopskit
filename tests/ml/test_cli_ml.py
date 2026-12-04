from pathlib import Path

import pytest
from typer.testing import CliRunner

from repopskit.cli import app
from tests.ml.helpers import ROOT, config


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


def test_ml_triage_rules_only_prints_category_and_source(tmp_path: Path) -> None:
    log = tmp_path / "a.log"
    log.write_text("FAILED tests/a.py::t\n1 failed, 2 passed\n")
    other = tmp_path / "b.log"
    other.write_text("nothing recognisable\n")
    res = CliRunner().invoke(
        app, ["ml", "triage", str(log), str(other), "--config", str(config(tmp_path))]
    )
    assert res.exit_code == 0, res.output
    assert f"{log}: test_failure (rule)" in res.output
    assert f"{other}: unknown (fallback)" in res.output


def test_ml_triage_unreadable_file_is_a_clean_error(tmp_path: Path) -> None:
    res = CliRunner().invoke(
        app, ["ml", "triage", str(tmp_path / "missing.log"), "--config", str(config(tmp_path))]
    )
    assert res.exit_code == 2 and "ERROR" in res.output


def test_ml_triage_live_without_api_key_fails_before_any_call(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    log = tmp_path / "a.log"
    log.write_text("opaque\n")
    res = CliRunner().invoke(
        app, ["ml", "triage", str(log), "--live", "--config", str(config(tmp_path))]
    )
    assert res.exit_code == 2 and "ANTHROPIC_API_KEY" in res.output


def test_ml_triage_live_uses_the_llm_only_for_undecided_logs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from repopskit.llm.fake import FakeLLM

    fake = FakeLLM(['{"category": "infra"}'])
    monkeypatch.setattr("repopskit.llm.anthropic_client.AnthropicClient", lambda model: fake)
    decided = tmp_path / "a.log"
    decided.write_text("FAILED tests/a.py::t\n1 failed, 2 passed\n")
    undecided = tmp_path / "b.log"
    undecided.write_text("opaque\n")
    cfg = tmp_path / "live.yml"
    cfg.write_text(
        f"version: 1\nrepo: o/r\nmetrics:\n  db_path: {(tmp_path / 'l.db').as_posix()}\n"
        "llm:\n  input_usd_per_mtok: 1.0\n  output_usd_per_mtok: 1.0\n"
    )
    res = CliRunner().invoke(
        app, ["ml", "triage", str(decided), str(undecided), "--live", "--config", str(cfg)]
    )
    assert res.exit_code == 0, res.output
    assert f"{decided}: test_failure (rule)" in res.output
    assert f"{undecided}: infra (llm)" in res.output
    assert len(fake.calls) == 1
