import json
from pathlib import Path

from typer.testing import CliRunner

from repopskit.cli import app

FIX = Path(__file__).resolve().parent / "fixtures" / "github"


def test_ingest_then_report(tmp_path: Path) -> None:
    cfg = tmp_path / "repopskit.yml"
    db = (tmp_path / "x.db").as_posix()
    cfg.write_text(f"version: 1\nrepo: o/r\nmetrics:\n  db_path: {db}\n  window_days: 3650\n")
    r = CliRunner()
    res = r.invoke(app, ["metrics", "ingest", "--config", str(cfg), "--fixtures", str(FIX)])
    assert res.exit_code == 0 and json.loads(res.output)["runs"] == 5
    res = r.invoke(app, ["metrics", "report", "--config", str(cfg)])
    assert res.exit_code == 0 and json.loads(res.output)["ci"]["runs"] == 5
    assert r.invoke(app, ["metrics", "ingest", "--config", str(cfg)]).exit_code == 2
