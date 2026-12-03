"""Config tests: repopskit.yml validation (FR-CFG-1)."""

from pathlib import Path

import pytest

from repopskit.config import Settings, load_settings
from repopskit.errors import ConfigError

REPO_ROOT = Path(__file__).resolve().parents[1]


def _write(tmp_path: Path, text: str) -> Path:
    p = tmp_path / "repopskit.yml"
    p.write_text(text, encoding="utf-8")
    return p


def test_shipped_repopskit_yml_loads() -> None:
    s = load_settings(REPO_ROOT / "repopskit.yml")
    assert isinstance(s, Settings)
    assert s.mode == "dry-run"
    assert s.cve.sla_days["critical"] == 2


def test_minimal_config_gets_safe_defaults(tmp_path: Path) -> None:
    s = load_settings(_write(tmp_path, "version: 1\nrepo: o/r\n"))
    assert s.mode == "dry-run"
    assert s.dependencies.auto_merge.enabled is False


def test_unknown_top_level_key_is_rejected(tmp_path: Path) -> None:
    with pytest.raises(ConfigError, match="bogus"):
        load_settings(_write(tmp_path, "version: 1\nrepo: o/r\nbogus: 1\n"))


def test_unknown_nested_key_is_rejected(tmp_path: Path) -> None:
    with pytest.raises(ConfigError, match="nope"):
        load_settings(_write(tmp_path, "version: 1\nrepo: o/r\nrelease:\n  nope: 1\n"))


@pytest.mark.parametrize(
    "body",
    [
        "mode: yolo",
        "cve:\n  min_severity: urgent",
        "metrics:\n  anomaly:\n    method: magic",
        "dependencies:\n  auto_merge:\n    allowed_bumps: [huge]",
    ],
)
def test_bad_enum_value_is_rejected(tmp_path: Path, body: str) -> None:
    with pytest.raises(ConfigError):
        load_settings(_write(tmp_path, f"version: 1\nrepo: o/r\n{body}\n"))


def test_bad_type_is_rejected(tmp_path: Path) -> None:
    with pytest.raises(ConfigError):
        load_settings(_write(tmp_path, "version: 1\nrepo: o/r\nflaky:\n  min_runs: many\n"))


def test_missing_file_raises_config_error(tmp_path: Path) -> None:
    with pytest.raises(ConfigError, match="not found"):
        load_settings(tmp_path / "nope.yml")


def test_non_mapping_yaml_raises_config_error(tmp_path: Path) -> None:
    with pytest.raises(ConfigError):
        load_settings(_write(tmp_path, "- a\n- b\n"))
