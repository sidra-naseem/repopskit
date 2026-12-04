"""MTTR and SLA-breach report. All durations are in days (float); breach means strictly over SLA."""

import json
from datetime import datetime
from pathlib import Path

from pydantic import BaseModel, ConfigDict, ValidationError

from repopskit.config import Severity
from repopskit.cve.severity import Band
from repopskit.errors import ConfigError

_SEC_PER_DAY = 86400.0
_UNKNOWN_SLA_FROM: Severity = "high"


class CveRecord(BaseModel):
    """One vulnerability's life: detected, and fixed (None while open)."""

    model_config = ConfigDict(extra="ignore")
    id: str
    package: str
    severity: Band
    detected_at: datetime
    fixed_at: datetime | None = None


class SeverityStats(BaseModel):
    open: int = 0
    closed: int = 0
    mttr_days: float | None = None


class Breach(BaseModel):
    id: str
    package: str
    severity: Band
    sla_days: int
    days_over: float
    open: bool


class CveReport(BaseModel):
    by_severity: dict[str, SeverityStats] = {}
    overall_mttr_days: float | None = None
    breaches: list[Breach] = []
    notes: list[str] = []


def load_records(path: Path) -> list[CveRecord]:
    try:
        raw = json.loads(path.read_text("utf-8"))
        if not isinstance(raw, list):
            raise ValueError("top level must be a list")
        return [CveRecord.model_validate(r) for r in raw]
    except (OSError, ValueError, ValidationError) as e:
        raise ConfigError(f"bad CVE records file {path}: {e}") from e


def build_report(
    records: list[CveRecord], sla_days: dict[Severity, int], now: datetime
) -> CveReport:
    rep = CveReport()
    durations: dict[str, list[float]] = {}
    all_closed: list[float] = []
    for r in sorted(records, key=lambda r: (r.detected_at, r.id)):
        stats = rep.by_severity.setdefault(r.severity, SeverityStats())
        end = r.fixed_at or now
        days = (end - r.detected_at).total_seconds() / _SEC_PER_DAY
        if r.fixed_at:
            stats.closed += 1
            durations.setdefault(r.severity, []).append(days)
            all_closed.append(days)
        else:
            stats.open += 1
        if r.severity == "unknown":
            note = f"unknown severity uses the '{_UNKNOWN_SLA_FROM}' SLA"
            if note not in rep.notes:
                rep.notes.append(note)
        sev: Severity = _UNKNOWN_SLA_FROM if r.severity == "unknown" else r.severity
        limit = sla_days[sev]
        if days > limit:
            rep.breaches.append(
                Breach(id=r.id, package=r.package, severity=r.severity, sla_days=limit,
                       days_over=days - limit, open=r.fixed_at is None)
            )  # fmt: skip
    for sev_name, ds in durations.items():
        rep.by_severity[sev_name].mttr_days = sum(ds) / len(ds)
    rep.overall_mttr_days = sum(all_closed) / len(all_closed) if all_closed else None
    return rep
