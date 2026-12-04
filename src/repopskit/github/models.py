"""GitHub payload models: only fields seen in the tests/fixtures/github recordings."""

from pydantic import BaseModel, ConfigDict, Field


class _GH(BaseModel):
    model_config = ConfigDict(extra="ignore")


class Account(_GH):
    login: str = ""
    id: int = 0
    type: str = ""


class WorkflowRun(_GH):
    id: int
    name: str = ""
    head_sha: str = ""
    head_branch: str | None = None
    run_attempt: int = 1
    run_number: int = 0
    event: str = ""
    status: str = ""
    conclusion: str | None = None
    created_at: str = ""
    run_started_at: str | None = None
    updated_at: str = ""
    workflow_id: int = 0
    actor: Account | None = None


class Step(_GH):
    name: str = ""
    status: str = ""
    conclusion: str | None = None
    number: int = 0
    started_at: str | None = None
    completed_at: str | None = None


class Job(_GH):
    id: int
    run_id: int = 0
    run_attempt: int = 1
    name: str = ""
    status: str = ""
    conclusion: str | None = None
    created_at: str = ""
    started_at: str | None = None
    completed_at: str | None = None
    steps: list[Step] = Field(default_factory=list)


class Ref(_GH):
    ref: str = ""
    sha: str = ""


class PullRequest(_GH):
    """List response fields; the detail-only fields below are None in list results."""

    id: int
    number: int
    title: str = ""
    state: str = ""
    draft: bool = False
    user: Account | None = None
    head: Ref | None = None
    base: Ref | None = None
    created_at: str = ""
    updated_at: str = ""
    closed_at: str | None = None
    merged_at: str | None = None
    merge_commit_sha: str | None = None
    requested_reviewers: list[Account] = Field(default_factory=list)
    # Detail-only (GET /pulls/{n}); absent from the list response (verified in recordings).
    merged: bool | None = None
    merged_by: Account | None = None
    additions: int | None = None
    deletions: int | None = None
    changed_files: int | None = None
    commits: int | None = None
    comments: int | None = None
    review_comments: int | None = None
    mergeable: bool | None = None
    mergeable_state: str | None = None


class Review(_GH):
    id: int
    user: Account | None = None
    state: str = ""
    submitted_at: str | None = None
    commit_id: str | None = None
