"""Triage evaluation on the labelled log set: rules only, plus an optional LLM stand-in stage."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ValidationError

from repopskit.config import TriageSettings
from repopskit.errors import MLError
from repopskit.llm.wrapper import AuditedLLM
from repopskit.ml.triage import CATEGORIES, Rule, TriageResult, triage


class LabelledLog(BaseModel):
    id: str
    label: str
    source: str  # "real" or "synthetic"
    ambiguous: bool = False
    note: str = ""
    log: str


class LabelledSet(BaseModel):
    dev_ids: list[str]
    test_ids: list[str]
    logs: list[LabelledLog]


def load_labelled(path: Path) -> LabelledSet:
    try:
        data = LabelledSet.model_validate(json.loads(path.read_text(encoding="utf-8")))
    except (OSError, json.JSONDecodeError, ValidationError) as e:
        raise MLError(f"cannot read labelled logs {path}: {e}") from e
    ids = [x.id for x in data.logs]
    if len(set(ids)) != len(ids) or set(data.dev_ids) & set(data.test_ids):
        raise MLError("labelled logs: duplicate ids or dev/test overlap")
    if not (set(data.dev_ids) | set(data.test_ids)) <= set(ids):
        raise MLError("labelled logs: dev/test ids that are not in logs")
    bad = {x.label for x in data.logs} - set(CATEGORIES)
    if bad:
        raise MLError(f"labelled logs: unknown labels {sorted(bad)}")
    return data


@dataclass(frozen=True)
class CategoryScore:
    category: str
    precision: float | None  # None when nothing was predicted as this category
    recall: float | None  # None when no log has this label
    support: int


@dataclass(frozen=True)
class TriageEval:
    split: str
    total: int
    by_source: dict[str, int]
    rule_resolved: int
    routed_to_llm: int  # not decided by rules (answered by the LLM stage or its fallback)
    llm_answered: int  # of those, answered with a non-unknown category
    unknown: int
    accuracy: float
    scores: tuple[CategoryScore, ...]
    confusion: dict[str, dict[str, int]]  # label -> predicted -> count
    rules_only_correct: int  # of the rule-resolved logs, how many match the label
    correct_by_source: dict[str, tuple[int, int]]  # source -> (correct, total), all stages
    wrong_ids: tuple[str, ...] = field(default_factory=tuple)


def _div(a: int, b: int) -> float | None:
    return a / b if b else None


def evaluate_triage(
    data: LabelledSet,
    split: Literal["dev", "test"],
    rules: tuple[Rule, ...],
    settings: TriageSettings,
    llm: AuditedLLM | None = None,
) -> TriageEval:
    ids = set(data.dev_ids if split == "dev" else data.test_ids)
    items = [x for x in data.logs if x.id in ids]
    results: list[tuple[LabelledLog, TriageResult]] = [
        (x, triage(x.log, llm, settings, rules)) for x in items
    ]
    conf: dict[str, dict[str, int]] = {a: {b: 0 for b in CATEGORIES} for a in CATEGORIES}
    for x, r in results:
        conf[x.label][r.category] += 1
    scores = []
    for c in CATEGORIES:
        tp = conf[c][c]
        predicted = sum(conf[a][c] for a in CATEGORIES)
        actual = sum(conf[c].values())
        scores.append(CategoryScore(c, _div(tp, predicted), _div(tp, actual), actual))
    rule = [(x, r) for x, r in results if r.source == "rule"]
    by_source: dict[str, int] = {}
    for x in items:
        by_source[x.source] = by_source.get(x.source, 0) + 1
    return TriageEval(
        split=split,
        total=len(items),
        by_source=by_source,
        rule_resolved=len(rule),
        routed_to_llm=len(results) - len(rule),
        llm_answered=sum(1 for _, r in results if r.source == "llm"),
        unknown=sum(1 for _, r in results if r.category == "unknown"),
        accuracy=sum(1 for x, r in results if x.label == r.category) / len(items) if items else 0.0,
        scores=tuple(scores),
        confusion=conf,
        rules_only_correct=sum(1 for x, r in rule if x.label == r.category),
        correct_by_source={
            src: (sum(1 for x, r in results if x.source == src and x.label == r.category), n)
            for src, n in by_source.items()
        },
        wrong_ids=tuple(x.id for x, r in results if x.label != r.category),
    )
