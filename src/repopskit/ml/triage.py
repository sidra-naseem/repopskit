"""CI log triage: a regex rule table (YAML), then an audited LLM for undecided logs."""

from __future__ import annotations

import functools
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ValidationError

from repopskit.config import TriageSettings
from repopskit.errors import MLError
from repopskit.llm.wrapper import AuditedLLM

Category = Literal["infra", "flaky", "real_bug", "dependency", "unknown"]
CATEGORIES: tuple[str, ...] = ("infra", "flaky", "real_bug", "dependency", "unknown")
LLM_MAX_TOKENS = 60
DEFAULT_RULES = Path(__file__).resolve().parents[3] / "data" / "triage_rules.yml"
_PROMPT = Path(__file__).resolve().parents[1] / "llm" / "prompts" / "log_triage.md"
_TOKENS = re.compile(
    r"(gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|xox[abprs]-[A-Za-z0-9-]{10,}"
    r"|sk-[A-Za-z0-9_-]{20,}|AKIA[0-9A-Z]{16}|bearer\s+\S+)",
    re.I,
)


class RuleSpec(BaseModel):
    id: str
    category: Category
    pattern: str
    comment: str


class RuleFile(BaseModel):
    rules: list[RuleSpec]


@dataclass(frozen=True)
class Rule:
    id: str
    category: str
    regex: re.Pattern[str]
    comment: str


@dataclass(frozen=True)
class RuleResult:
    category: str | None
    ambiguous: bool  # two or more categories matched, so the rules refuse to pick
    matched: tuple[str, ...]  # rule ids that matched


@dataclass(frozen=True)
class TriageResult:
    category: str
    source: Literal["rule", "llm", "fallback"]


class Verdict(BaseModel):
    category: Category


def load_rules(path: Path = DEFAULT_RULES) -> tuple[Rule, ...]:
    try:
        spec = RuleFile.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))
        ids = [r.id for r in spec.rules]
        if len(set(ids)) != len(ids):
            raise MLError(f"duplicate rule ids in {path}")
        return tuple(
            Rule(r.id, r.category, re.compile(r.pattern, re.I | re.M), r.comment)
            for r in spec.rules
        )
    except (OSError, yaml.YAMLError, ValidationError, re.error) as e:
        raise MLError(f"cannot load triage rules {path}: {e}") from e


def redact(text: str) -> str:
    return _TOKENS.sub("[REDACTED]", text)


@functools.cache
def _default_rules() -> tuple[Rule, ...]:
    return load_rules()


def triage_rules(
    log: str, rules: tuple[Rule, ...] | None = None, tail_chars: int = 6000
) -> RuleResult:
    """Decide only when exactly one category matches; otherwise abstain."""
    use = rules if rules is not None else _default_rules()
    tail = log[-tail_chars:]
    ids = tuple(r.id for r in use if r.regex.search(tail))
    cats = {r.category for r in use if r.id in ids}
    if len(cats) == 1:
        return RuleResult(next(iter(cats)), False, ids)
    return RuleResult(None, len(cats) > 1, ids)


def llm_user_message(log: str, max_chars: int) -> str:
    """Redact first, then keep the tail, so a secret cut by the boundary cannot survive."""
    text = redact(log)[-max_chars:].replace("<", "(").replace(">", ")")
    return f"<log>\n{text}\n</log>"


def triage(
    log: str,
    llm: AuditedLLM | None,
    settings: TriageSettings | None = None,
    rules: tuple[Rule, ...] | None = None,
) -> TriageResult:
    cfg = settings or TriageSettings()
    res = triage_rules(log, rules, cfg.rule_tail_chars)
    if res.category is not None:
        return TriageResult(res.category, "rule")
    if llm is None:
        return TriageResult("unknown", "fallback")
    verdict = llm.complete_json(
        _PROMPT.read_text(encoding="utf-8"),
        llm_user_message(log, cfg.llm_max_log_chars),
        Verdict,
        Verdict(category="unknown"),
        max_tokens=LLM_MAX_TOKENS,
        purpose="log_triage",
    )
    return TriageResult(verdict.category, "llm" if verdict.category != "unknown" else "fallback")
