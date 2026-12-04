"""CVE scan and dry-run fix plan on the recorded P2/P3 advisories (no network)."""

import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from repopskit.audit import AuditLog
from repopskit.clock import FixedClock
from repopskit.config import CveSettings, Settings
from repopskit.cve.flow import plan_fixes, record_scan, scan_vulns
from repopskit.cve.osv import FixtureOsvClient
from repopskit.cve.symbols import load_symbols
from repopskit.deps.parser import parse_requirements
from repopskit.errors import ConfigError

T0 = datetime(2026, 12, 4, tzinfo=UTC)
ROOT = Path(__file__).resolve().parents[2]
FIX = ROOT / "tests" / "fixtures" / "osv"
REQ = "Jinja2==3.1.5\npython-multipart==0.0.30\nrequests==2.33.1\n"


@pytest.fixture
def app(tmp_path: Path) -> Path:
    src = tmp_path / "src"
    (src / "app").mkdir(parents=True)
    (src / "app" / "forms.py").write_text(
        "from python_multipart import parse_form\n\n\n"
        "def h(a, b):\n    parse_form(a, b, None, None)\n"
    )
    (src / "app" / "ui.py").write_text("from jinja2 import Environment\n")
    return src


def run(app: Path, cfg: Settings | None = None):  # type: ignore[no-untyped-def]
    cfg = cfg or Settings(repo="o/r")
    return cfg, scan_vulns(
        parse_requirements(REQ),
        FixtureOsvClient(FIX),
        load_symbols(ROOT / "data" / "vuln_symbols.yml"),
        app,
        cfg,
    )


def test_scan_finds_p2_reachable_with_call_evidence(app: Path) -> None:
    _, scan = run(app)
    f = next(x for x in scan.findings if x.advisory_id == "GHSA-v9pg-7xvm-68hf")
    assert (f.package, f.pinned, f.fixed_version, f.severity) == (
        "python-multipart", "0.0.30", "0.0.31", "low",
    )  # fmt: skip
    assert f.reachability.status == "reachable"
    ev = f.reachability.evidence[0]
    assert (ev.file, ev.line, ev.kind) == ("app/forms.py", 5, "call")


def test_scan_finds_p3_unreachable_with_caveat_wording(app: Path) -> None:
    (app / "app" / "templates").mkdir()
    (app / "app" / "templates" / "index.html").write_text("<p>{{ order.id }}</p>\n")
    _, scan = run(app)
    f = next(x for x in scan.findings if x.advisory_id == "GHSA-cpwx-vrp4-4pq7")
    assert (f.fixed_version, f.severity) == ("3.1.6", "medium")
    assert f.reachability.status == "unreachable"
    assert f.reachability.label == (
        "unreachable (1 template file(s) scanned; "
        "dynamic template loading and user-supplied templates are not detected)"
    )
    assert (
        f.reachability.context_note == "jinja2.sandbox is not used (no import or reference found)"
    )
    assert "Dynamic template loading and user-supplied templates" in f.reachability.limits


def test_unaffected_pins_have_no_findings(app: Path) -> None:
    _, scan = run(app)
    assert {f.package for f in scan.findings} == {"python-multipart", "jinja2"}


def test_advisory_without_symbol_data_is_unknown_and_flagged(app: Path) -> None:
    cfg = Settings(repo="o/r")
    scan = scan_vulns(parse_requirements(REQ), FixtureOsvClient(FIX), {}, app, cfg)
    assert {f.reachability.status for f in scan.findings} == {"unknown"}
    assert all(
        f.reachability.needs_human and f.reachability.treated_as_reachable for f in scan.findings
    )


def test_withdrawn_advisory_is_skipped(app: Path, tmp_path: Path) -> None:
    d = tmp_path / "osv"
    d.mkdir()
    adv = json.loads((FIX / "GHSA-v9pg-7xvm-68hf.json").read_text("utf-8"))
    adv["withdrawn"] = "2026-10-01T00:00:00Z"
    (d / "a.json").write_text(json.dumps(adv))
    scan = scan_vulns(
        parse_requirements("python-multipart==0.0.30\n"),
        FixtureOsvClient(d), {}, app, Settings(repo="o/r"),
    )  # fmt: skip
    assert scan.findings == []


def test_impact_text_is_plain_language_and_deterministic(app: Path) -> None:
    _, scan = run(app)
    f = next(x for x in scan.findings if x.advisory_id == "GHSA-v9pg-7xvm-68hf")
    assert "python-multipart 0.0.30" in f.impact
    assert "app/forms.py:5" in f.impact
    assert "0.0.31" in f.impact


def test_plan_is_dry_run_draft_pr_editing_the_pin_line_and_audited(
    app: Path, tmp_path: Path
) -> None:
    cfg, scan = run(app, Settings(repo="o/r", cve=CveSettings(min_severity="low")))
    audit = AuditLog(tmp_path / "audit.jsonl", FixedClock(T0))
    plan = plan_fixes(scan, cfg, audit)
    pr = next(p for p in plan.prs if p.advisory_id == "GHSA-v9pg-7xvm-68hf")
    assert pr.draft is True
    assert (pr.edit.line, pr.edit.old, pr.edit.new) == (
        2,
        "python-multipart==0.0.30",
        "python-multipart==0.0.31",
    )
    assert pr.title == "fix(deps): bump python-multipart to 0.0.31 (GHSA-v9pg-7xvm-68hf)"
    assert "dry_run=True" in pr.body and "audit_id=" in pr.body
    lines = (tmp_path / "audit.jsonl").read_text().splitlines()
    assert len(lines) == len(plan.prs) == 2
    assert all(
        json.loads(x)["module"] == "cve" and json.loads(x)["mode"] == "dry-run" for x in lines
    )
    assert not (app / "requirements.txt").exists()  # nothing was written


def test_plan_refuses_apply_mode_and_audits_refusal(app: Path, tmp_path: Path) -> None:
    cfg, scan = run(app, Settings(repo="o/r", mode="apply"))
    audit = AuditLog(tmp_path / "audit.jsonl", FixedClock(T0))
    with pytest.raises(ConfigError):
        plan_fixes(scan, cfg, audit)
    assert (
        json.loads((tmp_path / "audit.jsonl").read_text().splitlines()[0])["outcome"] == "refused"
    )


def test_plan_skips_below_min_severity_but_never_unknown(app: Path, tmp_path: Path) -> None:
    cfg, scan = run(app)  # min_severity medium: LOW P2 skipped, MODERATE P3 kept
    plan = plan_fixes(scan, cfg, AuditLog(tmp_path / "a.jsonl", FixedClock(T0)))
    assert [p.advisory_id for p in plan.prs] == ["GHSA-cpwx-vrp4-4pq7"]
    assert [s.advisory_id for s in plan.skipped] == ["GHSA-v9pg-7xvm-68hf"]
    scan2 = scan_vulns(parse_requirements(REQ), FixtureOsvClient(FIX), {}, app, cfg)
    for f in scan2.findings:
        f.severity = "unknown"
    plan2 = plan_fixes(scan2, cfg, AuditLog(tmp_path / "b.jsonl", FixedClock(T0)))
    assert len(plan2.prs) == 2


def test_no_fixed_version_means_no_pr_and_a_note(app: Path, tmp_path: Path) -> None:
    cfg, scan = run(app)
    for f in scan.findings:
        f.fixed_version = None
    plan = plan_fixes(scan, cfg, AuditLog(tmp_path / "a.jsonl", FixedClock(T0)))
    assert plan.prs == []
    assert all("no fixed version" in s.reason for s in plan.skipped)


def test_record_scan_writes_one_audit_line(app: Path, tmp_path: Path) -> None:
    cfg, scan = run(app)
    record_scan(scan, cfg, AuditLog(tmp_path / "a.jsonl", FixedClock(T0)))
    rec = json.loads((tmp_path / "a.jsonl").read_text().splitlines()[0])
    assert (rec["module"], rec["action"], rec["outcome"]) == ("cve", "scan", "completed")
