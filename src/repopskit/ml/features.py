"""Per-test features and the rule label from test results. Pure: no I/O, no randomness."""

from __future__ import annotations

import statistics
from collections import defaultdict
from dataclasses import dataclass
from typing import NamedTuple


class ResultRecord(NamedTuple):
    """One test outcome. Commit order is run_id order (one CI run per commit)."""

    run_id: int
    attempt: int
    test_id: str
    outcome: str  # passed / failed / skipped
    duration_s: float


FEATURE_NAMES = (
    "fail_rate",
    "first_attempt_fail_rate",
    "all_attempts_failed_frac",
    "duration_cv",
)


@dataclass(frozen=True)
class TestFeatures:
    __test__ = False
    commits: int
    attempts: int
    failed_attempts: int
    mixed_commits: int  # commits where the test both passed and failed (the rule signal)
    rerun_failures: int  # failed attempts followed by another attempt of the same run
    fail_rate: float
    first_attempt_fail_rate: float
    commits_with_failure_frac: float
    all_attempts_failed_frac: float
    duration_cv: float  # std / mean of duration_s; 0 when the mean is 0

    def vector(self) -> list[float]:
        """Model inputs. commits_with_failure_frac is left out: with all_attempts_failed_frac it
        gives mixed_commits / commits exactly, which is the rule label.
        """
        return [
            self.fail_rate,
            self.first_attempt_fail_rate,
            self.all_attempts_failed_frac,
            self.duration_cv,
        ]


def _executed(records: list[ResultRecord]) -> list[ResultRecord]:
    return [r for r in records if r.outcome in ("passed", "failed")]


def _by_test_and_run(
    records: list[ResultRecord],
) -> dict[str, dict[int, list[ResultRecord]]]:
    grouped: dict[str, dict[int, list[ResultRecord]]] = defaultdict(lambda: defaultdict(list))
    for r in _executed(records):
        grouped[r.test_id][r.run_id].append(r)
    for runs in grouped.values():
        for attempts in runs.values():
            attempts.sort(key=lambda r: r.attempt)
    return grouped


def rule_flaky(records: list[ResultRecord], min_runs: int) -> dict[str, bool]:
    """Rule label: a commit with both pass and fail. Tests on < min_runs commits are omitted."""
    out: dict[str, bool] = {}
    for test_id, runs in _by_test_and_run(records).items():
        if len(runs) < min_runs:
            continue
        out[test_id] = any({r.outcome for r in a} == {"passed", "failed"} for a in runs.values())
    return out


def compute_features(records: list[ResultRecord]) -> dict[str, TestFeatures]:
    feats: dict[str, TestFeatures] = {}
    for test_id, runs in _by_test_and_run(records).items():
        attempts = [r for a in runs.values() for r in a]
        failed = [r for r in attempts if r.outcome == "failed"]
        n = len(runs)
        durations = [r.duration_s for r in attempts]
        mean = statistics.fmean(durations)
        feats[test_id] = TestFeatures(
            commits=n,
            attempts=len(attempts),
            failed_attempts=len(failed),
            mixed_commits=sum(
                {r.outcome for r in a} == {"passed", "failed"} for a in runs.values()
            ),
            rerun_failures=sum(
                r.outcome == "failed" and r is not a[-1] for a in runs.values() for r in a
            ),
            fail_rate=len(failed) / len(attempts),
            first_attempt_fail_rate=sum(a[0].outcome == "failed" for a in runs.values()) / n,
            commits_with_failure_frac=sum(
                any(r.outcome == "failed" for r in a) for a in runs.values()
            )
            / n,
            all_attempts_failed_frac=sum(
                all(r.outcome == "failed" for r in a) for a in runs.values()
            )
            / n,
            duration_cv=statistics.pstdev(durations) / mean if mean > 0 else 0.0,
        )
    return feats
