"""MTTR and SLA-breach math (days; strict > for breach)."""

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from repopskit.config import CveSettings
from repopskit.cve.report import CveRecord, build_report, load_records
from repopskit.errors import ConfigError

T0 = datetime(2026, 1, 1, tzinfo=UTC)
NOW = T0 + timedelta(days=100)
SLA = CveSettings().sla_days  # critical 2, high 7, medium 30, low 90


def rec(i: str, sev: str, found: float, fixed: float | None) -> CveRecord:
    return CveRecord(
        id=i,
        package="p",
        severity=sev,  # type: ignore[arg-type]
        detected_at=T0 + timedelta(days=found),
        fixed_at=None if fixed is None else T0 + timedelta(days=fixed),
    )


def test_mttr_is_mean_days_to_fix_per_severity_and_overall() -> None:
    rep = build_report(
        [rec("a", "high", 0, 2), rec("b", "high", 10, 14), rec("c", "low", 0, 9)], SLA, NOW
    )
    assert rep.by_severity["high"].mttr_days == pytest.approx(3.0)
    assert rep.by_severity["low"].mttr_days == pytest.approx(9.0)
    assert rep.overall_mttr_days == pytest.approx((2 + 4 + 9) / 3)


def test_mttr_none_when_nothing_closed() -> None:
    rep = build_report([rec("a", "high", 0, None)], SLA, NOW)
    assert rep.by_severity["high"].mttr_days is None
    assert rep.overall_mttr_days is None


def test_closed_exactly_at_sla_is_not_a_breach_one_day_over_is() -> None:
    rep = build_report([rec("ok", "high", 0, 7), rec("late", "high", 0, 7.5)], SLA, NOW)
    assert [b.id for b in rep.breaches] == ["late"]
    assert rep.breaches[0].days_over == pytest.approx(0.5)
    assert rep.breaches[0].open is False


def test_open_record_aged_exactly_the_sla_is_not_a_breach() -> None:
    rep = build_report([rec("n", "critical", 98, None)], SLA, NOW)  # age 2.0d == sla 2
    assert rep.breaches == []


def test_open_record_one_hour_past_sla_is_a_breach() -> None:
    r = CveRecord(
        id="o", package="p", severity="critical",
        detected_at=NOW - timedelta(days=2, hours=1), fixed_at=None,
    )  # fmt: skip
    assert [b.id for b in build_report([r], SLA, NOW).breaches] == ["o"]


def test_open_record_over_sla_is_breach_and_counted_open() -> None:
    rep = build_report([rec("o", "medium", 60, None)], SLA, NOW)  # age 40 > 30
    assert rep.breaches[0].open is True
    assert rep.breaches[0].days_over == pytest.approx(10.0)
    assert (rep.by_severity["medium"].open, rep.by_severity["medium"].closed) == (1, 0)


def test_unknown_severity_uses_the_high_sla_and_is_labelled() -> None:
    rep = build_report([rec("u", "unknown", 0, 8)], SLA, NOW)
    assert rep.breaches[0].sla_days == 7
    assert "unknown" in rep.by_severity
    assert any("high" in n for n in rep.notes)


def test_load_records_from_json_and_bad_file(tmp_path: Path) -> None:
    f = tmp_path / "r.json"
    f.write_text(
        json.dumps(
            [
                {
                    "id": "a",
                    "package": "p",
                    "severity": "low",
                    "detected_at": "2026-01-01T00:00:00Z",
                    "fixed_at": None,
                }
            ]
        )  # fmt: skip
    )
    assert load_records(f)[0].severity == "low"
    f.write_text("{")
    with pytest.raises(ConfigError):
        load_records(f)
