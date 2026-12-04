"""Load a window of data from the DB and build the metrics report (a plain dict)."""

from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from repopskit.config import MetricsSettings
from repopskit.metrics import dora
from repopskit.metrics.ci_metrics import ci_metrics
from repopskit.metrics.pr_metrics import pr_metrics
from repopskit.metrics.types import Job, Pull, Release, Run
from repopskit.store.db import JobRow, PullRow, ReleaseRow, RunRow


def build_report(
    s: Session, cfg: MetricsSettings, now: datetime, stale_hours: int = 48
) -> dict[str, Any]:
    """`now` is naive UTC. Window is cfg.window_days ending at now, applied to created_at."""
    start = now - timedelta(days=cfg.window_days)
    runs = [
        Run(
            r.id,
            r.workflow_name,
            r.head_branch,
            r.run_attempt,
            r.conclusion,
            r.created_at,
            r.run_started_at,
        )
        for r in s.scalars(
            select(RunRow).where(RunRow.created_at >= start, RunRow.created_at <= now)
        )
        if r.created_at
    ]
    ids = {r.id for r in runs}
    jobs = [
        Job(j.name, j.started_at, j.completed_at)
        for j in s.scalars(select(JobRow))
        if j.run_id in ids
    ]
    pulls = [
        Pull(
            p.state,
            p.is_bot,
            p.created_at,
            p.first_review_at,
            p.merged_at,
            p.additions + p.deletions,
        )
        for p in s.scalars(
            select(PullRow).where(PullRow.created_at >= start, PullRow.created_at <= now)
        )
        if p.created_at
    ]
    # Lead time needs releases after the merge, so releases are not cut off at `now - window`.
    all_rel = [Release(r.tag, r.created_at) for r in s.scalars(select(ReleaseRow))]
    in_window = [r for r in all_rel if start <= r.created_at <= now]
    return {
        "window_days": cfg.window_days,
        "dora": {
            "deployment_frequency_per_week": dora.deployment_frequency(in_window, cfg.window_days),
            "lead_time_h": dora.lead_time_hours(pulls, all_rel),
            "change_failure_rate": dora.change_failure_rate(
                in_window, cfg.failure_release_pattern, cfg.failure_window_days
            ),
            "time_to_restore_h": dora.time_to_restore_hours(runs, cfg.default_branch),
        },
        "pull_requests": pr_metrics(pulls, now, stale_hours),
        "ci": ci_metrics(runs, jobs),
    }
