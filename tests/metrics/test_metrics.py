"""Hand-computed expectations on tiny data."""

from datetime import datetime, timedelta

from repopskit.metrics import dora
from repopskit.metrics.ci_metrics import ci_metrics
from repopskit.metrics.pr_metrics import pr_metrics
from repopskit.metrics.types import Job, Pull, Release, Run

T0 = datetime(2026, 1, 1)


def h(n: float) -> datetime:
    return T0 + timedelta(hours=n)


def run(i: int, at: float, concl: str, branch="main", attempt=1, start=None) -> Run:
    return Run(i, "ci", branch, attempt, concl, h(at), h(start) if start is not None else None)


def test_deployment_frequency() -> None:
    assert dora.deployment_frequency([Release("a", T0)] * 6, 14) == 3.0
    assert dora.deployment_frequency([], 0) == 0.0


def test_lead_time_median() -> None:
    pulls = [
        Pull("closed", False, h(0), None, h(2), 1),
        Pull("closed", False, h(0), None, h(10), 1),
    ]
    rel = [Release("v1", h(6)), Release("v2", h(30))]
    # PR1: 6-2 = 4h; PR2: 30-10 = 20h; median = 12
    assert dora.lead_time_hours(pulls, rel) == 12
    assert dora.lead_time_hours([Pull("open", False, h(0), None, None, 1)], rel) is None


def test_change_failure_rate() -> None:
    rel = [
        Release("v1", h(0)),
        Release("v1.1-hotfix", h(24)),  # fails v1 (within 7d)
        Release("v2", h(24 * 20)),
        Release("v3", h(24 * 30)),
        Release("revert-v3", h(24 * 39)),  # 9d after v3: outside window
    ]
    # failed: v1 only -> 1/5
    assert dora.change_failure_rate(rel) == 0.2
    assert dora.change_failure_rate([]) is None


def test_time_to_restore() -> None:
    runs = [
        run(1, 0, "success"),
        run(2, 10, "failure"),
        run(3, 12, "failure"),  # consecutive: still counts from 10
        run(4, 14, "success"),  # 4h
        run(5, 20, "failure"),
        run(6, 30, "success"),  # 10h
        run(7, 25, "failure", branch="feature"),  # ignored
    ]
    assert dora.time_to_restore_hours(runs, "main") == 7
    assert dora.time_to_restore_hours([run(1, 0, "success")], "main") is None


def test_pr_metrics() -> None:
    now = h(100)
    pulls = [
        Pull("closed", False, h(0), h(2), h(10), 10),
        Pull("closed", True, h(0), h(4), h(20), 30),
        Pull("open", False, h(40), None, None, 20),  # 60h old -> stale
        Pull("open", False, h(90), None, None, 50),  # 10h old
    ]
    m = pr_metrics(pulls, now, 48)
    assert m["count"] == 4 and m["merged"] == 2 and m["stale_open"] == 1
    assert m["bot_share"] == 0.25
    assert m["median_time_to_first_review_h"] == 3
    assert m["median_cycle_time_h"] == 15
    assert m["median_size"] == 25
    assert pr_metrics([], now)["median_size"] is None


def test_ci_metrics() -> None:
    runs = [
        run(1, 0, "success", start=0.5),
        run(2, 1, "failure", start=1.25),
        run(3, 2, "failure", attempt=2),
        run(4, 3, "cancelled"),
    ]
    jobs = [Job("t", h(0), h(0.5)), Job("t", h(1), h(2)), Job("lint", h(0), None)]
    m = ci_metrics(runs, jobs)
    assert m["success_rate"] == 1 / 3  # cancelled excluded
    assert m["retry_rate"] == 0.25
    assert m["median_queue_s"] == (1800 + 900) / 2
    assert m["median_job_duration_s"] == {"t": (1800 + 3600) / 2}
