import pytest

from repopskit.ml.features import ResultRecord, compute_features, rule_flaky


def rec(run: int, attempt: int, test: str, outcome: str, dur: float = 0.1) -> ResultRecord:
    return ResultRecord(run, attempt, test, outcome, dur)


def test_rule_flags_a_test_that_passes_and_fails_on_the_same_commit() -> None:
    records = [rec(1, 1, "a", "failed"), rec(1, 2, "a", "passed"), rec(2, 1, "a", "passed")]
    assert rule_flaky(records, min_runs=1) == {"a": True}


@pytest.mark.parametrize(
    "outcomes",
    [
        [(1, 1, "failed"), (1, 2, "failed"), (2, 1, "passed")],  # fails on one commit only
        [(1, 1, "failed"), (2, 1, "passed")],  # pass and fail but on different commits
        [(1, 1, "passed"), (1, 2, "passed")],
    ],
)
def test_rule_does_not_flag_consistent_per_commit_outcomes(outcomes: list[tuple]) -> None:  # type: ignore[type-arg]
    records = [rec(r, a, "t", o) for r, a, o in outcomes]
    assert rule_flaky(records, min_runs=1) == {"t": False}


def test_rule_ignores_tests_seen_on_fewer_commits_than_min_runs() -> None:
    records = [rec(1, 1, "a", "failed"), rec(1, 2, "a", "passed")]
    assert rule_flaky(records, min_runs=2) == {}


def test_skipped_outcomes_do_not_count_as_pass_or_fail() -> None:
    records = [rec(1, 1, "a", "failed"), rec(1, 2, "a", "skipped")]
    assert rule_flaky(records, min_runs=1) == {"a": False}


def test_features_count_attempts_failures_and_reruns() -> None:
    records = [
        rec(1, 1, "a", "failed"),
        rec(1, 2, "a", "passed"),
        rec(2, 1, "a", "passed"),
        rec(3, 1, "a", "failed"),
        rec(3, 2, "a", "failed"),
        # run 1 and 3 have two attempts because some test failed; run 2 has one
    ]
    f = compute_features(records)["a"]
    assert (f.commits, f.attempts, f.failed_attempts) == (3, 5, 3)
    assert f.mixed_commits == 1
    assert f.rerun_failures == 2  # failed then followed by another attempt: (1,1), (3,1)
    assert f.fail_rate == pytest.approx(3 / 5)
    assert f.first_attempt_fail_rate == pytest.approx(2 / 3)
    assert f.commits_with_failure_frac == pytest.approx(2 / 3)
    assert f.all_attempts_failed_frac == pytest.approx(1 / 3)


def test_duration_cv_is_zero_for_constant_durations() -> None:
    records = [rec(1, 1, "a", "passed", 2.0), rec(2, 1, "a", "passed", 2.0)]
    assert compute_features(records)["a"].duration_cv == 0.0
