"""Builders for friction/traffic tests (in-memory records, no I/O)."""

from datetime import UTC, datetime, timedelta

from repopskit.friction.types import History, JobRec, PrRec, RunRec

NOW = datetime(2026, 12, 1, 12, 0, tzinfo=UTC)


def pr(number: int, *, age_h: float = 1.0, state: str = "open", reviews: int = 0,
       author: str = "ana", bot: bool = False, title: str = "feat: x",
       files: tuple[str, ...] = ("app/a.py",), lines: int | None = 10) -> PrRec:  # fmt: skip
    return PrRec(number, title, author, bot, state, NOW - timedelta(hours=age_h),
                 reviews, lines, files)  # fmt: skip


def run(
    i: int, *, attempt: int = 1, queue_min: float = 0.5, sha: str = "", wf: str = "ci"
) -> RunRec:
    created = NOW - timedelta(days=1, minutes=i)
    return RunRec(i, wf, sha or f"s{i}", attempt, "success", created,
                  created + timedelta(minutes=queue_min))  # fmt: skip


def job(run_id: int, name: str = "test", minutes: float = 2.0) -> JobRec:
    start = NOW - timedelta(days=1)
    return JobRec(run_id, name, start, start + timedelta(minutes=minutes))


def history(prs: list[PrRec] | None = None, runs: list[RunRec] | None = None,
            jobs: list[JobRec] | None = None) -> History:  # fmt: skip
    return History(tuple(prs or ()), tuple(runs or ()), tuple(jobs or ()))
