"""Gather the numbers the digest and dashboard show: DB metrics, flaky ranking, friction."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy.exc import SQLAlchemyError

from repopskit.config import Settings
from repopskit.errors import MLError
from repopskit.friction.load import load_history
from repopskit.friction.miner import Finding, mine
from repopskit.metrics.report import build_report
from repopskit.ml.flaky import FlakyFinding, analyze
from repopskit.ml.load import load_records
from repopskit.store import open_session


@dataclass(frozen=True)
class Collected:
    metrics: dict[str, Any]
    flaky: list[FlakyFinding] | None
    findings: list[Finding] | None
    notes: list[str] = field(default_factory=list)


def collect(cfg: Settings, now: datetime, fixtures: Path | None) -> Collected:
    """`now` must be timezone-aware. Raises MLError/FrictionError on unreadable input."""
    notes: list[str] = []
    try:
        with open_session(cfg.metrics.db_path) as s:
            metrics = build_report(
                s,
                cfg.metrics,
                now.astimezone(UTC).replace(tzinfo=None),
                cfg.friction.stale_pr_hours,
            )
            records = load_records(s)
    except (OSError, SQLAlchemyError) as e:
        raise MLError(f"cannot read database {cfg.metrics.db_path}: {e}") from e
    flaky = analyze(records, cfg.flaky).findings if records else None
    if not records:
        notes.append("No test results in the database; flaky section skipped.")
    findings = mine(load_history(fixtures), cfg.friction, now) if fixtures else None
    return Collected(metrics, flaky, findings, notes)
