"""CI log triage: ordered regex rules, then an audited LLM for undecided logs."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from pydantic import BaseModel

from repopskit.llm.wrapper import AuditedLLM

Category = Literal[
    "test_failure", "dependency", "timeout", "lint_or_type", "infra", "build", "unknown"
]
CATEGORIES: tuple[str, ...] = (
    "test_failure",
    "dependency",
    "timeout",
    "lint_or_type",
    "infra",
    "build",
    "unknown",
)
TAIL_CHARS = 6000  # the cause is almost always near the end of a log
LLM_CHARS = 3000
LLM_MAX_TOKENS = 60
_PROMPT = Path(__file__).resolve().parents[1] / "llm" / "prompts" / "log_triage.md"

RULES: dict[str, list[re.Pattern[str]]] = {
    category: [re.compile(p, re.I | re.M) for p in patterns]
    for category, patterns in {
        "infra": [
            r"connection reset by peer",
            r"no space left on device",
            r"\b50[234] (service unavailable|bad gateway|gateway time-?out)",
            r"runner has received a shutdown signal",
            r"rate limit exceeded",
        ],
        "timeout": [
            r"exceeded the maximum execution time",
            r"step timed out after",
            r"\bTimeoutError\b",
        ],
        "dependency": [
            r"ResolutionImpossible",
            r"No matching distribution found",
            r"Could not find a version that satisfies",
            r"ModuleNotFoundError",
            r"conflicting dependencies",
        ],
        "lint_or_type": [
            r"^Found \d+ errors? in \d+ files?",
            r"^Found \d+ errors?\.",
            r"\bwould reformat\b",
            r"\[(return-value|name-defined|attr-defined|arg-type|assignment)\]",
            r"^\S+:\d+:\d+: [A-Z]\d{3,4} ",
        ],
        "build": [
            r"\bSyntaxError\b",
            r"subprocess-exited-with-error",
            r"Failed building wheel",
        ],
        "test_failure": [
            r"^FAILED \S+::",
            r"^=+ \d+ failed",
            r"\b\d+ failed, \d+ passed",
            r"^E +AssertionError",
        ],
    }.items()
}
_TOKENS = re.compile(
    r"(gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|xox[abprs]-[A-Za-z0-9-]{10,}"
    r"|sk-[A-Za-z0-9_-]{20,}|AKIA[0-9A-Z]{16}|bearer\s+\S+)",
    re.I,
)


@dataclass(frozen=True)
class RuleResult:
    category: str | None
    ambiguous: bool  # two or more categories matched, so the rules refuse to pick
    matched: tuple[str, ...]


@dataclass(frozen=True)
class TriageResult:
    category: str
    source: Literal["rule", "llm", "fallback"]


class Verdict(BaseModel):
    category: Category


def redact(text: str) -> str:
    return _TOKENS.sub("[REDACTED]", text)


def triage_rules(log: str) -> RuleResult:
    """Decide only when exactly one category matches; otherwise abstain."""
    tail = log[-TAIL_CHARS:]
    hits = tuple(c for c, pats in RULES.items() if any(p.search(tail) for p in pats))
    if len(hits) == 1:
        return RuleResult(hits[0], False, hits)
    return RuleResult(None, len(hits) > 1, hits)


def triage(log: str, llm: AuditedLLM | None) -> TriageResult:
    res = triage_rules(log)
    if res.category is not None:
        return TriageResult(res.category, "rule")
    if llm is None:
        return TriageResult("unknown", "fallback")
    text = redact(log)[-LLM_CHARS:].replace("<", "(").replace(">", ")")
    verdict = llm.complete_json(
        _PROMPT.read_text(encoding="utf-8"),
        f"<log>\n{text}\n</log>",
        Verdict,
        Verdict(category="unknown"),
        max_tokens=LLM_MAX_TOKENS,
        purpose="log_triage",
    )
    return TriageResult(verdict.category, "llm" if verdict.category != "unknown" else "fallback")
