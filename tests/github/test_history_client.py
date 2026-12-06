import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from repopskit.cli import app
from repopskit.errors import DryRunError
from repopskit.github import HistoryClient

PULL = {"number": 7, "title": "feat: x", "state": "open", "created_at": "2026-11-01T10:00:00Z",
        "user": {"login": "ana", "type": "User"}, "files": ["a.py"]}  # fmt: skip
RUN = {"id": 11, "name": "ci", "head_sha": "x", "run_attempt": 1, "status": "completed",
       "conclusion": "success", "created_at": "2026-11-01T10:00:00Z",
       "run_started_at": "2026-11-01T10:00:30Z", "updated_at": "2026-11-01T10:05:00Z"}  # fmt: skip
JOB = {"id": 111, "name": "test", "status": "completed", "conclusion": "success",
       "started_at": "2026-11-01T10:01:00Z", "completed_at": "2026-11-01T10:02:00Z"}  # fmt: skip
REVIEW = {"id": 5, "state": "APPROVED", "submitted_at": "2026-11-01T12:00:00Z",
          "user": {"login": "ben", "type": "User"}}  # fmt: skip


@pytest.fixture
def hist(tmp_path: Path) -> Path:
    d = tmp_path / "h"
    d.mkdir()
    (d / "pulls.json").write_text(json.dumps([PULL]))
    (d / "reviews.json").write_text(json.dumps({"7": [REVIEW]}))
    (d / "runs.json").write_text(json.dumps({"workflow_runs": [RUN]}))
    (d / "jobs.json").write_text(json.dumps({"11": {"jobs": [JOB]}}))
    return d


def test_history_client_fills_ids_the_generator_layout_omits(hist: Path) -> None:
    c = HistoryClient(hist)
    assert [p.id for p in c.list_pulls()] == [7] and c.get_pull(7).title == "feat: x"
    assert [j.run_id for j in c.list_jobs(11)] == [11] and c.list_jobs(99) == []
    assert [r.id for r in c.list_reviews(7)] == [5] and c.list_reviews(8) == []
    assert c.list_runs()[0].name == "ci"


def test_history_client_is_read_only(hist: Path) -> None:
    with pytest.raises(DryRunError):
        HistoryClient(hist).post("/x", {})


def test_metrics_ingest_history_loads_the_generator_layout(hist: Path, tmp_path: Path) -> None:
    cfg = tmp_path / "c.yml"
    cfg.write_text(
        f"version: 1\nrepo: o/r\nmetrics:\n  db_path: {(tmp_path / 'm.db').as_posix()}\n"
    )
    res = CliRunner().invoke(
        app, ["metrics", "ingest", "--config", str(cfg), "--history", str(hist)]
    )
    assert res.exit_code == 0, res.output
    counts = json.loads(res.output)
    assert (counts["runs"], counts["jobs"], counts["pulls"], counts["reviews"]) == (1, 1, 1, 1)


def test_metrics_ingest_rejects_two_sources_and_missing_history_files(
    hist: Path, tmp_path: Path
) -> None:
    cfg = tmp_path / "c.yml"
    cfg.write_text(
        f"version: 1\nrepo: o/r\nmetrics:\n  db_path: {(tmp_path / 'm.db').as_posix()}\n"
    )
    both = [
        "metrics",
        "ingest",
        "--config",
        str(cfg),
        "--history",
        str(hist),
        "--fixtures",
        str(hist),
    ]
    assert CliRunner().invoke(app, both).exit_code == 2
    empty = tmp_path / "empty"
    empty.mkdir()
    res = CliRunner().invoke(
        app, ["metrics", "ingest", "--config", str(cfg), "--history", str(empty)]
    )
    assert res.exit_code == 2 and "ERROR" in res.output
