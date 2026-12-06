"""Group similar failures: normalise volatile tokens, then group by identical signature.

Deterministic exact grouping, no model (ADR-025). Output order: count desc, then signature.
"""

from __future__ import annotations

import hashlib
import re
from collections import defaultdict
from dataclasses import dataclass

_SUBS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(\.\d+)?Z?"), "<ts>"),
    (re.compile(r"0x[0-9a-fA-F]+"), "<hex>"),
    (re.compile(r"\b[0-9a-f]{7,64}\b"), "<hash>"),
    (re.compile(r"[A-Za-z]:\\[^\s'\"):]+|(?<![\w.])/[^\s'\"):]+"), "<path>"),
    (re.compile(r"\b\w+(?:[\\/]\w+)+\.\w+"), "<path>"),
    (re.compile(r"\d+(\.\d+)?"), "<n>"),
)
_KEY_LINE = re.compile(r"^(E\s|FAILED |ERROR |\w*(Error|Exception)\b)")
_SIG_LINES = 4


def normalise(text: str) -> str:
    for pat, repl in _SUBS:
        text = pat.sub(repl, text)
    return text


def signature(log: str) -> str:
    """The last few error lines (or last lines when none), normalised, blank lines dropped."""
    lines = [ln.strip() for ln in log.splitlines() if ln.strip()]
    keyed = [ln for ln in lines if _KEY_LINE.match(ln)]
    chosen = (keyed or lines)[-_SIG_LINES:]
    return "\n".join(normalise(ln) for ln in chosen)


@dataclass(frozen=True)
class Cluster:
    key: str  # sha256 prefix of the signature
    signature: str
    count: int
    example: str  # id or path of the first member in input order
    members: tuple[str, ...]


def cluster_logs(logs: list[tuple[str, str]]) -> list[Cluster]:
    """`logs` is (id, text) pairs; members keep input order."""
    groups: dict[str, list[str]] = defaultdict(list)
    for name, text in logs:
        groups[signature(text)].append(name)
    out = [
        Cluster(hashlib.sha256(sig.encode()).hexdigest()[:10], sig, len(m), m[0], tuple(m))
        for sig, m in groups.items()
    ]
    return sorted(out, key=lambda c: (-c.count, c.signature))
