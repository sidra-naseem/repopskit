"""Rolling median + MAD robust z-score per (workflow, job) duration. Durations are seconds."""

from __future__ import annotations

import statistics
from collections import defaultdict
from dataclasses import dataclass
from typing import NamedTuple

from repopskit.config import AnomalySettings

MAD_SCALE = 0.6745  # makes MAD comparable to a standard deviation for normal data
MAD_FLOOR_FRACTION = 0.01  # of the median: keeps a perfectly flat history from dividing by zero


class JobSample(NamedTuple):
    workflow: str
    job: str
    run_id: int
    seconds: float


@dataclass
class Scored:
    workflow: str
    job: str
    run_id: int
    seconds: float
    median: float
    mad: float
    z: float
    flagged: bool = False
    sustained: bool = False  # part of >= sustained_runs consecutive flagged runs


def robust_z(x: float, window: list[float]) -> float:
    """Iglewicz-Hoaglin modified z: 0.6745 * (x - median) / MAD, MAD floored at 1% of the median."""
    med = statistics.median(window)
    mad = statistics.median(abs(v - med) for v in window)
    mad = max(mad, MAD_FLOOR_FRACTION * abs(med), 1e-9)
    return MAD_SCALE * (x - med) / mad


def detect(samples: list[JobSample], cfg: AnomalySettings) -> list[Scored]:
    """Score each run against the previous `window_runs` runs of its own series.

    Samples must be chronological. Only slowdowns (z above threshold) are flagged.
    """
    series: dict[tuple[str, str], list[JobSample]] = defaultdict(list)
    for s in samples:
        series[(s.workflow, s.job)].append(s)
    out: list[Scored] = []
    for items in series.values():
        scored = _score_series(items, cfg)
        _mark_sustained(scored, cfg.sustained_runs)
        out.extend(scored)
    return out


def _score_series(items: list[JobSample], cfg: AnomalySettings) -> list[Scored]:
    scored: list[Scored] = []
    for i, s in enumerate(items):
        window = [h.seconds for h in items[max(0, i - cfg.window_runs) : i]]
        if len(window) < cfg.min_history:
            continue
        med = statistics.median(window)
        mad = statistics.median(abs(v - med) for v in window)
        z = robust_z(s.seconds, window)
        scored.append(
            Scored(s.workflow, s.job, s.run_id, s.seconds, med, mad, z, flagged=z > cfg.threshold)
        )
    return scored


def _mark_sustained(scored: list[Scored], n: int) -> None:
    i = 0
    while i < len(scored):
        if not scored[i].flagged:
            i += 1
            continue
        j = i
        while j < len(scored) and scored[j].flagged:
            j += 1
        if j - i >= n:
            for s in scored[i:j]:
                s.sustained = True
        i = j
