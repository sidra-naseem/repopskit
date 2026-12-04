"""data/vuln_symbols.yml: only the P2 and P3 advisories, each sourced to a recorded reference."""

from pathlib import Path

import pytest

from repopskit.cve.osv import FixtureOsvClient
from repopskit.cve.symbols import load_symbols
from repopskit.errors import ConfigError

ROOT = Path(__file__).resolve().parents[2]
FIX = ROOT / "tests" / "fixtures" / "osv"


def test_shipped_file_has_only_p2_and_p3() -> None:
    assert set(load_symbols(ROOT / "data" / "vuln_symbols.yml")) == {
        "GHSA-v9pg-7xvm-68hf",
        "GHSA-cpwx-vrp4-4pq7",
    }


@pytest.mark.parametrize("gid", ["GHSA-v9pg-7xvm-68hf", "GHSA-cpwx-vrp4-4pq7"])
def test_every_source_url_is_a_reference_of_the_recorded_advisory(gid: str) -> None:
    entry = load_symbols(ROOT / "data" / "vuln_symbols.yml")[gid]
    adv = FixtureOsvClient(FIX).get_vuln(gid)
    assert adv is not None
    assert entry.source in {r.url for r in adv.references}


def test_p3_is_the_attr_filter_sourced_to_the_fix_commit() -> None:
    syms = load_symbols(ROOT / "data" / "vuln_symbols.yml")
    p3 = syms["GHSA-cpwx-vrp4-4pq7"]
    assert p3.symbols == ["jinja2.filters.do_attr"]
    assert p3.template_filters == ["attr"]
    assert p3.source.endswith("/commit/90457bbf33b8662926ae65cdde4c4c32e756e403")
    assert p3.context_symbols == ["jinja2.sandbox"]  # precondition, not the symbol
    assert "attacker-controlled templates" in p3.precondition
    assert not any(x.startswith("jinja2.sandbox") for x in p3.symbols)
    assert syms["GHSA-v9pg-7xvm-68hf"].confidence == "stated"


def test_entry_without_source_is_rejected(tmp_path: Path) -> None:
    f = tmp_path / "s.yml"
    f.write_text("GHSA-x:\n  package: p\n  symbols: [p.f]\n  confidence: stated\n")
    with pytest.raises(ConfigError):
        load_symbols(f)


def test_missing_file_is_empty_mapping(tmp_path: Path) -> None:
    assert load_symbols(tmp_path / "none.yml") == {}
