"""Dependency scan and (dry-run) plan flow. Every proposed action is audited."""

import json
from datetime import datetime
from pathlib import Path

from pydantic import BaseModel, ConfigDict, ValidationError

from repopskit.audit import AuditLog
from repopskit.clock import Clock
from repopskit.config import Bump, Settings
from repopskit.deps.decision import MergeDecision, decide_auto_merge
from repopskit.deps.grouping import group_updates
from repopskit.deps.parser import ParsedRequirements, UnsupportedLine, normalize_name
from repopskit.deps.pypi import PyPIClient
from repopskit.deps.risk import CI, RiskInput, RiskResult, risk_score
from repopskit.deps.versions import bump_level, choose_target
from repopskit.errors import ConfigError, PyPIError


class Signals(BaseModel):
    """Optional per-package inputs PyPI cannot provide (changelog text, CI state, advisory)."""

    model_config = ConfigDict(extra="forbid")
    changelog: str = ""
    ci: CI = "unknown"
    fixes_advisory: bool = False


def load_signals(path: Path) -> dict[str, Signals]:
    try:
        raw = json.loads(path.read_text("utf-8"))
        if not isinstance(raw, dict):
            raise ValueError("top level must be an object")
        return {normalize_name(k): Signals.model_validate(v) for k, v in raw.items()}
    except (OSError, ValueError, ValidationError) as e:
        raise ConfigError(f"bad signals file {path}: {e}") from e


class Candidate(BaseModel):
    name: str
    current: str
    target: str
    bump: Bump
    last_release_at: datetime | None = None


class ScanResult(BaseModel):
    candidates: list[Candidate] = []
    up_to_date: list[str] = []
    no_data: list[str] = []
    errors: list[str] = []
    unsupported: list[UnsupportedLine] = []


class Update(BaseModel):
    name: str
    current: str
    target: str
    bump: Bump
    risk: RiskResult
    auto_merge: MergeDecision = MergeDecision()


class DependencyPR(BaseModel):
    group: str
    title: str
    body: str
    draft: bool = True
    packages: list[str]


class DepsPlan(BaseModel):
    updates: list[Update] = []
    prs: list[DependencyPR] = []


def scan_updates(parsed: ParsedRequirements, pypi: PyPIClient) -> ScanResult:
    res = ScanResult(unsupported=list(parsed.unsupported))
    for pin in parsed.pins:
        try:
            pkg = pypi.get_package(pin.name)
        except PyPIError as e:
            res.errors.append(f"{pin.name}: {e}")
            continue
        if pkg is None or not pkg.releases:
            res.no_data.append(pin.name)
            continue
        target = choose_target(pkg.releases, pin.version)
        if target is None:
            res.up_to_date.append(pin.name)
            continue
        dates = [r.uploaded for r in pkg.releases if not r.yanked and r.uploaded]
        res.candidates.append(
            Candidate(
                name=pin.name,
                current=pin.version,
                target=target.version,
                bump=bump_level(pin.version, target.version),
                last_release_at=max(dates) if dates else None,
            )
        )
    return res


def record_scan(scan: ScanResult, cfg: Settings, audit: AuditLog) -> None:
    audit.record(
        "deps",
        "scan",
        cfg.repo,
        cfg.mode,
        {"candidates": [c.name for c in scan.candidates]},
        "completed",
        f"updates={len(scan.candidates)} up_to_date={len(scan.up_to_date)} "
        f"no_data={len(scan.no_data)} errors={len(scan.errors)} "
        f"unsupported_lines={len(scan.unsupported)}",
    )


def plan_updates(
    scan: ScanResult,
    signals: dict[str, Signals],
    cfg: Settings,
    clock: Clock,
    audit: AuditLog,
) -> DepsPlan:
    if cfg.mode != "dry-run":
        audit.record(
            "deps", "create_dependency_pr", cfg.repo, cfg.mode, {}, "refused",
            "apply mode not supported until the create-PR API is verified",
        )  # fmt: skip
        raise ConfigError("deps plan supports only mode: dry-run until the PR API is verified")
    now = clock.now()
    updates: list[Update] = []
    for c in sorted(scan.candidates, key=lambda c: c.name):
        sig = signals.get(c.name, Signals())
        risk = risk_score(
            RiskInput(
                bump=c.bump,
                current_version=c.current,
                changelog=sig.changelog,
                ci=sig.ci,
                last_release_at=c.last_release_at,
                fixes_advisory=sig.fixes_advisory,
            ),
            now,
        )
        decision = decide_auto_merge(
            cfg.dependencies.auto_merge, c.name, c.bump, risk.score, sig.ci
        )
        u = Update(
            name=c.name, current=c.current, target=c.target, bump=c.bump,
            risk=risk, auto_merge=decision,
        )  # fmt: skip
        updates.append(u)
        audit.record(
            "deps", "propose_update", c.name, cfg.mode,
            {"current": c.current, "target": c.target},
            "planned",
            f"{c.bump} risk={risk.score} parts={risk.parts} auto_merge={decision.allowed}",
        )  # fmt: skip
    prs: list[DependencyPR] = []
    for group, members in group_updates(updates).items():
        level = group.split("/", 1)[1]
        rec = audit.record(
            "deps", "create_dependency_pr", group, cfg.mode,
            {"packages": [m.name for m in members]},
            "planned",
            f"draft PR for {len(members)} package(s)",
        )  # fmt: skip
        rows = "\n".join(
            f"- {m.name} {m.current} -> {m.target} (risk {m.risk.score}, "
            f"auto-merge: {'yes' if m.auto_merge.allowed else 'no'})"
            for m in members
        )
        prs.append(
            DependencyPR(
                group=group,
                title=f"chore(deps): update {len(members)} pypi package(s) ({level})",
                body=(
                    f"{rows}\n\n"
                    f"Generated by RepOpsKit deps · dry_run=True · audit_id={rec.audit_id}"
                ),
                packages=[m.name for m in members],
            )
        )
    return DepsPlan(updates=updates, prs=prs)
