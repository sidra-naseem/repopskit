"""GitHub clients: a Protocol, a fixture-backed client for tests and a live httpx client."""

import json
import os
import time
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any, Literal, Protocol, TypeVar

import httpx
from pydantic import BaseModel

from repopskit.errors import DryRunError, GitHubError, NotFoundError, RateLimitError
from repopskit.github.models import Job, PullRequest, Review, WorkflowRun

T = TypeVar("T", bound=BaseModel)
BASE_URL = "https://api.github.com"


class GitHubClient(Protocol):
    def list_runs(self) -> list[WorkflowRun]: ...
    def list_jobs(self, run_id: int) -> list[Job]: ...
    def list_pulls(self, state: str = "all") -> list[PullRequest]: ...
    def get_pull(self, number: int) -> PullRequest: ...
    def list_reviews(self, number: int) -> list[Review]: ...
    def post(self, path: str, body: dict[str, Any]) -> dict[str, Any]: ...


class FixtureClient:
    """Reads recorded responses from a directory. Never writes, never touches the network."""

    def __init__(self, directory: Path) -> None:
        self.dir = Path(directory)

    def _load(self, name: str) -> Any:
        path = self.dir / f"{name}.json"
        if not path.exists():
            raise NotFoundError(f"no fixture {path.name}")
        return json.loads(path.read_text(encoding="utf-8"))

    def list_runs(self) -> list[WorkflowRun]:
        return [WorkflowRun.model_validate(x) for x in self._load("workflow_runs")["workflow_runs"]]

    def list_jobs(self, run_id: int) -> list[Job]:
        return [
            Job.model_validate(x) for x in self._load("jobs")["jobs"] if x.get("run_id") == run_id
        ]

    def list_pulls(self, state: str = "all") -> list[PullRequest]:
        pulls = [PullRequest.model_validate(x) for x in self._load("pulls")]
        return pulls if state == "all" else [p for p in pulls if p.state == state]

    def get_pull(self, number: int) -> PullRequest:
        detail = PullRequest.model_validate(self._load("pull_detail"))
        if detail.number == number:
            return detail
        for p in self.list_pulls():
            if p.number == number:
                return p
        raise NotFoundError(f"pull {number}")

    def list_reviews(self, number: int) -> list[Review]:
        return [Review.model_validate(x) for x in self._load("reviews")]

    def post(self, path: str, body: dict[str, Any]) -> dict[str, Any]:
        raise DryRunError("FixtureClient is read-only")


class HistoryClient:
    """Reads the layout written by scripts/gen_history.py (pulls/reviews/runs/jobs.json).

    That layout keys jobs and reviews by run id / PR number and omits ids the API payloads carry,
    so run_id (jobs) and id (PRs) are filled in here. Read-only, never touches the network.
    """

    def __init__(self, directory: Path) -> None:
        self.dir = Path(directory)

    def _load(self, name: str) -> Any:
        path = self.dir / name
        if not path.exists():
            raise NotFoundError(f"no history file {name}")
        return json.loads(path.read_text(encoding="utf-8"))

    def list_runs(self) -> list[WorkflowRun]:
        return [WorkflowRun.model_validate(x) for x in self._load("runs.json")["workflow_runs"]]

    def list_jobs(self, run_id: int) -> list[Job]:
        blob = self._load("jobs.json").get(str(run_id), {})
        return [Job.model_validate({**x, "run_id": run_id}) for x in blob.get("jobs", [])]

    def list_pulls(self, state: str = "all") -> list[PullRequest]:
        pulls = [
            PullRequest.model_validate({"id": x["number"], **x}) for x in self._load("pulls.json")
        ]
        return pulls if state == "all" else [p for p in pulls if p.state == state]

    def get_pull(self, number: int) -> PullRequest:
        for p in self.list_pulls():
            if p.number == number:
                return p
        raise NotFoundError(f"pull {number}")

    def list_reviews(self, number: int) -> list[Review]:
        return [Review.model_validate(x) for x in self._load("reviews.json").get(str(number), [])]

    def post(self, path: str, body: dict[str, Any]) -> dict[str, Any]:
        raise DryRunError("HistoryClient is read-only")


class LiveClient:
    """httpx client: Link pagination, rate-limit handling, bounded retry of idempotent GETs."""

    def __init__(
        self,
        repo: str,
        *,
        token: str | None = None,
        mode: Literal["dry-run", "apply"] = "dry-run",
        transport: httpx.BaseTransport | None = None,
        sleep: Callable[[float], None] = time.sleep,
        now: Callable[[], float] = time.time,
        max_retries: int = 3,
        max_rate_wait: float = 120.0,
        per_page: int = 100,
    ) -> None:
        self.repo = repo
        self.mode = mode
        self._sleep = sleep
        self._now = now
        self.max_retries = max_retries
        self.max_rate_wait = max_rate_wait
        self.per_page = per_page
        token = token if token is not None else os.environ.get("GITHUB_TOKEN")
        headers = {
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        }
        if token:
            headers["Authorization"] = f"Bearer {token}"
        self._http = httpx.Client(
            base_url=BASE_URL, headers=headers, transport=transport, timeout=30
        )

    def close(self) -> None:
        self._http.close()

    def _wait_for_reset(self, resp: httpx.Response) -> bool:
        """True if we slept and the caller should retry; raises if the wait is too long."""
        retry_after = resp.headers.get("retry-after")
        reset = resp.headers.get("x-ratelimit-reset")
        if retry_after is not None:
            wait = float(retry_after)
        elif reset is not None:
            wait = max(0.0, float(reset) - self._now()) + 1.0
        else:
            return False
        if wait > self.max_rate_wait:
            raise RateLimitError(f"rate limited; reset in {wait:.0f}s")
        self._sleep(wait)
        return True

    def _get(self, path: str, params: dict[str, Any] | None = None) -> httpx.Response:
        attempts = 0
        rate_waits = 0
        while True:
            try:
                resp = self._http.get(path, params=params)
            except httpx.TransportError as exc:
                attempts += 1
                if attempts > self.max_retries:
                    raise GitHubError(f"GET {path} failed: {type(exc).__name__}") from exc
                self._sleep(2.0**attempts * 0.1)
                continue
            status = resp.status_code
            limited = status == 429 or (
                status == 403
                and (
                    resp.headers.get("x-ratelimit-remaining") == "0"
                    or "retry-after" in resp.headers
                )
            )
            if limited:
                rate_waits += 1
                if rate_waits <= self.max_retries and self._wait_for_reset(resp):
                    continue
                raise RateLimitError(f"rate limited on GET {path}")
            if status >= 500:
                attempts += 1
                if attempts > self.max_retries:
                    raise GitHubError(f"GET {path} failed with {status}")
                self._sleep(2.0**attempts * 0.1)
                continue
            if status == 404:
                raise NotFoundError(f"GET {path}: 404")
            if status >= 400:
                raise GitHubError(f"GET {path} failed with {status}")
            remaining = resp.headers.get("x-ratelimit-remaining")
            if remaining == "0":
                self._wait_for_reset(resp)
            return resp

    def _pages(self, path: str, key: str | None = None) -> Iterator[Any]:
        resp = self._get(path, {"per_page": self.per_page})
        while True:
            data = resp.json()
            yield from (data[key] if key else data)
            nxt = resp.links.get("next", {}).get("url")
            if not nxt:
                return
            resp = self._get(nxt)

    def _p(self, suffix: str) -> str:
        return f"/repos/{self.repo}{suffix}"

    def list_runs(self) -> list[WorkflowRun]:
        return [
            WorkflowRun.model_validate(x)
            for x in self._pages(self._p("/actions/runs"), "workflow_runs")
        ]

    def list_jobs(self, run_id: int) -> list[Job]:
        return [
            Job.model_validate(x)
            for x in self._pages(self._p(f"/actions/runs/{run_id}/jobs"), "jobs")
        ]

    def list_pulls(self, state: str = "all") -> list[PullRequest]:
        resp_path = self._p("/pulls")
        out: list[PullRequest] = []
        resp = self._get(resp_path, {"state": state, "per_page": self.per_page})
        while True:
            out += [PullRequest.model_validate(x) for x in resp.json()]
            nxt = resp.links.get("next", {}).get("url")
            if not nxt:
                return out
            resp = self._get(nxt)

    def get_pull(self, number: int) -> PullRequest:
        return PullRequest.model_validate(self._get(self._p(f"/pulls/{number}")).json())

    def list_reviews(self, number: int) -> list[Review]:
        return [Review.model_validate(x) for x in self._pages(self._p(f"/pulls/{number}/reviews"))]

    def post(self, path: str, body: dict[str, Any]) -> dict[str, Any]:
        if self.mode != "apply":
            raise DryRunError(f"POST {path} blocked in dry-run")
        resp = self._http.post(path, json=body)
        if resp.status_code >= 400:
            raise GitHubError(f"POST {path} failed with {resp.status_code}")
        result: dict[str, Any] = resp.json()
        return result
