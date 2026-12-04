"""DORA proxies. These are approximations, not the official DORA measures.

- Deployment frequency: releases per week in the window (a release is the deployment proxy).
- Lead time: merged_at of a PR -> created_at of the first release at or after it; median hours.
- Change failure rate: releases followed, within `failure_window_days`, by a release whose tag
  matches `failure_pattern` (default hotfix|revert), divided by all releases.
- Time to restore: a failed run on the default branch -> next successful run on that branch;
  median hours. Consecutive failures count once, from the first failure.
"""

import re
from datetime import datetime, timedelta
from statistics import median

from repopskit.metrics.types import Pull, Release, Run


def _hours(a: datetime, b: datetime) -> float:
    return (b - a).total_seconds() / 3600


def deployment_frequency(releases: list[Release], window_days: int) -> float:
    return len(releases) / (window_days / 7) if window_days > 0 else 0.0


def lead_time_hours(pulls: list[Pull], releases: list[Release]) -> float | None:
    times = sorted(r.created_at for r in releases)
    out = []
    for p in pulls:
        if p.merged_at is None:
            continue
        nxt = next((t for t in times if t >= p.merged_at), None)
        if nxt is not None:
            out.append(_hours(p.merged_at, nxt))
    return median(out) if out else None


def change_failure_rate(
    releases: list[Release], failure_pattern: str = "hotfix|revert", window_days: int = 7
) -> float | None:
    if not releases:
        return None
    rel = sorted(releases, key=lambda r: r.created_at)
    rx = re.compile(failure_pattern, re.IGNORECASE)
    limit = timedelta(days=window_days)
    failed = sum(
        1
        for i, r in enumerate(rel)
        if any(
            rx.search(n.tag) and timedelta(0) < n.created_at - r.created_at <= limit
            for n in rel[i + 1 :]
        )
    )
    return failed / len(rel)


def time_to_restore_hours(runs: list[Run], default_branch: str) -> float | None:
    seq = sorted((r for r in runs if r.branch == default_branch), key=lambda r: r.created_at)
    out: list[float] = []
    failed_at: datetime | None = None
    for r in seq:
        if r.conclusion == "failure" and failed_at is None:
            failed_at = r.created_at
        elif r.conclusion == "success" and failed_at is not None:
            out.append(_hours(failed_at, r.created_at))
            failed_at = None
    return median(out) if out else None
