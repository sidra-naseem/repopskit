"""Read a generated history directory (pulls, reviews, runs, jobs JSON) into records."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any

from repopskit.errors import FrictionError
from repopskit.friction.types import History, JobRec, PrRec, RunRec


def _dt(value: str | None) -> datetime | None:
    return datetime.fromisoformat(value.replace("Z", "+00:00")) if value else None


def _read(directory: Path, name: str) -> Any:
    try:
        return json.loads((directory / name).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as e:
        raise FrictionError(f"cannot read {directory / name}: {e}") from e


def load_history(directory: Path) -> History:
    """`files` per PR comes from the generator's pulls.json; the live PR-files endpoint is
    not recorded in docs/external-apis.md (TODO(verify)), so there is no live loader yet."""
    try:
        pulls = _read(directory, "pulls.json")
        reviews = _read(directory, "reviews.json")
        runs = _read(directory, "runs.json")["workflow_runs"]
        jobs = _read(directory, "jobs.json")
        prs = tuple(
            PrRec(
                number=int(p["number"]),
                title=str(p.get("title", "")),
                author=str((p.get("user") or {}).get("login", "")),
                is_bot=(p.get("user") or {}).get("type") == "Bot",
                state=str(p.get("state", "")),
                created_at=_dt(p["created_at"]) or datetime.min,
                review_count=len(reviews.get(str(p["number"]), [])),
                lines=(
                    int(p["additions"]) + int(p["deletions"])
                    if "additions" in p and "deletions" in p
                    else None
                ),
                files=tuple(p.get("files", ())),
            )
            for p in pulls
        )
        run_recs = tuple(
            RunRec(
                int(r["id"]),
                str(r.get("name", "")),
                str(r.get("head_sha", "")),
                int(r.get("run_attempt", 1)),
                r.get("conclusion"),
                _dt(r["created_at"]) or datetime.min,
                _dt(r.get("run_started_at")),
            )
            for r in runs
        )
        job_recs = tuple(
            JobRec(
                int(rid),
                str(j.get("name", "")),
                _dt(j.get("started_at")),
                _dt(j.get("completed_at")),
            )
            for rid, blob in jobs.items()
            for j in blob.get("jobs", [])
        )
    except (KeyError, TypeError, ValueError, AttributeError) as e:
        raise FrictionError(f"malformed history in {directory}: {e}") from e
    return History(prs, run_recs, job_recs)
