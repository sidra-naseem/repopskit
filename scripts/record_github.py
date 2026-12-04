"""Record real GitHub REST responses used as fixtures (``--record``).

NETWORK SCRIPT: run once, only after explicit approval. Needs GITHUB_TOKEN in the
environment (read-only scope is enough). The token and request headers are never
printed or saved; only response bodies and a small allowlist of response headers
(Link, x-ratelimit-*) are written. All requests are GET. In order:
  1. /repos/{repo}/actions/runs?per_page=5            -> workflow_runs.json
  2. /repos/{repo}/actions/runs/{id}/jobs             -> jobs.json   (id: first run of 1)
  3. /repos/{repo}/pulls?state=all&per_page=5         -> pulls.json
  4. /repos/{repo}/pulls/{n}                          -> pull_detail.json (n: first PR of 3)
  5. /repos/{pulls_repo}/pulls/{n}/reviews        -> reviews.json
Stops with a message if a list is empty. Writes tests/fixtures/github/_meta.json.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any

import httpx

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "tests" / "fixtures" / "github"
API = "https://api.github.com"
KEEP_HEADERS = ("link", "x-ratelimit-limit", "x-ratelimit-remaining", "x-ratelimit-reset")
DEFAULT_REPO = "sidra-naseem/repopskit"


def plan(repo: str, pulls_repo: str | None, skip_runs: bool) -> list[str]:
    """Human-readable request list (shown for approval before running)."""
    pr = pulls_repo or repo
    runs = (
        []
        if skip_runs
        else [
            f"GET /repos/{repo}/actions/runs?per_page=5",
            f"GET /repos/{repo}/actions/runs/{{first run id}}/jobs",
        ]
    )
    return runs + [
        f"GET /repos/{pr}/pulls?state=all&per_page=5",
        f"GET /repos/{pr}/pulls/{{n}}   (n = first PR of the list)",
        f"GET /repos/{pr}/pulls/{{n}}/reviews",
    ]


def _get(client: httpx.Client, path: str, meta: dict[str, Any], name: str) -> Any:
    resp = client.get(API + path)
    resp.raise_for_status()
    meta[name] = {
        "path": path,
        "status": resp.status_code,
        "headers": {k: resp.headers[k] for k in KEEP_HEADERS if k in resp.headers},
    }
    return resp.json()


def _save(name: str, body: Any) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / name).write_text(json.dumps(body, indent=2) + "\n", encoding="utf-8")


def _record_runs(client: httpx.Client, repo: str, meta: dict[str, Any]) -> bool:
    runs = _get(client, f"/repos/{repo}/actions/runs?per_page=5", meta, "workflow_runs")
    _save("workflow_runs.json", runs)
    if not runs.get("workflow_runs"):
        print("no workflow runs; stopping", file=sys.stderr)
        return False
    run_id = runs["workflow_runs"][0]["id"]
    _save("jobs.json", _get(client, f"/repos/{repo}/actions/runs/{run_id}/jobs", meta, "jobs"))
    return True


def _record_pulls(client: httpx.Client, pr: str, meta: dict[str, Any]) -> bool:
    pulls = _get(client, f"/repos/{pr}/pulls?state=all&per_page=5", meta, "pulls")
    _save("pulls.json", pulls)
    if not pulls:
        print(f"{pr} has no pull requests; stopping", file=sys.stderr)
        return False
    n = pulls[0]["number"]
    _save("pull_detail.json", _get(client, f"/repos/{pr}/pulls/{n}", meta, "pull_detail"))
    reviews = _get(client, f"/repos/{pr}/pulls/{n}/reviews", meta, "reviews")
    _save("reviews.json", reviews)
    if not reviews:
        print(f"{pr}#{n} has no reviews; choose another --pulls-repo", file=sys.stderr)
    return True


def record(repo: str, pulls_repo: str | None, skip_runs: bool) -> int:
    token = os.environ.get("GITHUB_TOKEN")
    if not token:
        print("GITHUB_TOKEN is not set", file=sys.stderr)
        return 2
    headers = {
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "Authorization": f"Bearer {token}",
    }
    meta_file = OUT / "_meta.json"
    meta: dict[str, Any] = json.loads(meta_file.read_text()) if meta_file.exists() else {}
    ok = True
    with httpx.Client(headers=headers, timeout=30) as client:
        try:
            if not skip_runs:
                ok = _record_runs(client, repo, meta)
            if ok:
                ok = _record_pulls(client, pulls_repo or repo, meta)
        finally:
            _save("_meta.json", meta)
    return 0 if ok else 1


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--record", action="store_true", help="perform the requests")
    p.add_argument("--repo", default=DEFAULT_REPO, help="source of runs and jobs")
    p.add_argument("--pulls-repo", help="source of PR list, detail and reviews (default --repo)")
    p.add_argument("--skip-runs", action="store_true", help="runs/jobs already recorded")
    a = p.parse_args(argv)
    if not a.record:
        print("\n".join(plan(a.repo, a.pulls_repo, a.skip_runs)))
        return 0
    return record(a.repo, a.pulls_repo, a.skip_runs)


if __name__ == "__main__":
    raise SystemExit(main())
