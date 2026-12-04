"""Record full real GitHub REST responses as fixtures (needs --record and GITHUB_TOKEN).

NETWORK SCRIPT: run only after the request list was approved. All requests are GET:
  1. /repos/{repo}/actions/runs?per_page=5          -> workflow_runs.json
  2. /repos/{repo}/actions/runs/{newest}/jobs       -> jobs.json
  3. /repos/{repo}/pulls?state=all&per_page=5       -> pulls.json
  4. /repos/{repo}/pulls/{newest}                   -> pull_detail.json
  5. /repos/{rrepo}/pulls/{rpr}/reviews             -> reviews.json
     (rrepo/rpr default to the newest PR of {repo}; override via --reviews-*)
_meta.json always holds the Link and x-ratelimit-* headers of every request made.
The token and request headers are never printed or saved.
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
DEFAULT_REPO = "sidra-naseem/repopskit"


def _meta_headers(resp: httpx.Response) -> dict[str, str]:
    """Only pagination and rate-limit headers; never request or auth headers."""
    return {k: v for k, v in resp.headers.items() if k == "link" or k.startswith("x-ratelimit-")}


class Recorder:
    def __init__(self, client: httpx.Client, out: Path) -> None:
        self.client, self.out = client, out
        self.meta: dict[str, Any] = {}
        self.saved: list[str] = []

    def get(self, name: str, path: str) -> Any:
        resp = self.client.get(API + path)
        self.meta[name] = {
            "path": path,
            "status": resp.status_code,
            "headers": _meta_headers(resp),
        }
        resp.raise_for_status()
        body = resp.json()
        self.out.mkdir(parents=True, exist_ok=True)
        (self.out / f"{name}.json").write_text(json.dumps(body, indent=2) + "\n", encoding="utf-8")
        self.saved.append(f"{name}.json")
        return body

    def write_meta(self) -> None:
        self.out.mkdir(parents=True, exist_ok=True)
        (self.out / "_meta.json").write_text(
            json.dumps(self.meta, indent=2) + "\n", encoding="utf-8"
        )


def record(
    token: str,
    pulls_repo: str,
    out: Path,
    reviews_repo: str | None = None,
    reviews_pr: int | None = None,
) -> list[str]:
    """Run the recording; returns saved file names. _meta.json is written even on failure."""
    headers = {
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "Authorization": f"Bearer {token}",
    }
    with httpx.Client(headers=headers, timeout=30) as client:
        rec = Recorder(client, out)
        try:
            runs = rec.get("workflow_runs", f"/repos/{pulls_repo}/actions/runs?per_page=5")
            if runs.get("workflow_runs"):
                run_id = runs["workflow_runs"][0]["id"]
                rec.get("jobs", f"/repos/{pulls_repo}/actions/runs/{run_id}/jobs")
            pulls = rec.get("pulls", f"/repos/{pulls_repo}/pulls?state=all&per_page=5")
            if pulls:
                number = pulls[0]["number"]
                rec.get("pull_detail", f"/repos/{pulls_repo}/pulls/{number}")
                r_repo = reviews_repo or pulls_repo
                r_pr = reviews_pr if reviews_pr is not None else number
                rec.get("reviews", f"/repos/{r_repo}/pulls/{r_pr}/reviews")
        finally:
            rec.write_meta()
    return rec.saved


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Record real GitHub responses as fixtures.")
    p.add_argument("--record", action="store_true", help="perform the requests")
    p.add_argument("--pulls-repo", default=DEFAULT_REPO, metavar="OWNER/REPO")
    p.add_argument("--reviews-repo", metavar="OWNER/REPO")
    p.add_argument("--reviews-pr", type=int)
    p.add_argument("--out-dir", type=Path, default=OUT, help="default tests/fixtures/github")
    a = p.parse_args(argv)
    if not a.record:
        p.print_help()
        return 0
    token = os.environ.get("GITHUB_TOKEN")
    if not token:
        print("error: GITHUB_TOKEN is not set in the environment", file=sys.stderr)
        return 2
    try:
        saved = record(token, a.pulls_repo, a.out_dir, a.reviews_repo, a.reviews_pr)
    except httpx.HTTPStatusError as exc:
        print(f"error: HTTP {exc.response.status_code} for {exc.request.url.path}", file=sys.stderr)
        return 1
    print(f"saved {len(saved)} files to {a.out_dir}: {', '.join(saved)} + _meta.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
