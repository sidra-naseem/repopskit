import pytest

from repopskit.config import FrictionSettings
from repopskit.friction.miner import mine
from tests.friction.helpers import NOW, history, job, pr, run

CFG = FrictionSettings()  # stale 48h, retry 0.2, min_runs 5, slow 10 min, queue 5 min


def kinds(h, cfg=CFG):  # type: ignore[no-untyped-def]
    return [(f.kind, f.key) for f in mine(h, cfg, NOW)]


@pytest.mark.parametrize(
    ("age_h", "flagged"), [(47.9, False), (48.0, False), (48.1, True), (200.0, True)]
)
def test_stale_pr_boundary_is_strictly_over_the_threshold(age_h: float, flagged: bool) -> None:
    got = kinds(history(prs=[pr(7, age_h=age_h)]))
    assert (("stale_pr", "7") in got) is flagged


def test_stale_pr_ignores_reviewed_closed_and_bot_prs() -> None:
    h = history(
        prs=[
            pr(1, age_h=300, reviews=1),
            pr(2, age_h=300, state="closed"),
            pr(3, age_h=300, author="b[bot]", bot=True),
        ]
    )
    assert kinds(h) == []


def test_stale_pr_carries_numeric_evidence_and_ids() -> None:
    (f,) = mine(history(prs=[pr(36, age_h=144)]), CFG, NOW)
    assert f.ids == (36,) and f.evidence["age_hours"] == 144.0 and f.evidence["reviews"] == 0
    assert f.severity == "high" and f.proposed_fix  # 144h >= 5 days


def test_stale_pr_severity_medium_between_threshold_and_five_days() -> None:
    (f,) = mine(history(prs=[pr(5, age_h=60)]), CFG, NOW)
    assert f.severity == "medium"


def _runs(total: int, retried: int):  # type: ignore[no-untyped-def]
    runs = [run(i, attempt=2 if i <= retried else 1) for i in range(1, total + 1)]
    jobs = [job(r.id, "test") for r in runs]
    return runs, jobs


@pytest.mark.parametrize(
    ("total", "retried", "flagged"),
    [(10, 2, False), (10, 3, True), (4, 4, False), (5, 5, True), (35, 10, True)],
)
def test_retry_rate_needs_min_runs_and_more_than_threshold(
    total: int, retried: int, flagged: bool
) -> None:
    runs, jobs = _runs(total, retried)
    got = kinds(history(runs=runs, jobs=jobs))
    assert (("retried_job", "ci/test") in got) is flagged


def test_retry_finding_evidence_lists_run_ids_and_rate() -> None:
    runs, jobs = _runs(35, 10)
    (f,) = [x for x in mine(history(runs=runs, jobs=jobs), CFG, NOW) if x.kind == "retried_job"]
    assert f.evidence["retried"] == 10 and f.evidence["executions"] == 35
    assert f.evidence["rate"] == round(10 / 35, 3)
    assert f.ids == tuple(range(1, 11))


def test_jobs_rerun_together_collapse_into_one_workflow_finding() -> None:
    runs = [run(i, attempt=2 if i <= 3 else 1) for i in range(1, 11)]
    jobs = [job(r.id, n) for r in runs for n in ("install", "test")]
    found = [f for f in mine(history(runs=runs, jobs=jobs), CFG, NOW) if f.kind == "retried_job"]
    assert [f.key for f in found] == ["ci/*"]
    assert found[0].evidence["jobs"] == "install,test"


@pytest.mark.parametrize(("minutes", "flagged"), [(9.9, False), (10.0, True), (25.0, True)])
def test_slow_job_uses_the_median_duration(minutes: float, flagged: bool) -> None:
    runs = [run(i) for i in range(1, 8)]
    jobs = [job(r.id, "build", minutes) for r in runs]
    assert (("slow_job", "ci/build") in kinds(history(runs=runs, jobs=jobs))) is flagged


def test_one_slow_outlier_does_not_make_a_slow_job() -> None:
    runs = [run(i) for i in range(1, 8)]
    jobs = [job(r.id, "build", 60.0 if r.id == 1 else 2.0) for r in runs]
    assert kinds(history(runs=runs, jobs=jobs)) == []


def test_slow_job_needs_min_runs() -> None:
    runs = [run(i) for i in range(1, 4)]
    assert kinds(history(runs=runs, jobs=[job(r.id, "b", 30) for r in runs])) == []


@pytest.mark.parametrize(("queue", "flagged"), [(4.9, False), (5.0, True), (12.0, True)])
def test_long_queue_uses_the_median_wait(queue: float, flagged: bool) -> None:
    runs = [run(i, queue_min=queue) for i in range(1, 8)]
    assert (("long_queue", "ci") in kinds(history(runs=runs))) is flagged


def test_findings_are_ordered_by_severity_then_kind_and_deterministic() -> None:
    h = history(prs=[pr(1, age_h=60), pr(2, age_h=200)])
    a = mine(h, CFG, NOW)
    assert [f.key for f in a] == ["2", "1"] and a == mine(h, CFG, NOW)


def test_every_finding_has_numeric_evidence_and_ids() -> None:
    runs, jobs = _runs(10, 5)
    runs = [r for r in runs]
    for f in mine(history(prs=[pr(9, age_h=100)], runs=runs, jobs=jobs), CFG, NOW):
        assert f.ids and f.evidence and f.proposed_fix
        assert any(isinstance(v, int | float) for v in f.evidence.values())


def test_same_job_name_in_two_workflows_is_not_merged() -> None:
    runs = [run(i, wf="a" if i % 2 else "b") for i in range(1, 15)]
    jobs = [job(r.id, "build", 30.0 if r.workflow == "a" else 1.0) for r in runs]
    assert kinds(history(runs=runs, jobs=jobs)) == [("slow_job", "a/build")]
