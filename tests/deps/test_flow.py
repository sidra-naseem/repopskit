import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from repopskit.audit import AuditLog
from repopskit.clock import FixedClock
from repopskit.config import Settings
from repopskit.deps.flow import Signals, plan_updates, scan_updates
from repopskit.deps.parser import parse_requirements
from repopskit.deps.pypi import FixturePyPIClient
from repopskit.errors import ConfigError

FIX = Path(__file__).resolve().parents[1] / "fixtures" / "pypi"
CLOCK = FixedClock(datetime(2026, 12, 4, tzinfo=UTC))
# P1 as planted in examples/ordertrack (P2/P3 pins belong to Phase 6).
PLANTED = """\
fastapi==0.165.0
pydantic==2.13.5
Jinja2==3.1.5
python-multipart==0.0.30
requests==2.33.1
-r other.txt
"""


def scan():  # type: ignore[no-untyped-def]
    return scan_updates(parse_requirements(PLANTED), FixturePyPIClient(FIX))


def audit_lines(tmp_path: Path) -> list[dict]:  # type: ignore[type-arg]
    return [json.loads(x) for x in (tmp_path / "a.jsonl").read_text("utf-8").splitlines()]


def test_scan_finds_p1_updates_and_reports_gaps() -> None:
    s = scan()
    got = {c.name: (c.current, c.target, c.bump) for c in s.candidates}
    assert got == {
        "requests": ("2.33.1", "2.34.2", "minor"),
        "pydantic": ("2.13.5", "2.14.4", "minor"),
    }
    assert sorted(s.no_data) == ["fastapi", "jinja2", "python-multipart"]
    assert len(s.unsupported) == 1


def test_plan_dry_run_p1(tmp_path: Path) -> None:
    cfg = Settings(repo="o/r")
    plan = plan_updates(scan(), {}, cfg, CLOCK, AuditLog(tmp_path / "a.jsonl", CLOCK))
    assert [u.name for u in plan.updates] == ["pydantic", "requests"]
    assert all(u.risk.score == 20 and not u.auto_merge.allowed for u in plan.updates)
    (pr,) = plan.prs
    assert pr.group == "pypi/minor" and pr.draft
    assert "dry_run=True" in pr.body and "audit_id=" in pr.body
    recs = audit_lines(tmp_path)
    assert {r["action"] for r in recs} == {"propose_update", "create_dependency_pr"}
    assert all(r["mode"] == "dry-run" and r["module"] == "deps" for r in recs)


def test_signals_change_score_and_decision(tmp_path: Path) -> None:
    cfg = Settings.model_validate(
        {"repo": "o/r", "dependencies": {"auto_merge": {"enabled": True, "max_risk_score": 20,
                                                         "allowed_bumps": ["minor"]}}}
    )  # fmt: skip
    sig = {
        "requests": Signals(ci="green"),
        "pydantic": Signals(ci="green", changelog="Removed a deprecated API"),
    }
    plan = plan_updates(scan(), sig, cfg, CLOCK, AuditLog(tmp_path / "a.jsonl", CLOCK))
    by = {u.name: u for u in plan.updates}
    assert by["requests"].auto_merge.allowed
    assert by["pydantic"].risk.score == 35 and not by["pydantic"].auto_merge.allowed


def test_apply_mode_refused_and_audited(tmp_path: Path) -> None:
    cfg = Settings(repo="o/r", mode="apply")
    with pytest.raises(ConfigError):
        plan_updates(scan(), {}, cfg, CLOCK, AuditLog(tmp_path / "a.jsonl", CLOCK))
    assert audit_lines(tmp_path)[-1]["outcome"] == "refused"


def test_yanked_latest_not_chosen() -> None:
    from repopskit.deps.pypi import PackageInfo
    from repopskit.deps.versions import ReleaseInfo

    t = datetime(2026, 1, 1, tzinfo=UTC)

    class C:
        def get_package(self, name: str) -> PackageInfo:
            rs = [
                ReleaseInfo(version="1.0.0", uploaded=t),
                ReleaseInfo(version="1.1.0", uploaded=t),
                ReleaseInfo(version="1.2.0", uploaded=t, yanked=True),
            ]
            return PackageInfo(name=name, latest="1.2.0", releases=rs)

    s = scan_updates(parse_requirements("a==1.0.0\n"), C())
    assert s.candidates[0].target == "1.1.0"


def test_up_to_date_listed() -> None:
    s = scan_updates(parse_requirements("requests==2.34.2\n"), FixturePyPIClient(FIX))
    assert s.up_to_date == ["requests"] and s.candidates == []
