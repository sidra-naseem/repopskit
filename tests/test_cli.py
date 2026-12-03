"""CLI tests: exit codes and output."""

from pathlib import Path

from typer.testing import CliRunner

from repopskit import __version__
from repopskit.cli import app

runner = CliRunner()
REPO_ROOT = Path(__file__).resolve().parents[1]


def test_version_prints_package_version() -> None:
    r = runner.invoke(app, ["version"])
    assert r.exit_code == 0
    assert __version__ in r.output


def test_config_validate_ok_for_shipped_file() -> None:
    r = runner.invoke(app, ["config", "validate", str(REPO_ROOT / "repopskit.yml")])
    assert r.exit_code == 0
    assert "OK" in r.output


def test_config_validate_fails_with_exit_1_on_bad_file(tmp_path: Path) -> None:
    p = tmp_path / "bad.yml"
    p.write_text("version: 1\nrepo: o/r\nmode: yolo\n", encoding="utf-8")
    r = runner.invoke(app, ["config", "validate", str(p)])
    assert r.exit_code == 1


def test_config_validate_fails_with_exit_1_on_missing_file(tmp_path: Path) -> None:
    r = runner.invoke(app, ["config", "validate", str(tmp_path / "nope.yml")])
    assert r.exit_code == 1
