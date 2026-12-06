import json
import sys
from datetime import datetime
from pathlib import Path

import pytest
from typer.testing import CliRunner

from repopskit.cli import app
from tests.ml.helpers import ROOT

sys.path.insert(0, str(ROOT / "scripts"))
import gen_history as gh  # noqa: E402


@pytest.fixture(scope="module")
def fixtures(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Seed-42 generated history, written to a temp dir (never tests/fixtures)."""
    out = tmp_path_factory.mktemp("fr")
    plan = gh.build_plan(
        42, datetime.fromisoformat(gh.DEFAULT_END), ROOT / "examples" / "ordertrack"
    )
    (out / "pulls.json").write_text(json.dumps(plan.pulls))
    (out / "reviews.json").write_text(json.dumps(plan.reviews))
    (out / "runs.json").write_text(json.dumps({"workflow_runs": plan.runs}))
    (out / "jobs.json").write_text(json.dumps({k: {"jobs": v} for k, v in plan.jobs.items()}))
    return out


def cfg(tmp_path: Path, mode: str = "dry-run") -> Path:
    p = tmp_path / "repopskit.yml"
    audit_path = (tmp_path / "audit.jsonl").as_posix()
    p.write_text(f"version: 1\nrepo: o/r\nmode: {mode}\naudit:\n  path: {audit_path}\n")
    return p


def invoke(*args: str):  # type: ignore[no-untyped-def]
    return CliRunner().invoke(app, list(args))


def test_scan_finds_planted_p7_and_p8_in_generated_history(fixtures: Path, tmp_path: Path) -> None:
    res = invoke("friction", "scan", "--fixtures", str(fixtures), "--config", str(cfg(tmp_path)),
                 "--now", "2026-12-01T12:00:00+00:00")  # fmt: skip
    assert res.exit_code == 0, res.output
    assert "stale_pr 36" in res.output
    assert "retried_job" in res.output and "rate=0.286" in res.output


def test_scan_does_not_flag_the_bot_prs_as_stale(fixtures: Path, tmp_path: Path) -> None:
    res = invoke("friction", "scan", "--fixtures", str(fixtures), "--config", str(cfg(tmp_path)),
                 "--now", "2026-12-01T12:00:00+00:00")  # fmt: skip
    assert "stale_pr 37" not in res.output


def test_issues_is_dry_run_audited_and_dedupes_against_existing(
    fixtures: Path, tmp_path: Path
) -> None:
    c = cfg(tmp_path)
    args = ["friction", "issues", "--fixtures", str(fixtures), "--config", str(c),
            "--now", "2026-12-01T12:00:00+00:00"]  # fmt: skip
    first = invoke(*args)
    assert first.exit_code == 0 and "dry-run" in first.output and "create" in first.output
    body = "<!-- repopskit:finding:stale_pr:36 -->"
    existing = tmp_path / "existing.json"
    existing.write_text(json.dumps([{"body": body}]))
    second = invoke(*args, "--existing", str(existing))
    assert "skip_duplicate" in second.output and "stale_pr:36" in second.output
    assert (tmp_path / "audit.jsonl").exists()


def test_issues_refuses_apply_mode(fixtures: Path, tmp_path: Path) -> None:
    res = invoke(
        "friction", "issues", "--fixtures", str(fixtures), "--config", str(cfg(tmp_path, "apply"))
    )
    assert res.exit_code == 2 and "apply" in res.output


def test_traffic_plan_finds_the_planted_duplicate_bot_prs(fixtures: Path, tmp_path: Path) -> None:
    res = invoke("traffic", "plan", "--fixtures", str(fixtures), "--config", str(cfg(tmp_path)))
    assert res.exit_code == 0, res.output
    assert "duplicate" in res.output and "37" in res.output and "close 38,39,40" in res.output


def test_missing_fixture_dir_is_a_clean_error(tmp_path: Path) -> None:
    res = invoke(
        "friction", "scan", "--fixtures", str(tmp_path / "nope"), "--config", str(cfg(tmp_path))
    )
    assert res.exit_code == 2 and "ERROR" in res.output


def test_naive_now_is_a_clean_error(fixtures: Path, tmp_path: Path) -> None:
    res = invoke("friction", "scan", "--fixtures", str(fixtures), "--config", str(cfg(tmp_path)),
                 "--now", "2026-12-01T12:00:00")  # fmt: skip
    assert res.exit_code == 2 and "UTC offset" in res.output
