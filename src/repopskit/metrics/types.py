"""Plain inputs for the pure metric functions (naive-UTC datetimes, as stored)."""

from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class Run:
    id: int
    workflow: str
    branch: str | None
    attempt: int
    conclusion: str | None
    created_at: datetime
    run_started_at: datetime | None


@dataclass(frozen=True)
class Job:
    name: str
    started_at: datetime | None
    completed_at: datetime | None


@dataclass(frozen=True)
class Pull:
    state: str
    is_bot: bool
    created_at: datetime
    first_review_at: datetime | None
    merged_at: datetime | None
    size: int  # additions + deletions


@dataclass(frozen=True)
class Release:
    tag: str
    created_at: datetime
