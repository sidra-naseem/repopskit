"""Plain records the friction and traffic logic works on (loaded from fixtures or GitHub)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class PrRec:
    number: int
    title: str
    author: str
    is_bot: bool
    state: str
    created_at: datetime
    review_count: int
    lines: int | None  # additions + deletions; None when the source does not say
    files: tuple[str, ...]


@dataclass(frozen=True)
class RunRec:
    id: int
    workflow: str
    head_sha: str
    attempt: int
    conclusion: str | None
    created_at: datetime
    run_started_at: datetime | None


@dataclass(frozen=True)
class JobRec:
    run_id: int
    name: str
    started_at: datetime | None
    completed_at: datetime | None


@dataclass(frozen=True)
class History:
    prs: tuple[PrRec, ...]
    runs: tuple[RunRec, ...]
    jobs: tuple[JobRec, ...]
