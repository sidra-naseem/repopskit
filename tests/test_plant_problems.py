import json
import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import plant_problems as pp  # noqa: E402
import planted_truth  # noqa: E402

CLEAN_APP = ROOT / "examples" / "ordertrack"


@pytest.fixture
def target(tmp_path: Path) -> Path:
    dest = tmp_path / "ordertrack"
    shutil.copytree(
        CLEAN_APP,
        dest,
        ignore=shutil.ignore_patterns(
            "__pycache__", ".pytest_cache", "*.db", "planted_problems.json"
        ),
    )
    return dest


def snapshot(root: Path) -> dict[str, bytes]:
    return {
        str(p.relative_to(root)): p.read_bytes()
        for p in sorted(root.rglob("*"))
        if p.is_file() and "__pycache__" not in p.parts
    }


def test_embedded_clean_text_matches_committed_app() -> None:
    assert not (CLEAN_APP / "planted_problems.json").exists()
    for item in pp.ITEMS:
        if item.clean is None:
            assert not (CLEAN_APP / item.path).exists(), item.path
        else:
            text = (CLEAN_APP / item.path).read_bytes().decode().replace("\r\n", "\n")
            assert text == item.clean, item.path


def test_apply_plants_everything(target: Path) -> None:
    assert pp.run(target, revert=False) == 0
    assert set(pp.state(target).values()) == {"planted"}
    truth = planted_truth.load(target)
    assert sorted(truth) == ["P1", "P2", "P3", "P4", "P5"]


def test_apply_is_idempotent(target: Path) -> None:
    pp.run(target, revert=False)
    first = snapshot(target)
    pp.run(target, revert=False)
    assert snapshot(target) == first


def test_revert_restores_clean_app_exactly(target: Path) -> None:
    before = snapshot(target)
    pp.run(target, revert=False)
    assert pp.run(target, revert=True) == 0
    assert snapshot(target) == before
    assert not (target / "planted_problems.json").exists()


def test_revert_on_clean_is_noop(target: Path) -> None:
    before = snapshot(target)
    assert pp.run(target, revert=True) == 0
    assert snapshot(target) == before


def test_dry_run_changes_nothing(target: Path) -> None:
    before = snapshot(target)
    assert pp.run(target, revert=False, dry_run=True) == 0
    assert snapshot(target) == before


def test_refuses_to_overwrite_unknown_content(target: Path) -> None:
    (target / "requirements.txt").write_text("fastapi\n")
    assert pp.run(target, revert=False) == 2
    assert (target / "requirements.txt").read_text() == "fastapi\n"
    assert not (target / "app" / "forms.py").exists()
    assert pp.run(target, revert=False, force=True) == 0


def test_cli_status_and_revert(target: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert pp.main(["--target", str(target)]) == 0
    assert pp.main(["--target", str(target), "--status"]) == 0
    assert "planted  requirements.txt" in capsys.readouterr().out
    assert pp.main(["--target", str(target), "--revert"]) == 0
    assert set(pp.state(target).values()) == {"clean"}


def test_p1_pins_are_older_than_clean() -> None:
    fixture = json.loads((ROOT / "tests/fixtures/pypi/ordertrack_planted_pins.json").read_text())
    for pkg in ("requests", "pydantic", "jinja2"):
        assert fixture[pkg]["pinned_exists"] and not fixture[pkg]["pinned_yanked"]
        assert fixture[pkg]["pinned"] != fixture[pkg]["latest"]
        assert f"{pkg}=={fixture[pkg]['pinned']}".lower() in pp.PLANTED_REQUIREMENTS.lower()


def test_p2_p3_advisories_are_recorded_fixtures() -> None:
    by_id = {p["id"]: p for p in pp.GROUND_TRUTH}
    for pid in ("P2", "P3"):
        details = by_id[pid]["details"]
        osv = json.loads((ROOT / details["source"]).read_text(encoding="utf-8"))
        assert osv["id"] == details["advisory"]
        assert set(details["aliases"]) <= set(osv["aliases"])
        events = osv["affected"][0]["ranges"][0]["events"]
        assert {"fixed": details["fixed"]} in events
        pinned = f"{details['package']}=={details['pinned']}".lower()
        assert pinned in pp.PLANTED_REQUIREMENTS.lower()


def test_p2_symbol_used_and_p3_symbol_unused(target: Path) -> None:
    pp.run(target, revert=False)
    sources = {p: p.read_text() for p in (target / "app").rglob("*.py")}
    assert any("parse_form(" in s for s in sources.values())
    assert not any("sandbox" in s.lower() for s in sources.values())


def test_planted_source_is_blind(target: Path) -> None:
    pp.run(target, revert=False)
    for item in pp.ITEMS:
        assert "planted" not in item.planted.lower(), item.path
    flaky = (target / "tests/test_regressions.py").read_text()
    assert "flaky" not in flaky.lower() and "# " not in flaky


def test_p4_ground_truth_names_existing_tests(target: Path) -> None:
    pp.run(target, revert=False)
    source = (target / "tests/test_regressions.py").read_text()
    p4 = planted_truth.load(target)["P4"]["details"]["tests"]
    assert len(p4) == 4
    for t in p4:
        assert f"def {t['id'].split('::')[1]}(" in source
    assert "time.sleep" in (target / "tests/test_orders_bulk.py").read_text()


def test_ground_truth_validation_rejects_bad_entries(tmp_path: Path) -> None:
    with pytest.raises(ValueError):
        planted_truth.merge(tmp_path, [{"id": "P1"}])
    with pytest.raises(ValueError):
        planted_truth.validate(
            {"id": "P99", "title": "", "module": "", "kind": "", "files": [], "details": {}}
        )
