import json
from pathlib import Path

import httpx
import pytest
import respx

from repopskit.deps.pypi import FixturePyPIClient, HttpPyPIClient
from repopskit.errors import PyPIError

FIX = Path(__file__).resolve().parents[1] / "fixtures" / "pypi"
MINI = {
    "info": {"version": "1.1.0"},
    "releases": {
        "1.0.0": [{"upload_time_iso_8601": "2025-01-01T00:00:00.5Z", "yanked": False}],
        "1.1.0": [{"upload_time_iso_8601": "2025-02-01T00:00:00Z", "yanked": True},
                  {"upload_time_iso_8601": "2025-02-02T00:00:00Z", "yanked": True}],
        "0.0.1": [],
    },
}  # fmt: skip


def test_fixture_client_reads_recorded_requests() -> None:
    p = FixturePyPIClient(FIX).get_package("Requests")
    assert p is not None and p.latest == "2.34.2"
    r = {x.version: x for x in p.releases}
    assert r["2.32.0"].yanked and not r["2.33.1"].yanked
    assert r["2.33.1"].uploaded is not None and r["2.33.1"].uploaded.year == 2026
    assert "0.0.1" not in r  # releases without files are skipped


def test_fixture_client_missing_returns_none() -> None:
    assert FixturePyPIClient(FIX).get_package("nope") is None


@respx.mock
def test_http_client_parses_and_yanked_needs_all_files() -> None:
    respx.get("https://pypi.org/pypi/foo/json").mock(return_value=httpx.Response(200, json=MINI))
    p = HttpPyPIClient(sleep=lambda _: None).get_package("foo")
    assert p is not None
    r = {x.version: x for x in p.releases}
    assert r["1.1.0"].yanked and not r["1.0.0"].yanked
    assert r["1.1.0"].uploaded is not None and r["1.1.0"].uploaded.day == 1  # earliest file


@respx.mock
def test_http_client_404_is_none() -> None:
    respx.get("https://pypi.org/pypi/foo/json").mock(return_value=httpx.Response(404))
    assert HttpPyPIClient(sleep=lambda _: None).get_package("foo") is None


@respx.mock
def test_http_client_retries_5xx_then_succeeds() -> None:
    route = respx.get("https://pypi.org/pypi/foo/json").mock(
        side_effect=[httpx.Response(503), httpx.Response(200, json=MINI)]
    )
    assert HttpPyPIClient(sleep=lambda _: None).get_package("foo") is not None
    assert route.call_count == 2


@respx.mock
def test_http_client_gives_up_after_bounded_retries() -> None:
    route = respx.get("https://pypi.org/pypi/foo/json").mock(return_value=httpx.Response(500))
    with pytest.raises(PyPIError):
        HttpPyPIClient(max_retries=2, sleep=lambda _: None).get_package("foo")
    assert route.call_count == 3


@respx.mock
def test_http_client_bad_json_is_pypi_error() -> None:
    respx.get("https://pypi.org/pypi/foo/json").mock(
        return_value=httpx.Response(200, text="<html>")
    )
    with pytest.raises(PyPIError):
        HttpPyPIClient(sleep=lambda _: None).get_package("foo")


def test_fixture_files_not_modified_by_this_test_module() -> None:
    assert json.loads((FIX / "requests.json").read_text("utf-8"))["info"]["version"] == "2.34.2"
