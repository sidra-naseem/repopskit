"""CI metrics from runs and jobs."""

from statistics import median
from typing import Any

from repopskit.metrics.types import Job, Run


def ci_metrics(runs: list[Run], jobs: list[Job]) -> dict[str, Any]:
    done = [r for r in runs if r.conclusion in ("success", "failure")]
    queue = [
        (r.run_started_at - r.created_at).total_seconds()
        for r in runs
        if r.run_started_at is not None
    ]
    durations: dict[str, list[float]] = {}
    for j in jobs:
        if j.started_at and j.completed_at:
            durations.setdefault(j.name, []).append((j.completed_at - j.started_at).total_seconds())
    return {
        "runs": len(runs),
        "success_rate": (sum(r.conclusion == "success" for r in done) / len(done))
        if done
        else None,
        "retry_rate": (sum(r.attempt > 1 for r in runs) / len(runs)) if runs else None,
        "median_queue_s": median(queue) if queue else None,
        "median_job_duration_s": {k: median(v) for k, v in sorted(durations.items())},
    }
