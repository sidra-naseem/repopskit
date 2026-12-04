"""Read commits from a local git checkout (no network): since the latest tag."""

import subprocess
from pathlib import Path

from repopskit.release.commits import ParsedCommit, parse_commit

_RS, _US = "\x1e", "\x1f"


def _git(repo: Path, *args: str) -> str:
    r = subprocess.run(
        ["git", *args], cwd=repo, capture_output=True, check=True, encoding="utf-8", text=True
    )
    return r.stdout


def read_git_commits(repo: Path) -> tuple[str, list[ParsedCommit]]:
    """Return (current version without leading v, commits since the latest tag, oldest first)."""
    try:
        tag = _git(repo, "describe", "--tags", "--abbrev=0").strip()
    except subprocess.CalledProcessError:
        tag = ""
    rng = f"{tag}..HEAD" if tag else "HEAD"
    raw = _git(repo, "log", "--reverse", "--name-only", f"--format={_RS}%H{_US}%B{_US}", rng)
    commits: list[ParsedCommit] = []
    for rec in raw.split(_RS)[1:]:
        sha, msg, files = rec.split(_US, 2)
        commits.append(parse_commit(sha, msg, [f for f in files.splitlines() if f.strip()]))
    return (tag.lstrip("v") if tag else "0.0.0"), commits
