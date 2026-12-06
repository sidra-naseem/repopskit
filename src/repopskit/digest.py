"""Weekly Markdown digest: a pure renderer over already-computed metrics and findings."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from repopskit.friction.miner import Finding
from repopskit.ml.flaky import FlakyFinding


def _n(x: float | None, unit: str = "", digits: int = 1) -> str:
    return "n/a" if x is None else f"{x:.{digits}f}{unit}"


def _pct(x: float | None) -> str:
    return "n/a" if x is None else f"{x * 100:.1f}%"


def _line(text: object) -> str:
    """One line of untrusted text, so it cannot start a heading or a table row."""
    return " ".join(str(text).split()).replace("|", "/").lstrip("#>-* ")


def _metrics(m: dict[str, Any]) -> list[str]:
    d, p, c = m["dora"], m["pull_requests"], m["ci"]
    jobs = ", ".join(f"{k} {_n(v, ' s', 0)}" for k, v in c["median_job_duration_s"].items())
    return [
        f"Window: last {m['window_days']} days.",
        "",
        "**DORA**",
        f"- deployment frequency: {_n(d['deployment_frequency_per_week'], ' per week')}",
        f"- lead time: {_n(d['lead_time_h'], ' h')}",
        f"- change failure rate: {_pct(d['change_failure_rate'])}",
        f"- time to restore: {_n(d['time_to_restore_h'], ' h')}",
        "",
        "**Pull requests**",
        f"- opened: {p['count']}, merged: {p['merged']}, stale open: {p['stale_open']}",
        f"- median time to first review: {_n(p['median_time_to_first_review_h'], ' h')}",
        f"- median cycle time: {_n(p['median_cycle_time_h'], ' h')}",
        f"- bot share: {_pct(p['bot_share'])}",
        "",
        "**CI**",
        f"- runs: {c['runs']}, success rate: {_pct(c['success_rate'])}, "
        f"retry rate: {_pct(c['retry_rate'])}",
        f"- median queue: {_n(c['median_queue_s'], ' s', 0)}",
        f"- median job duration: {jobs or 'n/a'}",
    ]


def _flaky(items: list[FlakyFinding], threshold: float) -> list[str]:
    shown = [f for f in items if f.probability >= threshold or f.rule_flag]
    if not shown:
        return ["No flaky tests flagged."]
    out = ["| test | P(flaky) | rule | failed attempts | wasted min (upper bound) |",
           "|---|---|---|---|---|"]  # fmt: skip
    out += [
        f"| {_line(f.test_id)} | {f.probability:.3f} | {'yes' if f.rule_flag else 'no'} "
        f"| {f.failed_attempts} | {f.wasted_minutes:.1f} |"
        for f in shown
    ]
    return out


def _findings(items: list[Finding]) -> list[str]:
    if not items:
        return ["No friction findings."]
    out = []
    for f in items:
        ev = ", ".join(f"{k}={v}" for k, v in f.evidence.items())
        ids = ", ".join(str(i) for i in f.ids[:10])
        out.append(f"- **{f.severity}** `{f.kind}` {_line(f.title)} ({_line(ev)}; ids: {ids})")
    return out


def render_digest(
    week_ending: datetime,
    metrics: dict[str, Any] | None,
    flaky: list[FlakyFinding] | None,
    findings: list[Finding] | None,
    flaky_threshold: float,
    notes: list[str],
) -> str:
    """Sections whose input is None say 'not available'; nothing is filled in from defaults."""
    na = "Not available (no input given)."
    parts = [f"# Weekly digest, week ending {week_ending.date().isoformat()}", ""]
    parts += [f"> {_line(n)}" for n in notes] + ([""] if notes else [])
    parts += ["## Delivery and CI metrics", ""]
    parts += _metrics(metrics) if metrics is not None else [na]
    parts += ["", "## Flaky tests", ""]
    parts += _flaky(flaky, flaky_threshold) if flaky is not None else [na]
    parts += ["", "## Friction findings", ""]
    parts += _findings(findings) if findings is not None else [na]
    return "\n".join(parts) + "\n"
