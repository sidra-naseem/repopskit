"""Friction miner: pure functions from history records to findings with numeric evidence."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime
from statistics import median
from typing import Literal

from repopskit.config import FrictionSettings
from repopskit.friction.types import History

Severity = Literal["high", "medium", "low"]
_RANK = {"high": 0, "medium": 1, "low": 2}
Evidence = dict[str, int | float | str]


@dataclass(frozen=True)
class Finding:
    kind: Literal["stale_pr", "retried_job", "slow_job", "long_queue"]
    key: str  # stable identity within a kind; used for issue dedupe
    severity: Severity
    title: str
    evidence: Evidence
    ids: tuple[int, ...]  # PR numbers or run ids the numbers come from
    proposed_fix: str


def _severity(value: float, threshold: float, high_factor: float) -> Severity:
    return "high" if value >= threshold * high_factor else "medium"


def _stale(h: History, cfg: FrictionSettings, now: datetime) -> list[Finding]:
    out = []
    for p in h.prs:
        age = (now - p.created_at).total_seconds() / 3600  # hours
        if p.state != "open" or p.is_bot or p.review_count > 0 or age <= cfg.stale_pr_hours:
            continue
        out.append(
            Finding(
                "stale_pr",
                str(p.number),
                _severity(age, cfg.stale_pr_hours, 2.5),  # 2.5 x 48h = 5 days
                f"PR #{p.number} open {age / 24:.1f} days without a review",
                {"age_hours": round(age, 1), "reviews": 0, "threshold_hours": cfg.stale_pr_hours},
                (p.number,),
                "Assign a reviewer or close the PR; ask in the team channel if it is blocked.",
            )
        )
    return out


def _retried(h: History, cfg: FrictionSettings) -> list[Finding]:
    runs = {r.id: r for r in h.runs}
    # (workflow, job name) -> run ids, one per execution
    by_job: dict[tuple[str, str], list[int]] = defaultdict(list)
    for j in h.jobs:
        if j.run_id in runs:
            by_job[(runs[j.run_id].workflow, j.name)].append(j.run_id)
    groups: dict[tuple[str, tuple[int, ...], int], list[str]] = defaultdict(list)
    for (workflow, name), run_ids in by_job.items():
        if len(run_ids) < cfg.min_runs:
            continue
        retried = tuple(sorted(i for i in run_ids if runs[i].attempt > 1))
        if len(retried) / len(run_ids) > cfg.retry_rate_threshold:
            groups[(workflow, retried, len(run_ids))].append(name)
    out = []
    for (workflow, retried, total), names in groups.items():
        rate = len(retried) / total
        names.sort()
        out.append(
            Finding(
                "retried_job",
                f"{workflow}/{names[0]}" if len(names) == 1 else f"{workflow}/*",
                _severity(rate, cfg.retry_rate_threshold, 2.0),
                f"{','.join(names)} re-run in {rate:.0%} of executions",
                {
                    "rate": round(rate, 3),
                    "retried": len(retried),
                    "executions": total,
                    "jobs": ",".join(names),
                    "workflow": workflow,
                },
                retried,
                "Find the failing step in the re-run attempts; fix or quarantine the flaky test.",
            )
        )
    return out


def _slow(h: History, cfg: FrictionSettings) -> list[Finding]:
    wf = {r.id: r.workflow for r in h.runs}
    by_job: dict[tuple[str, str], list[tuple[int, float]]] = defaultdict(list)
    for j in h.jobs:
        if j.started_at and j.completed_at and j.run_id in wf:
            span = (j.completed_at - j.started_at).total_seconds() / 60  # minutes
            by_job[(wf[j.run_id], j.name)].append((j.run_id, span))
    out = []
    for (workflow, name), rows in by_job.items():
        med = median(m for _, m in rows)  # minutes
        if len(rows) < cfg.min_runs or med < cfg.slow_job_minutes:
            continue
        out.append(
            Finding(
                "slow_job",
                f"{workflow}/{name}",
                _severity(med, cfg.slow_job_minutes, 2.0),
                f"job {name} median {med:.1f} min",
                {
                    "median_minutes": round(med, 2),
                    "threshold_minutes": cfg.slow_job_minutes,
                    "executions": len(rows),
                    "workflow": workflow,
                },
                tuple(sorted(r for r, m in rows if m >= cfg.slow_job_minutes)),
                "Profile the job; cache dependencies or split independent steps.",
            )
        )
    return out


def _queue(h: History, cfg: FrictionSettings) -> list[Finding]:
    by_wf: dict[str, list[tuple[int, float]]] = defaultdict(list)
    for r in h.runs:
        if r.run_started_at:
            by_wf[r.workflow].append((r.id, (r.run_started_at - r.created_at).total_seconds() / 60))
    out = []
    for wf, rows in by_wf.items():
        med = median(m for _, m in rows)  # minutes
        if len(rows) < cfg.min_runs or med < cfg.long_queue_minutes:
            continue
        out.append(
            Finding(
                "long_queue",
                wf,
                _severity(med, cfg.long_queue_minutes, 2.0),
                f"workflow {wf} waits a median {med:.1f} min to start",
                {
                    "median_queue_minutes": round(med, 2),
                    "threshold_minutes": cfg.long_queue_minutes,
                    "runs": len(rows),
                },
                tuple(sorted(r for r, m in rows if m >= cfg.long_queue_minutes)),
                "Check runner capacity or concurrency limits for this workflow.",
            )
        )
    return out


def mine(h: History, cfg: FrictionSettings, now: datetime) -> list[Finding]:
    """All findings, most severe first, then by kind and key (deterministic)."""
    found = _stale(h, cfg, now) + _retried(h, cfg) + _slow(h, cfg) + _queue(h, cfg)
    return sorted(found, key=lambda f: (_RANK[f.severity], f.kind, f.key))
