"""Append-only JSONL audit log: one record per planned or executed action."""

import hashlib
import json
from pathlib import Path
from typing import Any

from pydantic import BaseModel

from repopskit.clock import Clock


class Action(BaseModel):
    ts: str
    module: str
    action: str
    target: str
    mode: str
    inputs_hash: str
    outcome: str
    reason: str
    audit_id: str


def _sha(obj: Any) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True, default=str).encode()).hexdigest()


class AuditLog:
    def __init__(self, path: Path, clock: Clock) -> None:
        self._path = path
        self._clock = clock

    def record(
        self,
        module: str,
        action: str,
        target: str,
        mode: str,
        inputs: dict[str, Any],
        outcome: str,
        reason: str,
    ) -> Action:
        ts = self._clock.now().isoformat()
        rec = Action(
            ts=ts,
            module=module,
            action=action,
            target=target,
            mode=mode,
            inputs_hash=_sha(inputs),
            outcome=outcome,
            reason=reason,
            audit_id=_sha([ts, module, action, target])[:12],
        )
        self._path.parent.mkdir(parents=True, exist_ok=True)
        with self._path.open("a", encoding="utf-8") as f:
            f.write(rec.model_dump_json() + "\n")
        return rec
