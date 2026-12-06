"""SQLite storage (SQLAlchemy 2) and idempotent ingest. All writes are upserts on natural ids."""

from datetime import UTC, datetime
from pathlib import Path

from pydantic import BaseModel
from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
    create_engine,
    select,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column

from repopskit.github.client import GitHubClient


class Base(DeclarativeBase):
    pass


class Repo(Base):
    __tablename__ = "repos"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    full_name: Mapped[str] = mapped_column(String, unique=True)


class RunRow(Base):
    __tablename__ = "workflow_runs"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)
    repo_id: Mapped[int] = mapped_column(ForeignKey("repos.id"))
    workflow_name: Mapped[str] = mapped_column(String, default="")
    head_sha: Mapped[str] = mapped_column(String, default="")
    head_branch: Mapped[str | None] = mapped_column(String, nullable=True)
    run_attempt: Mapped[int] = mapped_column(Integer, default=1)
    event: Mapped[str] = mapped_column(String, default="")
    status: Mapped[str] = mapped_column(String, default="")
    conclusion: Mapped[str | None] = mapped_column(String, nullable=True)
    created_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    run_started_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    updated_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class JobRow(Base):
    __tablename__ = "jobs"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)
    run_id: Mapped[int] = mapped_column(ForeignKey("workflow_runs.id"))
    name: Mapped[str] = mapped_column(String, default="")
    status: Mapped[str] = mapped_column(String, default="")
    conclusion: Mapped[str | None] = mapped_column(String, nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class PullRow(Base):
    __tablename__ = "pull_requests"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)
    repo_id: Mapped[int] = mapped_column(ForeignKey("repos.id"))
    number: Mapped[int] = mapped_column(Integer)
    title: Mapped[str] = mapped_column(String, default="")
    author: Mapped[str] = mapped_column(String, default="")
    is_bot: Mapped[bool] = mapped_column(default=False)
    state: Mapped[str] = mapped_column(String, default="")
    created_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    first_review_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    merged_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    additions: Mapped[int] = mapped_column(Integer, default=0)
    deletions: Mapped[int] = mapped_column(Integer, default=0)
    changed_files: Mapped[int] = mapped_column(Integer, default=0)
    head_sha: Mapped[str] = mapped_column(String, default="")


class ReviewRow(Base):
    __tablename__ = "reviews"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)
    pr_id: Mapped[int] = mapped_column(ForeignKey("pull_requests.id"))
    reviewer: Mapped[str] = mapped_column(String, default="")
    state: Mapped[str] = mapped_column(String, default="")
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class ReleaseRow(Base):
    __tablename__ = "releases"
    __table_args__ = (UniqueConstraint("repo_id", "tag"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    repo_id: Mapped[int] = mapped_column(ForeignKey("repos.id"))
    tag: Mapped[str] = mapped_column(String)
    created_at: Mapped[datetime] = mapped_column(DateTime)
    source: Mapped[str] = mapped_column(String, default="fixture")


class TestResultRow(Base):
    """One test outcome in one attempt of one run (JUnit XML or fixtures). Commit order = run id."""

    __tablename__ = "test_results"
    __table_args__ = (UniqueConstraint("run_id", "run_attempt", "test_id"),)
    __test__ = False  # not a pytest class
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("workflow_runs.id"))
    run_attempt: Mapped[int] = mapped_column(Integer, default=1)
    test_id: Mapped[str] = mapped_column(String)
    outcome: Mapped[str] = mapped_column(String)  # passed / failed / skipped
    duration_s: Mapped[float] = mapped_column(Float, default=0.0)


class LlmCacheRow(Base):
    __tablename__ = "llm_cache"
    key: Mapped[str] = mapped_column(String, primary_key=True)  # sha256(model, system, user)
    response: Mapped[str] = mapped_column(String)
    created_at: Mapped[datetime] = mapped_column(DateTime)


class LlmCallRow(Base):
    """Audit row for every LLM call, including cache hits and refusals."""

    __tablename__ = "llm_calls"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    created_at: Mapped[datetime] = mapped_column(DateTime)
    model: Mapped[str] = mapped_column(String)
    purpose: Mapped[str] = mapped_column(String, default="")
    key: Mapped[str] = mapped_column(String)
    cached: Mapped[bool] = mapped_column(Boolean, default=False)
    input_tokens: Mapped[int] = mapped_column(Integer, default=0)
    output_tokens: Mapped[int] = mapped_column(Integer, default=0)
    cost_usd: Mapped[float] = mapped_column(Float, default=0.0)
    status: Mapped[str] = mapped_column(
        String, default="ok"
    )  # ok/error/budget_exceeded/invalid_json


class TestResultIn(BaseModel):
    __test__ = False
    run_id: int
    run_attempt: int = 1
    test_id: str
    outcome: str
    duration_s: float = 0.0


class ReleaseIn(BaseModel):
    tag: str
    created_at: datetime
    source: str = "fixture"


def open_session(path: str | Path) -> Session:
    """Open (creating if needed) the SQLite DB at path; ':memory:' for tests."""
    if str(path) != ":memory:":
        Path(path).parent.mkdir(parents=True, exist_ok=True)
    engine = create_engine(f"sqlite:///{path}")
    Base.metadata.create_all(engine)
    return Session(engine)


def parse_ts(value: str | None) -> datetime | None:
    """GitHub ISO timestamp -> naive UTC (SQLite stores no tzinfo)."""
    if not value:
        return None
    dt = datetime.fromisoformat(value)
    if dt.tzinfo is not None:
        dt = dt.astimezone(UTC).replace(tzinfo=None)
    return dt


def _repo_id(s: Session, full_name: str) -> int:
    repo = s.scalar(select(Repo).where(Repo.full_name == full_name))
    if repo is None:
        repo = Repo(full_name=full_name)
        s.add(repo)
        s.flush()
    return repo.id


def ingest_github(s: Session, repo: str, client: GitHubClient) -> dict[str, int]:
    """Upsert runs, jobs, PRs (detail) and reviews. Safe to re-run: counts do not grow."""
    rid = _repo_id(s, repo)
    runs = client.list_runs()
    for r in runs:
        s.merge(
            RunRow(
                id=r.id,
                repo_id=rid,
                workflow_name=r.name,
                head_sha=r.head_sha,
                head_branch=r.head_branch,
                run_attempt=r.run_attempt,
                event=r.event,
                status=r.status,
                conclusion=r.conclusion,
                created_at=parse_ts(r.created_at),
                run_started_at=parse_ts(r.run_started_at),
                updated_at=parse_ts(r.updated_at),
            )
        )
    s.flush()
    njobs = 0
    for r in runs:
        for j in client.list_jobs(r.id):
            njobs += 1
            s.merge(
                JobRow(
                    id=j.id,
                    run_id=r.id,
                    name=j.name,
                    status=j.status,
                    conclusion=j.conclusion,
                    started_at=parse_ts(j.started_at),
                    completed_at=parse_ts(j.completed_at),
                )
            )
    nrev = 0
    pulls = client.list_pulls()
    for p in pulls:
        d = client.get_pull(p.number)  # additions/deletions/changed_files are detail-only
        author = d.user.login if d.user else ""
        reviews = client.list_reviews(p.number)
        # A review by the author is not a review of the PR.
        times = [
            t
            for rv in reviews
            if rv.user and rv.user.login != author and (t := parse_ts(rv.submitted_at))
        ]
        s.merge(
            PullRow(
                id=d.id,
                repo_id=rid,
                number=d.number,
                title=d.title,
                author=author,
                is_bot=bool(d.user and (d.user.type == "Bot" or author.endswith("[bot]"))),
                state=d.state,
                created_at=parse_ts(d.created_at),
                first_review_at=min(times) if times else None,
                merged_at=parse_ts(d.merged_at),
                closed_at=parse_ts(d.closed_at),
                additions=d.additions or 0,
                deletions=d.deletions or 0,
                changed_files=d.changed_files or 0,
                head_sha=d.head.sha if d.head else "",
            )
        )
        s.flush()
        for rv in reviews:
            nrev += 1
            s.merge(
                ReviewRow(
                    id=rv.id,
                    pr_id=d.id,
                    reviewer=rv.user.login if rv.user else "",
                    state=rv.state,
                    submitted_at=parse_ts(rv.submitted_at),
                )
            )
    s.commit()
    return {"runs": len(runs), "jobs": njobs, "pulls": len(pulls), "reviews": nrev}


def ingest_releases(s: Session, repo: str, releases: list[ReleaseIn]) -> int:
    rid = _repo_id(s, repo)
    for rel in releases:
        created = parse_ts(rel.created_at.isoformat())
        assert created is not None
        row = s.scalar(
            select(ReleaseRow).where(ReleaseRow.repo_id == rid, ReleaseRow.tag == rel.tag)
        )
        if row is None:
            s.add(ReleaseRow(repo_id=rid, tag=rel.tag, created_at=created, source=rel.source))
        else:
            row.created_at, row.source = created, rel.source
    s.commit()
    return len(releases)


def ingest_test_results(s: Session, rows: list[TestResultIn]) -> int:
    """Upsert rows on (run_id, run_attempt, test_id); returns how many were new."""
    existing = {(r.run_id, r.run_attempt, r.test_id): r for r in s.scalars(select(TestResultRow))}
    inserted = 0
    for row in rows:
        key = (row.run_id, row.run_attempt, row.test_id)
        cur = existing.get(key)
        if cur is None:
            cur = TestResultRow(run_id=row.run_id, run_attempt=row.run_attempt, test_id=row.test_id)
            s.add(cur)
            existing[key] = cur
            inserted += 1
        cur.outcome = row.outcome
        cur.duration_s = row.duration_s
    s.commit()
    return inserted
