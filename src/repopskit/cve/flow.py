"""CVE scan and dry-run fix plan. Every proposed action is audited; nothing is written."""

from pathlib import Path

from pydantic import BaseModel

from repopskit.audit import AuditLog
from repopskit.config import Settings
from repopskit.cve.framework import FrameworkRule, apply_framework
from repopskit.cve.matching import is_affected, lowest_fixed
from repopskit.cve.models import Advisory
from repopskit.cve.osv import OsvClient
from repopskit.cve.reachability import ReachabilityResult, scan_tree
from repopskit.cve.severity import Band, extract_severity
from repopskit.cve.symbols import SymbolEntry
from repopskit.deps.parser import ParsedRequirements, UnsupportedLine
from repopskit.errors import ConfigError, OsvError

_ORDER: dict[str, int] = {"low": 0, "medium": 1, "high": 2, "critical": 3}


class Finding(BaseModel):
    package: str
    pinned: str
    pin_line: int
    advisory_id: str
    aliases: list[str] = []
    summary: str = ""
    severity: Band = "unknown"
    cvss: str | None = None
    fixed_version: str | None = None
    reachability: ReachabilityResult
    impact: str = ""


class VulnScan(BaseModel):
    findings: list[Finding] = []
    errors: list[str] = []
    unsupported: list[UnsupportedLine] = []
    requirements_file: str = "requirements.txt"


class PinEdit(BaseModel):
    file: str
    line: int
    old: str
    new: str


class FixPR(BaseModel):
    advisory_id: str
    package: str
    title: str
    body: str
    draft: bool = True
    edit: PinEdit


class Skipped(BaseModel):
    advisory_id: str
    package: str
    reason: str


class FixPlan(BaseModel):
    prs: list[FixPR] = []
    skipped: list[Skipped] = []


def impact_text(f: Finding) -> str:
    """Plain-language impact, deterministic (no LLM). Never claims the code is safe."""
    r = f.reachability
    parts = [f"{f.package} {f.pinned} has a known vulnerability ({f.advisory_id}): {f.summary}."]
    if r.status == "reachable":
        e = r.evidence[0]
        parts.append(f"Your code uses the affected code at {e.file}:{e.line}.")
    elif r.status == "unreachable":
        parts.append(
            "No use of the affected code was found by a static check; "
            "that is not a guarantee, so still plan the upgrade."
        )
    else:
        parts.append(
            "Whether your code uses the affected code could not be determined; "
            "treat it as reachable and review it."
        )
    if r.context_note:
        parts.append(f"Sandbox: {r.context_note}.")
    if r.precondition:
        parts.append(f"Precondition: {r.precondition}")
    parts.append(
        f"Upgrade to {f.fixed_version}."
        if f.fixed_version
        else "The advisory lists no fixed version."
    )
    return " ".join(parts)


def _symbol_entry(adv: Advisory, symbols: dict[str, SymbolEntry]) -> SymbolEntry | None:
    # Architecture step 4(a), OSV ecosystem_specific symbols, is not used: no recorded advisory
    # carries such a field, so its shape is unverified (TODO(verify)). Curated file only.
    return next((symbols[i] for i in (adv.id, *adv.aliases) if i in symbols), None)


def scan_vulns(
    parsed: ParsedRequirements,
    osv: OsvClient,
    symbols: dict[str, SymbolEntry],
    source_root: Path,
    cfg: Settings,
    requirements_file: str = "requirements.txt",
    framework: dict[str, FrameworkRule] | None = None,
) -> VulnScan:
    scan = VulnScan(unsupported=list(parsed.unsupported), requirements_file=requirements_file)
    try:
        id_lists = osv.query_batch([(p.name, p.version) for p in parsed.pins])
    except OsvError as e:
        scan.errors.append(str(e))
        return scan
    for pin, ids in zip(parsed.pins, id_lists, strict=True):
        seen: set[str] = set()
        for vid in ids:
            try:
                adv = osv.get_vuln(vid)
            except OsvError as e:
                scan.errors.append(f"{vid}: {e}")
                continue
            if adv is None or not is_affected(adv, pin.name, pin.version):
                continue  # withdrawn, or the advisory's own ranges exclude this pin
            if adv.id in seen:
                continue
            seen.update({adv.id, *adv.aliases})  # PYSEC/GHSA duplicates of one issue
            entry = _symbol_entry(adv, symbols)
            reach = scan_tree(
                source_root,
                entry.symbols if entry else None,
                entry.confidence if entry else "stated",
                template_filters=entry.template_filters if entry else None,
                template_extensions=tuple(cfg.cve.template_extensions),
                context_symbols=entry.context_symbols if entry else None,
                precondition=entry.precondition if entry else "",
            )
            reach = apply_framework(reach, source_root, pin.name, framework or {})
            sev = extract_severity(adv)
            f = Finding(
                package=pin.name, pinned=pin.version, pin_line=pin.line, advisory_id=adv.id,
                aliases=adv.aliases, summary=adv.summary, severity=sev.band, cvss=sev.cvss,
                fixed_version=lowest_fixed(adv, pin.name, pin.version), reachability=reach,
            )  # fmt: skip
            f.impact = impact_text(f)
            scan.findings.append(f)
    return scan


def record_scan(scan: VulnScan, cfg: Settings, audit: AuditLog) -> None:
    audit.record(
        "cve", "scan", cfg.repo, cfg.mode,
        {"advisories": sorted(f.advisory_id for f in scan.findings)},
        "completed",
        f"findings={len(scan.findings)} errors={len(scan.errors)} "
        f"unsupported_lines={len(scan.unsupported)}",
    )  # fmt: skip


def _below_min(f: Finding, cfg: Settings) -> bool:
    """Unknown severity is never filtered out: hiding it would be inventing a low rating."""
    return f.severity != "unknown" and _ORDER[f.severity] < _ORDER[cfg.cve.min_severity]


def plan_fixes(scan: VulnScan, cfg: Settings, audit: AuditLog) -> FixPlan:
    if cfg.mode != "dry-run":
        audit.record(
            "cve", "create_fix_pr", cfg.repo, cfg.mode, {}, "refused",
            "apply mode not supported until the create-PR API is verified",
        )  # fmt: skip
        raise ConfigError("cve plan supports only mode: dry-run until the PR API is verified")
    plan = FixPlan()
    for f in sorted(scan.findings, key=lambda f: (f.package, f.advisory_id)):
        if f.fixed_version is None:
            reason = "no fixed version listed in the advisory"
            plan.skipped.append(
                Skipped(advisory_id=f.advisory_id, package=f.package, reason=reason)
            )
            continue
        if _below_min(f, cfg):
            reason = f"severity {f.severity} is below min_severity {cfg.cve.min_severity}"
            plan.skipped.append(
                Skipped(advisory_id=f.advisory_id, package=f.package, reason=reason)
            )
            continue
        edit = PinEdit(
            file=scan.requirements_file, line=f.pin_line,
            old=f"{f.package}=={f.pinned}", new=f"{f.package}=={f.fixed_version}",
        )  # fmt: skip
        rec = audit.record(
            "cve", "create_fix_pr", f.package, cfg.mode,
            {"advisory": f.advisory_id, "from": f.pinned, "to": f.fixed_version},
            "planned",
            f"draft PR for {f.advisory_id} severity={f.severity} "
            f"reachability={f.reachability.status}",
        )  # fmt: skip
        body = (
            f"{f.impact}\n\nChange: line {edit.line} of {edit.file}: {edit.old} -> {edit.new}\n"
            f"Severity: {f.severity}" + (f" ({f.cvss})" if f.cvss else "") + "\n"
            f"Reachability: {f.reachability.label}\n\n"
            f"Generated by RepOpsKit cve · dry_run=True · audit_id={rec.audit_id}"
        )
        plan.prs.append(
            FixPR(
                advisory_id=f.advisory_id,
                package=f.package,
                edit=edit,
                body=body,
                title=f"fix(deps): bump {f.package} to {f.fixed_version} ({f.advisory_id})",
            )  # fmt: skip
        )
    return plan
