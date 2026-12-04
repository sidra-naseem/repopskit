"""Ground-truth file helpers shared by plant_problems.py and gen_history.py.

`planted_problems.json` lives in the OrderTrack directory (committed) and maps
problem ids (P1..P10) to what a RepOpsKit module must find. Writers merge by id, so the two
scripts can run in any order and are idempotent.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

FILENAME = "planted_problems.json"
REQUIRED_KEYS = (
    "id",
    "kind",
    "location",
    "expected_module",
    "expected_detection",
    "how_to_verify",
)
VALID_IDS = tuple(f"P{i}" for i in range(1, 11))


def validate(problem: dict[str, Any]) -> None:
    missing = [k for k in REQUIRED_KEYS if k not in problem]
    if missing:
        raise ValueError(f"problem {problem.get('id')!r} missing keys: {missing}")
    if problem["id"] not in VALID_IDS:
        raise ValueError(f"unknown problem id {problem['id']!r}")
    if not isinstance(problem["location"], list) or not problem["location"]:
        raise ValueError("location must be a non-empty list")


def load(target: Path) -> dict[str, dict[str, Any]]:
    path = target / FILENAME
    if not path.exists():
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    return {p["id"]: p for p in data.get("problems", [])}


def save(target: Path, problems: dict[str, dict[str, Any]]) -> None:
    path = target / FILENAME
    if not problems:
        path.unlink(missing_ok=True)
        return
    ordered = [problems[k] for k in sorted(problems, key=lambda s: int(s[1:]))]
    text = json.dumps({"schema_version": 1, "problems": ordered}, indent=2, sort_keys=True)
    path.write_text(text + "\n", encoding="utf-8", newline="\n")


def merge(target: Path, new: list[dict[str, Any]]) -> None:
    for p in new:
        validate(p)
    current = load(target)
    current.update({p["id"]: p for p in new})
    save(target, current)


def remove(target: Path, ids: list[str]) -> None:
    current = load(target)
    for i in ids:
        current.pop(i, None)
    save(target, current)
