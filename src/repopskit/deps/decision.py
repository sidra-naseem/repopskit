"""Auto-merge decision (docs/architecture.md §Risk score, last paragraph)."""

from pydantic import BaseModel

from repopskit.config import AutoMergeSettings, Bump
from repopskit.deps.parser import normalize_name
from repopskit.deps.risk import CI


class MergeDecision(BaseModel):
    allowed: bool = False
    reasons: list[str] = []


def decide_auto_merge(
    policy: AutoMergeSettings, name: str, bump: Bump, score: int, ci: CI
) -> MergeDecision:
    reasons: list[str] = []
    if not policy.enabled:
        reasons.append("auto-merge disabled by policy")
    if bump not in policy.allowed_bumps:
        reasons.append(f"{bump} bump not in allowed_bumps")
    if score > policy.max_risk_score:
        reasons.append(f"risk {score} > max_risk_score {policy.max_risk_score}")
    if policy.require_green_ci and ci != "green":
        reasons.append(f"CI is {ci}, green required")
    if normalize_name(name) in {normalize_name(x) for x in policy.exclude}:
        reasons.append("package is in exclude list")
    return MergeDecision(allowed=not reasons, reasons=reasons)
