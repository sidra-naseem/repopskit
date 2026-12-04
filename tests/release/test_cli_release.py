import json
from pathlib import Path

from typer.testing import CliRunner

from repopskit.cli import app

runner = CliRunner()


def setup(tmp_path: Path) -> tuple[Path, Path]:
    cfg = tmp_path / "c.yml"
    cfg.write_text(f"repo: o/r\naudit:\n  path: {(tmp_path / 'a.jsonl').as_posix()}\n", "utf-8")
    cm = tmp_path / "commits.json"
    cm.write_text(
        json.dumps([{"sha": "abc1234", "message": "feat: add x", "files": ["app/a.py"]}]), "utf-8"
    )
    return cfg, cm


def test_plan_and_prepare(tmp_path: Path) -> None:
    cfg, cm = setup(tmp_path)
    args = ["--config", str(cfg), "--commits", str(cm), "--current-version", "1.0.0"]
    r = runner.invoke(app, ["release", "plan", *args])
    assert r.exit_code == 0, r.output
    assert "1.1.0" in r.output and "minor" in r.output
    r = runner.invoke(app, ["release", "prepare", *args])
    assert r.exit_code == 0, r.output
    assert "dry-run" in r.output and "chore(release): v1.1.0" in r.output
    actions = [json.loads(x)["action"] for x in (tmp_path / "a.jsonl").read_text().splitlines()]
    assert actions == ["plan_release", "plan_release", "create_release_pr"]


def test_needs_exactly_one_source(tmp_path: Path) -> None:
    cfg, _ = setup(tmp_path)
    r = runner.invoke(app, ["release", "plan", "--config", str(cfg)])
    assert r.exit_code == 2


def test_bad_version_and_bad_commits_file(tmp_path: Path) -> None:
    cfg, cm = setup(tmp_path)
    r = runner.invoke(
        app, ["release", "plan", "--config", str(cfg), "--commits", str(cm),
              "--current-version", "1.2.0-rc1"],
    )  # fmt: skip
    assert r.exit_code == 2
    cm.write_text("{not json", "utf-8")
    r = runner.invoke(
        app, ["release", "plan", "--config", str(cfg), "--commits", str(cm),
              "--current-version", "1.0.0"],
    )  # fmt: skip
    assert r.exit_code == 2


def test_repo_path_source(tmp_path: Path) -> None:
    import subprocess

    cfg, _ = setup(tmp_path)
    repo = tmp_path / "r"
    repo.mkdir()
    for a in (["init", "-q"], ["add", "."], ["commit", "-q", "--allow-empty", "-m", "fix: z"]):
        subprocess.run(
            ["git", "-c", "user.name=t", "-c", "user.email=t@e.x", *a],
            cwd=repo, check=True, capture_output=True,
        )  # fmt: skip
    r = runner.invoke(app, ["release", "plan", "--config", str(cfg), "--repo-path", str(repo)])
    assert r.exit_code == 0 and "0.0.1" in r.output
