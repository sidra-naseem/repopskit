"""Rules-only triage accuracy on labelled log fixtures (the LLM stage is never measured here)."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from repopskit.errors import MLError
from repopskit.ml.triage import triage_rules


@dataclass(frozen=True)
class TriageEval:
    total: int
    covered: int  # logs the rules decided
    correct: int  # covered logs whose category equals the label
    abstained: tuple[str, ...]  # file names left for the LLM
    wrong: tuple[str, ...]

    @property
    def coverage(self) -> float:
        return self.covered / self.total if self.total else 0.0

    @property
    def covered_accuracy(self) -> float:
        return self.correct / self.covered if self.covered else 0.0


def evaluate_triage(logs_dir: Path) -> TriageEval:
    try:
        labels: dict[str, str] = json.loads((logs_dir / "labels.json").read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as e:
        raise MLError(f"cannot read labels in {logs_dir}: {e}") from e
    abstained: list[str] = []
    wrong: list[str] = []
    correct = 0
    for name, label in sorted(labels.items()):
        try:
            text = (logs_dir / name).read_text(encoding="utf-8")
        except OSError as e:
            raise MLError(f"cannot read {name}: {e}") from e
        got = triage_rules(text).category
        if got is None:
            abstained.append(name)
        elif got == label:
            correct += 1
        else:
            wrong.append(name)
    covered = len(labels) - len(abstained)
    return TriageEval(len(labels), covered, correct, tuple(abstained), tuple(wrong))
