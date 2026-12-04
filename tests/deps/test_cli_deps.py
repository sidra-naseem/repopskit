import json
from pathlib import Path

from typer.testing import CliRunner

from repopskit.cli import app

runner = CliRunner()
FIX = Path(__file__).resolve().parents[1] / "fixtures" / "pypi"


def setup(tmp_path: Path) -> tuple[Path, Path]:
    cfg = tmp_path / "c.yml"
    cfg.write_text(f"repo: o/r\naudit:\n  path: {(tmp_path / 'a.jsonl').as_posix()}\n", "utf-8")
    req = tmp_path / "requirements.txt"
    req.write_text("requests==2.33.1\npydantic==2.13.5\nfoo>=1\n", "utf-8")
    return cfg, req


def test_scan(tmp_path: Path) -> None:
    cfg, req = setup(tmp_path)
    r = runner.invoke(
        app,
        ["deps", "scan", "--config", str(cfg), "--requirements", str(req), "--fixtures", str(FIX)],
    )
    assert r.exit_code == 0, r.output
    assert "requests 2.33.1 -> 2.34.2 (minor)" in r.output
    assert "unsupported" in r.output and "line 3" in r.output


def test_plan_with_signals(tmp_path: Path) -> None:
    cfg, req = setup(tmp_path)
    sig = tmp_path / "s.json"
    sig.write_text(json.dumps({"requests": {"ci": "green", "changelog": "breaking"}}), "utf-8")
    r = runner.invoke(
        app,
        ["deps", "plan", "--config", str(cfg), "--requirements", str(req),
         "--fixtures", str(FIX), "--signals", str(sig)],
    )  # fmt: skip
    assert r.exit_code == 0, r.output
    assert "pypi/minor" in r.output and "risk 35" in r.output and "dry-run" in r.output
    assert (tmp_path / "a.jsonl").exists()


def test_needs_a_source_and_never_both(tmp_path: Path) -> None:
    cfg, req = setup(tmp_path)
    base = ["deps", "scan", "--config", str(cfg), "--requirements", str(req)]
    assert runner.invoke(app, base).exit_code == 2
    assert runner.invoke(app, [*base, "--fixtures", str(FIX), "--live"]).exit_code == 2


def test_missing_requirements_file(tmp_path: Path) -> None:
    cfg, _ = setup(tmp_path)
    r = runner.invoke(
        app,
        [
            "deps",
            "scan",
            "--config",
            str(cfg),
            "--requirements",
            "nope.txt",
            "--fixtures",
            str(FIX),
        ],
    )
    assert r.exit_code == 2


def test_bad_signals_file(tmp_path: Path) -> None:
    cfg, req = setup(tmp_path)
    sig = tmp_path / "s.json"
    sig.write_text("[1]", "utf-8")
    r = runner.invoke(
        app,
        ["deps", "plan", "--config", str(cfg), "--requirements", str(req),
         "--fixtures", str(FIX), "--signals", str(sig)],
    )  # fmt: skip
    assert r.exit_code == 2
