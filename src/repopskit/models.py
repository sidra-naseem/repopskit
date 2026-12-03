"""Shared domain models (skeleton; fields are added by the phase that first needs them)."""

from typing import Literal

from pydantic import BaseModel, ConfigDict

Severity = Literal["low", "medium", "high", "critical", "unknown"]


class _External(BaseModel):
    """Base for payloads from GitHub/OSV/PyPI: ignore unknown fields."""

    model_config = ConfigDict(extra="ignore")


class Finding(_External):
    kind: str
    severity: Severity = "unknown"
    evidence: dict[str, str | int | float] = {}
    proposed_fix: str = ""
