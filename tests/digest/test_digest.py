from datetime import UTC, datetime
from pathlib import Path

from typer.testing import CliRunner

from repopskit.cli import app
from repopskit.digest import render_digest
from repopskit.friction.miner import Finding
from repopskit.ml.flaky import FlakyFinding

GOLDEN = Path(__file__).resolve().parents[1] / "fixtures" / "digest" / "expected.md"
WEEK_END = datetime(2026, 12, 1, 12, 0, tzinfo=UTC)
METRICS = {
    "window_days": 7,
    "dora": {
        "deployment_frequency_per_week": 2.0,
        "lead_time_h": 30.5,
        "change_failure_rate": 0.25,
        "time_to_restore_h": None,
    },
    "pull_requests": {
        "count": 12,
        "merged": 10,
        "bot_share": 0.1,
        "median_time_to_first_review_h": 4.0,
        "median_cycle_time_h": 20.0,
        "median_size": 35,
        "stale_open": 1,
    },
    "ci": {
        "runs": 35,
        "success_rate": 1.0,
        "retry_rate": 0.286,
        "median_queue_s": 0.0,
        "median_job_duration_s": {"install": 68.0, "test": 55.0},
    },
}
FLAKY = [FlakyFinding("tests/test_a.py::test_x", 0.91, True, 5, 4, 3, 8.0)]
FINDINGS = [
    Finding(
        "stale_pr",
        "36",
        "high",
        "PR #36 open 6.1 days without a review",
        {"age_hours": 147.0, "reviews": 0},
        (36,),
        "Assign a reviewer.",
    )  # fmt: skip
]


def test_digest_matches_the_golden_snapshot() -> None:
    text = render_digest(WEEK_END, METRICS, FLAKY, FINDINGS, 0.6, ["data is synthetic"])
    assert text == GOLDEN.read_text(encoding="utf-8")


def test_digest_is_deterministic_and_ends_with_one_newline() -> None:
    a = render_digest(WEEK_END, METRICS, FLAKY, FINDINGS, 0.6, [])
    assert a == render_digest(WEEK_END, METRICS, FLAKY, FINDINGS, 0.6, [])
    assert a.endswith("\n") and not a.endswith("\n\n")


def test_missing_sections_say_so_instead_of_inventing_numbers() -> None:
    text = render_digest(WEEK_END, None, None, None, 0.6, [])
    assert text.count("Not available") == 3 and "None" not in text


def test_unknown_metric_values_render_as_n_a() -> None:
    assert "time to restore: n/a" in render_digest(WEEK_END, METRICS, None, None, 0.6, [])


def test_untrusted_finding_text_cannot_inject_markdown_headings() -> None:
    f = Finding("stale_pr", "1", "high", "x\n# injected", {"n": 1}, (1,), "fix")
    text = render_digest(WEEK_END, None, None, [f], 0.6, [])
    assert "\n# injected" not in text


def test_cli_digest_writes_a_file_and_refuses_paths_outside_the_repo(tmp_path: Path) -> None:
    cfg = tmp_path / "repopskit.yml"
    cfg.write_text(
        f"version: 1\nrepo: o/r\nmetrics:\n  db_path: {(tmp_path / 'd.db').as_posix()}\n"
    )
    ok = CliRunner().invoke(
        app, ["digest", "--config", str(cfg), "--out", "out/digest.md",
              "--repo-root", str(tmp_path), "--now", "2026-12-01T12:00:00+00:00"],
    )  # fmt: skip
    assert ok.exit_code == 0, ok.output
    assert (
        (tmp_path / "out" / "digest.md").read_text(encoding="utf-8").startswith("# Weekly digest")
    )
    bad = CliRunner().invoke(
        app, ["digest", "--config", str(cfg), "--out", "../x.md", "--repo-root", str(tmp_path)]
    )
    assert bad.exit_code == 2 and "not a file inside" in bad.output
