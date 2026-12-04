"""Severity from advisory data only. No CVSS arithmetic: a vector is shown, never converted."""

from typing import Literal

from pydantic import BaseModel

from repopskit.cve.models import Advisory

Band = Literal["low", "medium", "high", "critical", "unknown"]

# Labels GitHub-reviewed advisories carry in database_specific.severity (seen in recorded fixtures).
_BANDS: dict[str, Band] = {
    "LOW": "low",
    "MODERATE": "medium",
    "MEDIUM": "medium",
    "HIGH": "high",
    "CRITICAL": "critical",
}


class SeverityInfo(BaseModel):
    band: Band = "unknown"
    cvss: str | None = None


def extract_severity(adv: Advisory) -> SeverityInfo:
    raw = adv.database_specific.get("severity")
    band: Band = _BANDS.get(raw.upper(), "unknown") if isinstance(raw, str) else "unknown"
    cvss = next((s.score for s in adv.severity if s.score), None)
    return SeverityInfo(band=band, cvss=cvss)
