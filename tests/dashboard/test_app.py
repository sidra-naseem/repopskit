import pytest

pytest.importorskip("streamlit")
from streamlit.testing.v1 import AppTest  # noqa: E402

from tests.ml.helpers import ROOT  # noqa: E402

APP = str(ROOT / "src" / "repopskit" / "dashboard" / "app.py")


def _cfg(tmp_path, monkeypatch):  # type: ignore[no-untyped-def]
    cfg = tmp_path / "repopskit.yml"
    cfg.write_text(
        f"version: 1\nrepo: o/r\nmetrics:\n  db_path: {(tmp_path / 'd.db').as_posix()}\n"
    )
    monkeypatch.setenv("REPOPSKIT_CONFIG", str(cfg))


@pytest.mark.parametrize("page", ["Metrics", "Flaky tests", "Friction"])
def test_each_page_renders_on_an_empty_database_without_exceptions(
    tmp_path, monkeypatch, page
) -> None:  # type: ignore[no-untyped-def]
    _cfg(tmp_path, monkeypatch)
    at = AppTest.from_file(APP, default_timeout=30).run()
    at.sidebar.radio[0].set_value(page).run()
    assert not at.exception and not at.error


def test_bad_config_shows_an_error_not_a_traceback(tmp_path, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    monkeypatch.setenv("REPOPSKIT_CONFIG", str(tmp_path / "missing.yml"))
    at = AppTest.from_file(APP, default_timeout=30).run()
    assert not at.exception and len(at.error) == 1


def test_corrupt_database_shows_an_error_not_a_traceback(tmp_path, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    db = tmp_path / "bad.db"
    db.write_bytes(b"this is not a sqlite database" * 20)
    cfg = tmp_path / "repopskit.yml"
    cfg.write_text(f"version: 1\nrepo: o/r\nmetrics:\n  db_path: {db.as_posix()}\n")
    monkeypatch.setenv("REPOPSKIT_CONFIG", str(cfg))
    at = AppTest.from_file(APP, default_timeout=30).run()
    assert not at.exception and len(at.error) == 1
