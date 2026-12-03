"""Shared domain models (skeleton; fields are added by the phase that first needs them)."""

from typing import Literal

from pydantic import BaseModel, ConfigDict

from repopskit.config import Severity

FindingSeverity = Severity | Literal["unknown"]
Mode = Literal["dry-run", "apply"]


class _External(BaseModel):
    """Base for payloads from GitHub/OSV/PyPI: ignore unknown fields."""

    model_config = ConfigDict(extra="ignore")


class Finding(_External):
    kind: str
    severity: FindingSeverity = "unknown"
    evidence: dict[str, str | int | float] = {}
    proposed_fix: str = ""


class Action(BaseModel):
    """One audit record (planned or executed action); see architecture.md §Audit."""

    ts: str
    module: str
    action: str
    target: str
    mode: Mode
    inputs_hash: str
    outcome: str
    reason: str
    audit_id: str
