import random

import pytest

from repopskit.config import AnomalySettings
from repopskit.ml.anomaly import JobSample, detect, robust_z

CFG = AnomalySettings(window_runs=20, threshold=3.5, min_history=8, sustained_runs=3)


def series(values: list[float]) -> list[JobSample]:
    return [JobSample("w", "test", i, v) for i, v in enumerate(values)]


def flagged_ids(values: list[float]) -> list[int]:
    return [s.run_id for s in detect(series(values), CFG) if s.flagged]


def test_robust_z_hand_computed() -> None:
    window = [10.0, 11.0, 9.0, 10.0, 12.0]  # median 10, abs dev [0,1,1,0,2] -> MAD 1
    assert robust_z(16.0, window) == pytest.approx(0.6745 * 6)


def test_robust_z_is_zero_for_the_median() -> None:
    assert robust_z(10.0, [9.0, 10.0, 11.0]) == 0.0


def test_constant_history_flags_any_increase_without_dividing_by_zero() -> None:
    assert robust_z(11.0, [10.0] * 10) > CFG.threshold
    assert robust_z(10.0, [10.0] * 10) == 0.0


def test_seeded_noise_series_is_not_flagged() -> None:
    rng = random.Random(3)
    values = [50 * (1 + rng.uniform(-0.1, 0.1)) for _ in range(40)]
    assert flagged_ids(values) == []


def test_every_run_of_a_three_x_slowdown_is_flagged_and_sustained() -> None:
    rng = random.Random(4)
    values = [50 * (1 + rng.uniform(-0.1, 0.1)) for _ in range(40)]
    for i in range(24, 32):
        values[i] *= 3
    scored = detect(series(values), CFG)
    planted = [s for s in scored if 24 <= s.run_id < 32]
    assert all(s.flagged and s.sustained for s in planted)


def test_single_spike_is_flagged_but_not_sustained() -> None:
    values = [50.0 + (i % 5) for i in range(30)]
    values[12] *= 3
    scored = {s.run_id: s for s in detect(series(values), CFG)}
    assert scored[12].flagged and not scored[12].sustained


def test_speedups_are_not_flagged() -> None:
    values = [50.0 + (i % 5) for i in range(30)]
    values[20] = 5.0
    assert 20 not in flagged_ids(values)


def test_runs_before_min_history_are_not_scored() -> None:
    scored = detect(series([10.0] * 20), CFG)
    assert [s.run_id for s in scored][0] == CFG.min_history


def test_series_are_scored_independently_per_workflow_and_job() -> None:
    a = [JobSample("w1", "test", i, 10.0 + (i % 3)) for i in range(20)]
    b = [JobSample("w2", "test", i, 100.0 + (i % 3)) for i in range(20)]
    assert [s for s in detect(a + b, CFG) if s.flagged] == []
