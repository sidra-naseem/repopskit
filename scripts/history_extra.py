# ruff: noqa: E501
"""Additive synthetic CI data for gen_history: per-test results, a `build` workflow, P10.

Why a separate module and its own RNG: gen_history's existing outputs (runs, jobs, PRs,
reviews, P6-P9, commit SHAs) must stay byte-identical, so nothing here draws from the
generator's main random stream. The flaky probabilities are synthetic assumptions
(ADR-022), fixed up front and never tuned after looking at results.
Durations are seconds. Attempt-level failures exist only in `test_results`; the old
ci jobs stay all-success and do not reflect test failures.
"""

from __future__ import annotations

import random
import re
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

REG = "tests/test_regressions.py"
FLAKY: dict[str, tuple[str, float]] = {
    f"{REG}::test_updated_at_same_second_after_status_change": ("time", 0.15),
    f"{REG}::test_status_names_listed_in_order": ("ordering", 0.20),
    f"{REG}::test_orders_start_empty": ("shared_state", 0.10),
    f"{REG}::test_upstream_latency_within_budget": ("random", 0.25),
}
# Real OrderTrack node ids (planted by scripts/plant_problems.py) used as hard negatives.
STABLE_FAILING = [
    "tests/test_orders_bulk.py::test_bulk_filter_created",
    "tests/test_forms.py::test_read_form_body_urlencoded",
]
SINGLE_COMMIT_FAILING = "tests/test_state_machine.py::test_invalid_transition_message"
SINGLE_COMMIT_INDEX = 14  # commit index (0-based) whose run fails in all attempts
MAX_ATTEMPTS = 3

BUILD_RUNS = 40
BUILD_SLOW_START = 24  # first slow run index
BUILD_SLOW_LEN = 8
BUILD_SLOW_FACTOR = 3.0
BUILD_SPIKE_INDEX = 12  # transient single-run spike, hard negative
BUILD_NOISE = 0.10
BUILD_BASE_SECONDS = {"install": 68.0, "test": 50.0, "package": 11.0}
BUILD_RUN_ID_BASE = 2000

_TEST_DEF = re.compile(r"^def (test_\w+)\(", re.M)


def stable_test_ids(source: Path) -> list[str]:
    """Node ids (file::function) of the clean app's tests, sorted; empty if no tests dir."""
    tests = source / "tests"
    ids: list[str] = []
    if tests.is_dir():
        for path in sorted(tests.glob("test_*.py")):
            text = path.read_text(encoding="utf-8")
            ids += [f"tests/{path.name}::{m}" for m in _TEST_DEF.findall(text)]
    excluded = set(FLAKY) | set(STABLE_FAILING) | {SINGLE_COMMIT_FAILING}
    return [i for i in ids if i not in excluded]


def build_test_results(
    seed: int, commits: list[dict[str, Any]], run_id_of: dict[int, int], stable_ids: list[str]
) -> list[dict[str, Any]]:
    rng = random.Random(f"test_results:{seed}")
    assert len(commits) < 1000, "ci run ids are 1000 + commit number"
    all_ids = sorted(FLAKY) + STABLE_FAILING + [SINGLE_COMMIT_FAILING] + stable_ids
    rows: list[dict[str, Any]] = []
    for c in commits:
        run_id = run_id_of[c["number"]]
        for attempt in range(1, MAX_ATTEMPTS + 1):
            failed_any = False
            for test_id in all_ids:
                if test_id in FLAKY:
                    failed = rng.random() < FLAKY[test_id][1]
                elif test_id in STABLE_FAILING:
                    failed = True
                elif test_id == SINGLE_COMMIT_FAILING:
                    failed = c["index"] == SINGLE_COMMIT_INDEX
                else:
                    failed = False
                failed_any = failed_any or failed
                rows.append(
                    {
                        "run_id": run_id,
                        "run_attempt": attempt,
                        "test_id": test_id,
                        "outcome": "failed" if failed else "passed",
                        "duration_s": round(rng.uniform(0.01, 0.3), 3),
                    }
                )
            if not failed_any:
                break
    return rows


def build_workflow(
    seed: int, start: datetime, last: datetime, iso: Any
) -> tuple[list[dict[str, Any]], dict[str, list[dict[str, Any]]]]:
    """40 runs of a synthetic `build` workflow; see module docstring for the planted shape."""
    rng = random.Random(f"build:{seed}")
    step = (last - start) / BUILD_RUNS
    runs: list[dict[str, Any]] = []
    jobs: dict[str, list[dict[str, Any]]] = {}
    slow = range(BUILD_SLOW_START, BUILD_SLOW_START + BUILD_SLOW_LEN)
    for k in range(BUILD_RUNS):
        run_id = BUILD_RUN_ID_BASE + k
        started = start + step * k
        cursor = started
        run_jobs = []
        for name, base in BUILD_BASE_SECONDS.items():
            secs = base * (1 + rng.uniform(-BUILD_NOISE, BUILD_NOISE))
            if name == "test" and (k in slow or k == BUILD_SPIKE_INDEX):
                secs *= BUILD_SLOW_FACTOR
            end = cursor + timedelta(seconds=round(secs))
            run_jobs.append(
                {
                    "id": run_id * 10 + len(run_jobs),
                    "name": name,
                    "status": "completed",
                    "conclusion": "success",
                    "started_at": iso(cursor),
                    "completed_at": iso(end),
                }
            )
            cursor = end
        jobs[str(run_id)] = run_jobs
        runs.append(
            {
                "id": run_id,
                "name": "build",
                "head_sha": f"@index:{k}",
                "run_attempt": 1,
                "event": "push",
                "status": "completed",
                "conclusion": "success",
                "created_at": iso(started),
                "run_started_at": iso(started),
                "updated_at": iso(cursor),
            }
        )
    return runs, jobs


def p10_entry(seed: int, end_iso: str) -> dict[str, Any]:
    return {
        "id": "P10",
        "kind": "ci_slowdown",
        "location": ["fixtures/build_runs.json", "fixtures/build_jobs.json"],
        "expected_module": "anomaly",
        "expected_detection": "The `test` job of workflow `build` is flagged slow on the planted run window; the single spike is not.",
        "how_to_verify": "details.slow_run_ids are the runs whose `test` job is about 3x the others; details.spike_run_id is one transient run.",
        "details": {
            "seed": seed,
            "end_date": end_iso,
            "workflow": "build",
            "job": "test",
            "slow_run_ids": [
                BUILD_RUN_ID_BASE + BUILD_SLOW_START + i for i in range(BUILD_SLOW_LEN)
            ],
            "slow_factor": BUILD_SLOW_FACTOR,
            "spike_run_id": BUILD_RUN_ID_BASE + BUILD_SPIKE_INDEX,
            "noise_fraction": BUILD_NOISE,
            "run_count": BUILD_RUNS,
        },
    }


def test_history_truth(run_ids: list[int]) -> dict[str, Any]:
    """Labels for the flaky eval. Kept in ground_truth.json only (detection is blind)."""
    return {
        "synthetic": True,
        "adr": "ADR-022",
        "run_ids": run_ids,
        "flaky": [
            {"test_id": t, "cause": cause, "fail_probability": p}
            for t, (cause, p) in sorted(FLAKY.items())
        ],
        "stable_failing": STABLE_FAILING,
        "single_commit_failing": {
            "test_id": SINGLE_COMMIT_FAILING,
            "commit_index": SINGLE_COMMIT_INDEX,
        },
    }
