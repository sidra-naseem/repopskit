from pathlib import Path

import pytest
from typer.testing import CliRunner

from repopskit.cli import app
from tests.ml.helpers import ROOT, config

LOGS = ROOT / "tests" / "fixtures" / "logs" / "labelled.json"


def test_ml_eval_writes_a_markdown_report_with_measured_numbers(
    history: Path,
    tmp_path: Path,
) -> None:
    out = tmp_path / "eval.md"
    res = CliRunner().invoke(
        app,
        [
            "ml", "eval", "--fixtures", str(history), "--config", str(config(tmp_path)),
            "--truth", str(ROOT / "examples" / "ordertrack" / "planted_problems.json"),
            "--logs", str(LOGS), "--out", str(out), "--repo-root", str(tmp_path),
        ],
    )  # fmt: skip
    assert res.exit_code == 0, res.output
    text = out.read_text(encoding="utf-8")
    for needle in ("SYNTHETIC", "## Flaky", "## Anomaly", "## Log triage", "precision", "coverage"):
        assert needle in text


def test_ml_eval_refuses_to_write_outside_the_repo(history: Path, tmp_path: Path) -> None:
    res = CliRunner().invoke(
        app,
        ["ml", "eval", "--fixtures", str(history), "--config", str(config(tmp_path)),
         "--truth", str(ROOT / "examples" / "ordertrack" / "planted_problems.json"),
         "--logs", str(LOGS), "--out", str(tmp_path / "eval.md"), "--repo-root", str(ROOT)],
    )  # fmt: skip
    assert res.exit_code == 2 and "not a file inside" in res.output


def run_eval(history: Path, tmp_path: Path, out: str, root: Path) -> tuple[int, str]:
    res = CliRunner().invoke(
        app,
        ["ml", "eval", "--fixtures", str(history), "--config", str(config(tmp_path)),
         "--truth", str(ROOT / "examples" / "ordertrack" / "planted_problems.json"),
         "--logs", str(LOGS), "--out", out, "--repo-root", str(root)],
    )  # fmt: skip
    return res.exit_code, res.output


def test_eval_guard_rejects_dotdot_escape(history: Path, tmp_path: Path) -> None:
    root = tmp_path / "repo"
    root.mkdir()
    code, output = run_eval(history, tmp_path, "../escape.md", root)
    assert code == 2 and "not a file inside" in output
    assert not (tmp_path / "escape.md").exists()


def test_eval_guard_rejects_the_root_itself(history: Path, tmp_path: Path) -> None:
    code, output = run_eval(history, tmp_path, ".", tmp_path)
    assert code == 2 and "not a file inside" in output


def test_eval_relative_out_resolves_against_repo_root(history: Path, tmp_path: Path) -> None:
    code, _ = run_eval(history, tmp_path, "out/eval.md", tmp_path)
    assert code == 0 and (tmp_path / "out" / "eval.md").exists()


def test_eval_guard_rejects_a_symlink_escape(history: Path, tmp_path: Path) -> None:
    root, outside = tmp_path / "repo", tmp_path / "outside"
    root.mkdir()
    outside.mkdir()
    try:
        (root / "link").symlink_to(outside, target_is_directory=True)
    except OSError:
        pytest.skip("symlinks not permitted on this system")
    code, _ = run_eval(history, tmp_path, "link/eval.md", root)
    assert code == 2 and not (outside / "eval.md").exists()
