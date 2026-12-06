"""Shared helpers for ML CLI tests."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RULES = (ROOT / "data" / "triage_rules.yml").as_posix()


def config(tmp_path: Path) -> Path:
    cfg = tmp_path / "repopskit.yml"
    db = (tmp_path / "x.db").as_posix()
    cfg.write_text(
        f"version: 1\nrepo: o/r\nmetrics:\n  db_path: {db}\nflaky:\n  min_runs: 5\n"
        f"triage:\n  rules_path: {RULES}\n"
    )
    return cfg
