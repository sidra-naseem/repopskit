"""Pull request metrics. All durations in hours."""

from datetime import datetime
from statistics import median
from typing import Any

from repopskit.metrics.types import Pull


def _hours(a: datetime, b: datetime) -> float:
    return (b - a).total_seconds() / 3600


def pr_metrics(pulls: list[Pull], now: datetime, stale_hours: int = 48) -> dict[str, Any]:
    review = [_hours(p.created_at, p.first_review_at) for p in pulls if p.first_review_at]
    cycle = [_hours(p.created_at, p.merged_at) for p in pulls if p.merged_at]
    stale = sum(1 for p in pulls if p.state == "open" and _hours(p.created_at, now) > stale_hours)
    return {
        "count": len(pulls),
        "merged": sum(1 for p in pulls if p.merged_at),
        "bot_share": (sum(p.is_bot for p in pulls) / len(pulls)) if pulls else None,
        "median_time_to_first_review_h": median(review) if review else None,
        "median_cycle_time_h": median(cycle) if cycle else None,
        "median_size": median([p.size for p in pulls]) if pulls else None,
        "stale_open": stale,
    }
