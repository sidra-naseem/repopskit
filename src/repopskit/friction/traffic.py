"""Traffic controller: labels, duplicate and bot-spam detection, batching. Plans only."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass

from repopskit.config import TrafficSettings
from repopskit.friction.types import PrRec


@dataclass(frozen=True)
class LabelAction:
    number: int
    labels: tuple[str, ...]
    reasons: tuple[str, ...]


@dataclass(frozen=True)
class DuplicateGroup:
    title: str
    author: str
    files: tuple[str, ...]
    numbers: tuple[int, ...]
    keep: int  # the oldest (lowest number)
    close: tuple[int, ...]


@dataclass(frozen=True)
class Spam:
    author: str
    numbers: tuple[int, ...]
    limit: int


@dataclass(frozen=True)
class Batch:
    author: str
    files: tuple[str, ...]
    numbers: tuple[int, ...]
    titles: tuple[str, ...]


@dataclass(frozen=True)
class TrafficPlan:
    labels: tuple[LabelAction, ...]
    duplicates: tuple[DuplicateGroup, ...]
    spam: tuple[Spam, ...]
    batches: tuple[Batch, ...]


def _labels(p: PrRec, cfg: TrafficSettings) -> LabelAction:
    labels: list[str] = []
    reasons: list[str] = []
    for prefix, label in cfg.path_labels.items():
        hit = [f for f in p.files if f.startswith(prefix)]
        if hit and label not in labels:
            labels.append(label)
            reasons.append(f"{label}: {hit[0]}")
    if p.lines is not None:
        size = (
            "size:S"
            if p.lines <= cfg.size_small_lines
            else "size:M"
            if p.lines <= cfg.size_large_lines
            else "size:L"
        )
        labels.append(size)
        reasons.append(f"{size}: {p.lines} changed lines")
    if p.is_bot:
        labels.append("bot")
        reasons.append("bot: author type is Bot")
    return LabelAction(p.number, tuple(labels), tuple(reasons))


def plan_traffic(prs: Iterable[PrRec], cfg: TrafficSettings) -> TrafficPlan:
    open_prs = sorted((p for p in prs if p.state == "open"), key=lambda p: p.number)
    same: dict[tuple[str, str, tuple[str, ...]], list[PrRec]] = defaultdict(list)
    bot_open: dict[str, list[PrRec]] = defaultdict(list)
    by_files: dict[tuple[str, tuple[str, ...]], list[PrRec]] = defaultdict(list)
    for p in open_prs:
        files = tuple(sorted(p.files))
        same[(p.author, " ".join(p.title.lower().split()), files)].append(p)
        if p.is_bot:
            bot_open[p.author].append(p)
            by_files[(p.author, files)].append(p)
    dups = tuple(
        DuplicateGroup(
            g[0].title,
            g[0].author,
            key[2],
            tuple(x.number for x in g),
            g[0].number,
            tuple(x.number for x in g[1:]),
        )  # fmt: skip
        for key, g in sorted(same.items(), key=lambda kv: kv[1][0].number)
        if len(g) > 1
    )
    spam = tuple(
        Spam(a, tuple(x.number for x in g), cfg.bot_spam_open_limit)
        for a, g in sorted(bot_open.items())
        if len(g) > cfg.bot_spam_open_limit
    )
    batches = tuple(
        Batch(a, files, tuple(x.number for x in g), tuple(sorted({x.title for x in g})))
        for (a, files), g in sorted(by_files.items(), key=lambda kv: kv[1][0].number)
        if len({x.title for x in g}) >= cfg.batch_min_prs
    )
    return TrafficPlan(tuple(_labels(p, cfg) for p in open_prs), dups, spam, batches)
