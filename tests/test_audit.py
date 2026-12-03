"""Audit tests: one JSON line per action (architecture.md §Audit)."""

import json
from datetime import UTC, datetime
from pathlib import Path

from repopskit.audit import AuditLog
from repopskit.clock import FixedClock

T = datetime(2026, 1, 2, 3, 4, 5, tzinfo=UTC)
KEYS = {"ts", "module", "action", "target", "mode", "inputs_hash", "outcome", "reason", "audit_id"}


def _log(tmp_path: Path) -> tuple[AuditLog, Path]:
    path = tmp_path / "out" / "audit.jsonl"
    return AuditLog(path, FixedClock(T)), path


def test_record_writes_exactly_one_json_line_with_required_keys(tmp_path: Path) -> None:
    log, path = _log(tmp_path)
    log.record("release", "open_pr", "o/r#1", "dry-run", {"a": 1}, "planned", "test")
    lines = path.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 1
    assert set(json.loads(lines[0])) == KEYS


def test_record_uses_injected_clock(tmp_path: Path) -> None:
    log, path = _log(tmp_path)
    log.record("m", "a", "t", "dry-run", {}, "planned", "r")
    assert json.loads(path.read_text(encoding="utf-8"))["ts"] == T.isoformat()


def test_appends_one_line_per_call(tmp_path: Path) -> None:
    log, path = _log(tmp_path)
    log.record("m", "a", "t1", "dry-run", {}, "planned", "r")
    log.record("m", "a", "t2", "dry-run", {}, "planned", "r")
    assert len(path.read_text(encoding="utf-8").splitlines()) == 2


def test_inputs_hash_is_stable_regardless_of_key_order(tmp_path: Path) -> None:
    log, _ = _log(tmp_path)
    a = log.record("m", "a", "t", "dry-run", {"x": 1, "y": 2}, "planned", "r")
    b = log.record("m", "a", "t", "dry-run", {"y": 2, "x": 1}, "planned", "r")
    assert a.inputs_hash == b.inputs_hash


def test_audit_id_is_deterministic(tmp_path: Path) -> None:
    log, _ = _log(tmp_path)
    a = log.record("m", "a", "t", "dry-run", {}, "planned", "r")
    b = log.record("m", "a", "t", "dry-run", {}, "planned", "r")
    assert a.audit_id == b.audit_id


def test_audit_id_differs_when_inputs_differ_at_same_instant(tmp_path: Path) -> None:
    log, _ = _log(tmp_path)
    a = log.record("m", "a", "t", "dry-run", {"x": 1}, "planned", "r")
    b = log.record("m", "a", "t", "dry-run", {"x": 2}, "planned", "r")
    assert a.audit_id != b.audit_id


def test_record_creates_missing_nested_parent_directories(tmp_path: Path) -> None:
    path = tmp_path / "sub" / "dir" / "audit.jsonl"
    AuditLog(path, FixedClock(T)).record("m", "a", "t", "apply", {}, "done", "r")
    assert path.exists()
