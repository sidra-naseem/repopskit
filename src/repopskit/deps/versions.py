"""Version helpers: bump level and target selection (no yanked files, no pre-releases)."""

from datetime import datetime

from packaging.version import InvalidVersion, Version
from pydantic import BaseModel

from repopskit.config import Bump


class ReleaseInfo(BaseModel):
    version: str
    uploaded: datetime | None = None
    yanked: bool = False


def is_prerelease(v: str) -> bool:
    return Version(v).is_prerelease


def bump_level(current: str, new: str) -> Bump:
    a, b = Version(current), Version(new)
    if a.major != b.major:
        return "major"
    if a.minor != b.minor:
        return "minor"
    return "patch"


def choose_target(releases: list[ReleaseInfo], current: str) -> ReleaseInfo | None:
    """Highest non-yanked, non-pre-release version greater than `current`."""
    try:
        cur = Version(current)
    except InvalidVersion:
        return None
    best: tuple[Version, ReleaseInfo] | None = None
    for r in releases:
        if r.yanked:
            continue
        try:
            v = Version(r.version)
        except InvalidVersion:
            continue
        if v.is_prerelease or v <= cur:
            continue
        if best is None or v > best[0]:
            best = (v, r)
    return best[1] if best else None
