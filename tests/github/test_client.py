import json
from pathlib import Path

import httpx
import pytest
import respx

from repopskit.errors import DryRunError, GitHubError, NotFoundError, RateLimitError
from repopskit.github import FixtureClient, LiveClient

FIX = Path(__file__).resolve().parents[1] / "fixtures" / "github"
REPO = "o/r"
RUNS = f"https://api.github.com/repos/{REPO}/actions/runs"


def load(name: str):
    return json.loads((FIX / f"{name}.json").read_text(encoding="utf-8"))


def live(**kw) -> LiveClient:
    kw.setdefault("sleep", lambda s: None)
    kw.setdefault("token", "test-token")
    return LiveClient(REPO, **kw)


def test_fixture_client_models() -> None:
    c = FixtureClient(FIX)
    runs = c.list_runs()
    assert len(runs) == 5 and runs[0].id > 2**31 and runs[0].conclusion == "success"
    jobs = c.list_jobs(47286295906)
    assert jobs and jobs[0].steps
    assert c.list_pulls()[0].additions is None  # detail-only field absent from list
    pr = c.get_pull(2)
    assert pr.additions is not None and pr.merged is False
    assert c.list_reviews(2)[0].state == "COMMENTED"
    with pytest.raises(NotFoundError):
        c.get_pull(999)
    with pytest.raises(DryRunError):
        c.post("/x", {})


def test_fixture_client_never_writes(tmp_path: Path) -> None:
    before = sorted(p.name for p in FIX.iterdir())
    FixtureClient(FIX).list_runs()
    assert sorted(p.name for p in FIX.iterdir()) == before


@respx.mock
def test_headers_sent() -> None:
    route = respx.get(RUNS).respond(json=load("workflow_runs"))
    live().list_runs()
    h = route.calls[0].request.headers
    assert h["accept"] == "application/vnd.github+json"
    assert h["x-github-api-version"] == "2022-11-28"
    assert h["authorization"] == "Bearer test-token"


@respx.mock
def test_link_pagination() -> None:
    data = load("workflow_runs")
    p2 = {"total_count": data["total_count"], "workflow_runs": data["workflow_runs"][:2]}
    nxt = f"{RUNS}?per_page=5&page=2"
    respx.get(RUNS, params={"per_page": "100"}).respond(
        json=data, headers={"link": f'<{nxt}>; rel="next"'}
    )
    respx.get(nxt).respond(json=p2)
    runs = live().list_runs()
    assert len(runs) == 7


@respx.mock
def test_pulls_and_reviews() -> None:
    respx.get(f"https://api.github.com/repos/{REPO}/pulls").respond(json=load("pulls"))
    respx.get(f"https://api.github.com/repos/{REPO}/pulls/2/reviews").respond(json=load("reviews"))
    c = live()
    assert len(c.list_pulls()) == 2
    assert c.list_reviews(2)[0].user.login  # type: ignore[union-attr]


@respx.mock
def test_rate_limit_waits_then_retries() -> None:
    sleeps: list[float] = []
    route = respx.get(RUNS)
    route.side_effect = [
        httpx.Response(403, headers={"x-ratelimit-remaining": "0", "x-ratelimit-reset": "1030"}),
        httpx.Response(200, json=load("workflow_runs")),
    ]
    c = live(sleep=sleeps.append, now=lambda: 1000.0)
    assert len(c.list_runs()) == 5
    assert sleeps == [31.0]


@respx.mock
def test_rate_limit_too_long_raises() -> None:
    respx.get(RUNS).respond(
        403, headers={"x-ratelimit-remaining": "0", "x-ratelimit-reset": "999999"}
    )
    with pytest.raises(RateLimitError):
        live(now=lambda: 0.0).list_runs()


@respx.mock
def test_404() -> None:
    respx.get(f"https://api.github.com/repos/{REPO}/pulls/9").respond(404, json={})
    with pytest.raises(NotFoundError):
        live().get_pull(9)


@respx.mock
def test_5xx_retried_then_bounded() -> None:
    route = respx.get(RUNS)
    route.side_effect = [httpx.Response(502), httpx.Response(200, json=load("workflow_runs"))]
    assert len(live().list_runs()) == 5
    route.side_effect = None
    route.respond(500)
    with pytest.raises(GitHubError):
        live(max_retries=2).list_runs()
    assert route.call_count == 2 + 3


@respx.mock
def test_writes_blocked_in_dry_run() -> None:
    route = respx.post(f"https://api.github.com/repos/{REPO}/issues").respond(201, json={"id": 1})
    c = live()
    with pytest.raises(DryRunError):
        c.post(f"/repos/{REPO}/issues", {"title": "x"})
    assert route.call_count == 0
    assert live(mode="apply").post(f"/repos/{REPO}/issues", {"title": "x"}) == {"id": 1}
