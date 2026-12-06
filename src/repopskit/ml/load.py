"""Loaders for the ML layer: store rows and fixture files to plain records."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from repopskit.errors import MLError
from repopskit.ml.anomaly import JobSample
from repopskit.ml.features import ResultRecord
from repopskit.store.db import TestResultIn, TestResultRow


def load_test_results_file(path: Path) -> list[TestResultIn]:
    """Read fixtures/test_results.json ({"test_results": [...]})."""
    data = _read_json(path)
    return [TestResultIn.model_validate(r) for r in data.get("test_results", [])]


def load_records(s: Session) -> list[ResultRecord]:
    rows = s.scalars(
        select(TestResultRow).order_by(TestResultRow.run_id, TestResultRow.run_attempt)
    )
    return [ResultRecord(r.run_id, r.run_attempt, r.test_id, r.outcome, r.duration_s) for r in rows]


def load_job_samples(runs_file: Path, jobs_file: Path) -> list[JobSample]:
    """Join runs and jobs; chronological by run start, then job start. Seconds per job."""
    runs = _read_json(runs_file).get("workflow_runs", [])
    jobs = _read_json(jobs_file)
    out: list[tuple[str, str, JobSample]] = []
    for run in runs:
        for job in jobs.get(str(run.get("id")), {}).get("jobs", []):
            start, end = job.get("started_at"), job.get("completed_at")
            if not start or not end:
                continue
            secs = (_ts(end) - _ts(start)).total_seconds()
            sample = JobSample(str(run.get("name", "")), str(job["name"]), int(run["id"]), secs)
            out.append((str(run.get("run_started_at", "")), start, sample))
    out.sort(key=lambda t: (t[0], t[1]))
    return [t[2] for t in out]


def flaky_truth(planted_problems: Path) -> set[str]:
    """Test ids of P4 in planted_problems.json (its location entries)."""
    for p in _read_json(planted_problems).get("problems", []):
        if p.get("id") == "P4":
            return {str(loc) for loc in p.get("location", [])}
    raise MLError(f"no P4 in {planted_problems}")


def p10_truth(ground_truth: Path) -> dict[str, Any]:
    """P10 details from the generator's fixtures/ground_truth.json."""
    for p in _read_json(ground_truth).get("problems", []):
        if p.get("id") == "P10":
            details: dict[str, Any] = p["details"]
            return details
    raise MLError(f"no P10 in {ground_truth}")


def _ts(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def _read_json(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as e:
        raise MLError(f"cannot read {path}: {e}") from e
    if not isinstance(data, dict):
        raise MLError(f"{path}: top level must be an object")
    return data
