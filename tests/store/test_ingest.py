from datetime import datetime
from pathlib import Path

from sqlalchemy import func, select

from repopskit.config import MetricsSettings
from repopskit.github import FixtureClient
from repopskit.metrics.report import build_report
from repopskit.store import ReleaseIn, ingest_github, ingest_releases, open_session
from repopskit.store.db import PullRow, ReleaseRow, ReviewRow, RunRow

FIX = Path(__file__).resolve().parents[1] / "fixtures" / "github"


def counts(s) -> tuple[int, ...]:
    return tuple(
        s.scalar(select(func.count()).select_from(t))
        for t in (RunRow, PullRow, ReviewRow, ReleaseRow)
    )


def test_ingest_is_idempotent() -> None:
    s = open_session(":memory:")
    rels = [ReleaseIn(tag="v1", created_at=datetime(2026, 12, 4, 9, 0))]
    ingest_github(s, "o/r", FixtureClient(FIX))
    ingest_releases(s, "o/r", rels)
    first = counts(s)
    ingest_github(s, "o/r", FixtureClient(FIX))
    ingest_releases(s, "o/r", rels)
    assert counts(s) == first
    assert first[0] == 5 and first[2] == 1 and first[3] == 1


def test_pr_detail_fields_stored() -> None:
    s = open_session(":memory:")
    ingest_github(s, "o/r", FixtureClient(FIX))
    pr = s.scalar(select(PullRow).where(PullRow.number == 2))
    assert pr is not None and pr.additions > 0 and pr.changed_files > 0


def test_report_on_recorded_data() -> None:
    s = open_session(":memory:")
    ingest_github(s, "o/r", FixtureClient(FIX))
    rep = build_report(s, MetricsSettings(window_days=30), datetime(2026, 12, 5))
    assert rep["ci"]["runs"] == 5 and rep["ci"]["success_rate"] == 1.0
    assert rep["pull_requests"]["count"] == 2
