"""OSV client tests: offline only (respx + recorded fixtures)."""

import json
from pathlib import Path

import httpx
import pytest
import respx

from repopskit.cve.osv import FixtureOsvClient, HttpOsvClient
from repopskit.errors import OsvError

FIX = Path(__file__).resolve().parents[1] / "fixtures" / "osv"
BASE = "https://api.osv.dev"


def test_fixture_client_reads_recorded_advisory() -> None:
    adv = FixtureOsvClient(FIX).get_vuln("GHSA-v9pg-7xvm-68hf")
    assert adv is not None
    assert adv.id == "GHSA-v9pg-7xvm-68hf"
    assert "CVE-2026-53540" in adv.aliases
    assert any(r.url.endswith("GHSA-v9pg-7xvm-68hf") for r in adv.references)


def test_fixture_client_unknown_id_is_none() -> None:
    assert FixtureOsvClient(FIX).get_vuln("GHSA-nope") is None


def test_fixture_query_batch_matches_recorded_pins() -> None:
    res = FixtureOsvClient(FIX).query_batch(
        [("python-multipart", "0.0.30"), ("python-multipart", "0.0.31"), ("jinja2", "3.1.5")]
    )
    assert res[0] == ["GHSA-v9pg-7xvm-68hf"]
    assert res[1] == []
    assert res[2] == ["GHSA-cpwx-vrp4-4pq7"]


@respx.mock
def test_http_querybatch_then_vuln_get() -> None:
    batch = json.loads((FIX / "querybatch_p1_candidates.json").read_text("utf-8"))
    route = respx.post(f"{BASE}/v1/querybatch").mock(
        return_value=httpx.Response(200, json=batch["response"])
    )
    got = HttpOsvClient(sleep=lambda _: None).query_batch(
        [
            ("requests", "2.33.1"),
            ("requests", "2.32.5"),
            ("pydantic", "2.13.5"),
            ("pydantic", "2.12.5"),
        ]
    )
    assert got == [[], ["GHSA-gc5v-m9x4-r6x2", "PYSEC-2026-2275"], [], []]
    sent = json.loads(route.calls[0].request.content)
    assert sent["queries"][0] == {
        "package": {"name": "requests", "ecosystem": "PyPI"},
        "version": "2.33.1",
    }
    body = json.loads((FIX / "GHSA-gc5v-m9x4-r6x2.json").read_text("utf-8"))
    respx.get(f"{BASE}/v1/vulns/GHSA-gc5v-m9x4-r6x2").mock(
        return_value=httpx.Response(200, json=body)
    )
    adv = HttpOsvClient(sleep=lambda _: None).get_vuln("GHSA-gc5v-m9x4-r6x2")
    assert adv is not None and adv.id == "GHSA-gc5v-m9x4-r6x2"


@respx.mock
def test_http_vuln_404_is_none() -> None:
    respx.get(f"{BASE}/v1/vulns/X").mock(return_value=httpx.Response(404))
    assert HttpOsvClient(sleep=lambda _: None).get_vuln("X") is None


@respx.mock
def test_http_retries_5xx_then_succeeds_and_gives_up() -> None:
    route = respx.post(f"{BASE}/v1/querybatch").mock(
        side_effect=[httpx.Response(503), httpx.Response(200, json={"results": [{}]})]
    )
    assert HttpOsvClient(sleep=lambda _: None).query_batch([("a", "1")]) == [[]]
    assert route.call_count == 2
    respx.post(f"{BASE}/v1/querybatch").mock(return_value=httpx.Response(500))
    with pytest.raises(OsvError):
        HttpOsvClient(max_retries=1, sleep=lambda _: None).query_batch([("a", "1")])


@respx.mock
def test_http_result_count_mismatch_is_error() -> None:
    respx.post(f"{BASE}/v1/querybatch").mock(return_value=httpx.Response(200, json={"results": []}))
    with pytest.raises(OsvError):
        HttpOsvClient(sleep=lambda _: None).query_batch([("a", "1")])
