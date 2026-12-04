"""Risk score for a dependency update, exactly as docs/architecture.md §Risk score."""

from datetime import datetime, timedelta
from typing import Literal

from packaging.version import Version
from pydantic import BaseModel

from repopskit.config import Bump

WEIGHTS: dict[str, int] = {
    "bump_patch": 5,
    "bump_minor": 20,
    "bump_major": 45,
    "pre_1_0_minor": 10,
    "changelog_keyword": 15,
    "ci_failing": 30,
    "stale_package": 10,
    "fixes_advisory": -10,
}
KEYWORDS = ("breaking", "removed", "deprecated", "migration")
STALE_AFTER = timedelta(days=730)
CI = Literal["green", "failing", "unknown"]


class RiskInput(BaseModel):
    bump: Bump
    current_version: str
    changelog: str = ""
    ci: CI = "unknown"
    last_release_at: datetime | None = None
    fixes_advisory: bool = False


class RiskResult(BaseModel):
    score: int
    parts: dict[str, int]


def risk_score(inp: RiskInput, now: datetime) -> RiskResult:
    parts: dict[str, int] = {f"bump_{inp.bump}": WEIGHTS[f"bump_{inp.bump}"]}
    if inp.bump == "minor" and Version(inp.current_version).major == 0:
        parts["pre_1_0_minor"] = WEIGHTS["pre_1_0_minor"]
    low = inp.changelog.lower()
    if any(k in low for k in KEYWORDS):
        parts["changelog_keyword"] = WEIGHTS["changelog_keyword"]
    if inp.ci == "failing":
        parts["ci_failing"] = WEIGHTS["ci_failing"]
    if inp.last_release_at is not None and now - inp.last_release_at > STALE_AFTER:
        parts["stale_package"] = WEIGHTS["stale_package"]
    if inp.fixes_advisory:
        parts["fixes_advisory"] = WEIGHTS["fixes_advisory"]
    return RiskResult(score=max(0, min(100, sum(parts.values()))), parts=parts)
