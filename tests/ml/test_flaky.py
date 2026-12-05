import random

import pytest

from repopskit.config import FlakySettings
from repopskit.errors import MLError
from repopskit.ml.evaluate import evaluate_flaky, prf
from repopskit.ml.features import ResultRecord
from repopskit.ml.flaky import analyze, split_by_commit

CFG = FlakySettings(min_runs=3)
FLAKY = {"t::flaky1": 0.3, "t::flaky2": 0.2}
STABLE_FAIL = "t::broken"


def synth(seed: int = 1, commits: int = 30) -> list[ResultRecord]:
    rng = random.Random(seed)
    names = [*FLAKY, STABLE_FAIL] + [f"t::ok{i}" for i in range(8)]
    out: list[ResultRecord] = []
    for run in range(1, commits + 1):
        for attempt in (1, 2, 3):
            any_fail = False
            for n in names:
                failed = n == STABLE_FAIL or (n in FLAKY and rng.random() < FLAKY[n])
                any_fail = any_fail or failed
                out.append(ResultRecord(run, attempt, n, "failed" if failed else "passed", 0.1))
            if not any_fail:
                break
    return out


def test_split_is_by_commit_not_by_row() -> None:
    train, test = split_by_commit(synth(), 0.6)
    assert {r.run_id for r in train}.isdisjoint({r.run_id for r in test})
    assert max(r.run_id for r in train) < min(r.run_id for r in test)
    assert len({r.run_id for r in train}) == 18


def test_split_needs_both_sides() -> None:
    with pytest.raises(MLError):
        split_by_commit([ResultRecord(1, 1, "a", "passed", 0.1)], 0.6)


def test_classifier_is_deterministic_for_a_seed() -> None:
    a = analyze(synth(), CFG)
    b = analyze(synth(), CFG)
    assert [(f.test_id, f.probability) for f in a.findings] == [
        (f.test_id, f.probability) for f in b.findings
    ]


def test_findings_are_ranked_by_wasted_minutes_then_probability() -> None:
    report = analyze(synth(), CFG)
    keys = [(-f.wasted_minutes, -f.probability, f.test_id) for f in report.findings]
    assert keys == sorted(keys)
    assert report.findings[0].wasted_minutes > 0


def test_wasted_minutes_use_the_configured_attempt_cost() -> None:
    cheap = analyze(synth(), FlakySettings(min_runs=3, attempt_minutes=1.0))
    dear = analyze(synth(), FlakySettings(min_runs=3, attempt_minutes=4.0))
    by_id = {f.test_id: f.wasted_minutes for f in cheap.findings}
    for f in dear.findings:
        assert f.wasted_minutes == pytest.approx(4 * by_id[f.test_id])


def test_classifier_needs_both_classes_in_training() -> None:
    clean = [ResultRecord(r, 1, f"t{i}", "passed", 0.1) for r in range(1, 11) for i in range(3)]
    with pytest.raises(MLError):
        analyze(clean, CFG)


def test_prf_hand_computed() -> None:
    m = prf(predicted={"a", "b", "c"}, truth={"a", "b", "d"})
    assert (m.tp, m.fp, m.fn) == (2, 1, 1)
    assert m.precision == pytest.approx(2 / 3)
    assert m.recall == pytest.approx(2 / 3)
    assert m.f1 == pytest.approx(2 / 3)


def test_prf_zero_division_is_zero_not_error() -> None:
    m = prf(predicted=set(), truth={"a"})
    assert (m.precision, m.recall, m.f1) == (0.0, 0.0, 0.0)


def test_evaluate_reports_rule_classifier_and_observed_counts() -> None:
    ev = evaluate_flaky(synth(), set(FLAKY), CFG)
    assert ev.train_commits + ev.test_commits == 30
    assert set(ev.observed) == set(FLAKY)
    for obs in ev.observed.values():
        assert obs.failed_attempts > 0 and obs.attempts >= obs.commits
    assert 0.0 <= ev.rule.f1 <= 1.0 and 0.0 <= ev.classifier.f1 <= 1.0
    assert STABLE_FAIL not in ev.rule_predicted  # consistent failure is not flaky
