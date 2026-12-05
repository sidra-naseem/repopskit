import hashlib
import json
import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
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
        ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache", "*.db"),
    )
    return dest


def snapshot(root: Path) -> dict[str, str]:
    """Relative path -> sha256 of the file content."""
    return {
        str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(root.rglob("*"))
        if p.is_file() and "__pycache__" not in p.parts
    }


def test_embedded_clean_text_matches_committed_app() -> None:
    for item in pp.ITEMS:
        if item.clean is None:
            assert not (CLEAN_APP / item.path).exists(), item.path
        else:
            text = (CLEAN_APP / item.path).read_bytes().decode().replace("\r\n", "\n")
            assert text == item.clean, item.path


def test_apply_plants_everything(target: Path) -> None:
    assert pp.run(target, revert=False) == 0
    assert set(pp.state(target).values()) == {"planted"}
    assert sorted(planted_truth.load(target), key=lambda k: int(k[1:])) == [
        f"P{i}" for i in range(1, 11)
    ]


def test_apply_is_idempotent(target: Path) -> None:
    pp.run(target, revert=False)
    first = snapshot(target)
    pp.run(target, revert=False)
    assert snapshot(target) == first


def test_plant_then_revert_yields_identical_file_hashes(target: Path) -> None:
    before = snapshot(target)
    pp.run(target, revert=False)
    assert snapshot(target) != before
    assert pp.run(target, revert=True) == 0
    assert snapshot(target) == before


def test_planted_problems_json_survives_plant_and_revert(target: Path) -> None:
    path = target / "planted_problems.json"
    before = path.read_bytes()
    pp.run(target, revert=False)
    assert path.read_bytes() == before
    pp.run(target, revert=True)
    assert path.read_bytes() == before


def test_committed_ground_truth_matches_script() -> None:
    committed = planted_truth.load(CLEAN_APP)
    assert committed == {p["id"]: p for p in pp.GROUND_TRUTH}


def test_ground_truth_has_required_fields_for_all_ten() -> None:
    assert [p["id"] for p in pp.GROUND_TRUTH] == [f"P{i}" for i in range(1, 11)]
    for p in pp.GROUND_TRUTH:
        for key in planted_truth.REQUIRED_KEYS:
            assert p[key], (p["id"], key)


def test_history_entries_point_to_generator_truth_and_seed() -> None:
    for p in pp.GROUND_TRUTH[5:]:
        assert p["location"] == [pp.HISTORY_TRUTH]
        assert p["details"]["seed"] == pp.gen_history.DEFAULT_SEED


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
    p1 = next(p for p in pp.GROUND_TRUTH if p["id"] == "P1")["details"]["packages"]
    assert "jinja2" not in {x["name"] for x in p1}
    for pkg in (x["name"] for x in p1):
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
    p4 = planted_truth.load(target)["P4"]["location"]
    assert len(p4) == 4
    for test_id in p4:
        assert f"def {test_id.split('::')[1]}(" in source
    assert "time.sleep" in (target / "tests/test_orders_bulk.py").read_text()


def test_ground_truth_validation_rejects_bad_entries(tmp_path: Path) -> None:
    with pytest.raises(ValueError):
        planted_truth.merge(tmp_path, [{"id": "P1"}])
    with pytest.raises(ValueError):
        planted_truth.validate({**pp.GROUND_TRUTH[0], "id": "P99"})
    with pytest.raises(ValueError):
        planted_truth.validate({**pp.GROUND_TRUTH[0], "location": []})


def test_p1_pins_have_no_osv_advisory_in_recorded_batch() -> None:
    batch = json.loads((ROOT / "tests/fixtures/osv/querybatch_p1_candidates.json").read_text())
    answers = {
        (q["package"]["name"], q["version"]): r
        for q, r in zip(batch["request"]["queries"], batch["response"]["results"], strict=True)
    }
    p1 = next(p for p in pp.GROUND_TRUTH if p["id"] == "P1")["details"]["packages"]
    assert p1
    for pkg in p1:
        assert answers[(pkg["name"], pkg["pinned"])] == {}, pkg
