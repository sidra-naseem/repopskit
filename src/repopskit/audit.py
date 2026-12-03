"""Append-only JSONL audit log: one record per planned or executed action."""

import hashlib
import json
from pathlib import Path
from typing import Any

from repopskit.clock import Clock
from repopskit.models import Action, Mode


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
        mode: Mode,
        inputs: dict[str, Any],
        outcome: str,
        reason: str,
    ) -> Action:
        ts = self._clock.now().isoformat()
        inputs_hash = _sha(inputs)
        rec = Action(
            ts=ts,
            module=module,
            action=action,
            target=target,
            mode=mode,
            inputs_hash=inputs_hash,
            outcome=outcome,
            reason=reason,
            audit_id=_sha([ts, module, action, target, inputs_hash])[:12],
        )
        self._path.parent.mkdir(parents=True, exist_ok=True)
        with self._path.open("a", encoding="utf-8") as f:
            f.write(rec.model_dump_json() + "\n")
        return rec
