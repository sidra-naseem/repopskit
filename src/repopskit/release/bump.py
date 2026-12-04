"""Semver bump decision: pure functions."""

import re

from repopskit.config import Bump
from repopskit.errors import VersionError
from repopskit.release.commits import ParsedCommit

_SEMVER = re.compile(r"^v?(\d+)\.(\d+)\.(\d+)$")


def _parts(version: str) -> tuple[int, int, int]:
    m = _SEMVER.match(version.strip())
    if not m:
        raise VersionError(f"not a MAJOR.MINOR.PATCH version: {version!r}")
    return int(m[1]), int(m[2]), int(m[3])


def compute_bump(
    commits: list[ParsedCommit], current: str, *, pre_1_0_breaking_bumps_minor: bool
) -> Bump | None:
    """Highest bump implied by the commits, or None when nothing is releasable."""
    major, _, _ = _parts(current)
    conv = [c for c in commits if c.kind == "conventional"]
    if any(c.breaking for c in conv):
        return "minor" if major == 0 and pre_1_0_breaking_bumps_minor else "major"
    if any(c.type == "feat" for c in conv):
        return "minor"
    if any(c.type in ("fix", "perf") for c in conv):
        return "patch"
    return None


def next_version(current: str, bump: Bump) -> str:
    major, minor, patch = _parts(current)
    if bump == "major":
        return f"{major + 1}.0.0"
    if bump == "minor":
        return f"{major}.{minor + 1}.0"
    return f"{major}.{minor}.{patch + 1}"
