import json
import re
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import gen_history as gh  # noqa: E402

END = datetime.fromisoformat(gh.DEFAULT_END)
CC = re.compile(
    r"^(feat|fix|perf|refactor|docs|test|build|ci|chore|revert)(\([a-z-]+\))?!?: .+ \(#\d+\)$"
)


def make_source(root: Path) -> Path:
    src = root / "src"
    (src / "app").mkdir(parents=True)
    (src / "app" / "main.py").write_text("x = 1\n")
    shutil.copy(ROOT / "examples" / "ordertrack" / "planted_problems.json", src)
    return src


@pytest.fixture
def source(tmp_path: Path) -> Path:
    return make_source(tmp_path)


@pytest.fixture(scope="module")
def generated(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, gh.Plan]:
    root = tmp_path_factory.mktemp("gen")
    out = root / "out"
    return out, gh.generate(out, 7, gh.DEFAULT_END, make_source(root))


def parse(ts: str) -> datetime:
    return datetime.fromisoformat(ts.replace("Z", "+00:00"))


def test_plan_is_deterministic_per_seed() -> None:
    a = gh.build_plan(1, END)
    assert a == gh.build_plan(1, END)
    assert a != gh.build_plan(2, END)


def test_p6_enough_mixed_conventional_commits() -> None:
    plan = gh.build_plan(1, END)
    assert len(plan.commits) >= 30
    merged = [p for p in plan.pulls if p["merged_at"]]
    assert len(merged) >= 30
    assert all(CC.match(c["subject"]) for c in plan.commits)
    types = {c["subject"].split(":")[0].split("(")[0].rstrip("!") for c in plan.commits}
    assert {"feat", "fix", "chore"} <= types
    assert sum("!:" in c["subject"] for c in plan.commits) >= 2
    assert any(c["body"] and c["body"].startswith("BREAKING CHANGE:") for c in plan.commits)
    dates = [parse(c["date"]) for c in plan.commits]
    assert dates == sorted(dates)
    for pr in merged:
        assert parse(pr["created_at"]) <= parse(pr["merged_at"])


def test_p7_open_unreviewed_five_plus_days() -> None:
    plan = gh.build_plan(1, END)
    truth = next(p for p in plan.ground_truth if p["id"] == "P7")["details"]
    pr = next(p for p in plan.pulls if p["number"] == truth["pr_number"])
    assert pr["state"] == "open" and pr["merged_at"] is None
    assert plan.reviews[str(pr["number"])] == []
    assert (END - parse(pr["created_at"])).days >= 5


def test_p8_test_job_retried_about_thirty_percent() -> None:
    plan = gh.build_plan(1, END)
    retried = [r for r in plan.runs if r["run_attempt"] > 1]
    assert 0.25 <= len(retried) / len(plan.runs) <= 0.35
    assert {j["name"] for jobs in plan.jobs.values() for j in jobs} == {
        "install",
        "test",
        "package",
    }
    for run in plan.runs:
        jobs = {j["name"]: j for j in plan.jobs[str(run["id"])]}
        assert parse(jobs["install"]["completed_at"]) <= parse(jobs["test"]["started_at"])
        assert all(j["conclusion"] == "success" for j in jobs.values())


def test_p9_duplicate_bot_prs() -> None:
    plan = gh.build_plan(1, END)
    nums = next(p for p in plan.ground_truth if p["id"] == "P9")["details"]["pr_numbers"]
    dupes = [p for p in plan.pulls if p["number"] in nums]
    assert len(dupes) >= 3
    assert len({p["title"] for p in dupes}) == 1
    assert len({tuple(p["files"]) for p in dupes}) == 1
    assert {p["user"]["type"] for p in dupes} == {"Bot"}


def test_pr_numbers_unique_and_reviews_cover_all() -> None:
    plan = gh.build_plan(3, END)
    numbers = [p["number"] for p in plan.pulls]
    assert len(numbers) == len(set(numbers))
    assert set(plan.reviews) == {str(n) for n in numbers}


def test_generate_builds_repo_with_backdated_commits(generated: tuple[Path, gh.Plan]) -> None:
    out, plan = generated
    repo = out / "repo"
    log = subprocess.run(
        ["git", "log", "--format=%H|%aI|%cI|%an|%s"],
        cwd=repo,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.splitlines()
    assert len(log) == len(plan.commits) + 1
    newest = log[0].split("|")
    assert newest[1] == newest[2]
    assert parse(newest[1].replace("+00:00", "Z")) < END
    assert (repo / "app" / "main.py").exists()


def test_generate_commit_text_has_no_attribution(generated: tuple[Path, gh.Plan]) -> None:
    out, _ = generated
    msgs = subprocess.run(
        ["git", "log", "--format=%B"], cwd=out / "repo", capture_output=True, text=True
    ).stdout.lower()
    for word in ("co-authored-by", "generated with", "claude", "anthropic"):
        assert word not in msgs


def test_generate_is_reproducible(tmp_path: Path, source: Path) -> None:
    def heads(name: str) -> tuple[str, str]:
        out = tmp_path / name
        gh.generate(out, 5, gh.DEFAULT_END, source)
        head = subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=out / "repo", capture_output=True, text=True
        ).stdout
        return head, (out / "fixtures" / "runs.json").read_text()

    assert heads("a") == heads("b")


def test_fixtures_link_runs_to_real_commits(generated: tuple[Path, gh.Plan]) -> None:
    out, _ = generated
    shas = set(
        subprocess.run(
            ["git", "rev-list", "--all"], cwd=out / "repo", capture_output=True, text=True
        ).stdout.split()
    )
    runs = json.loads((out / "fixtures" / "runs.json").read_text())["workflow_runs"]
    assert runs and all(r["head_sha"] in shas for r in runs)
    truth = json.loads((out / "fixtures" / "ground_truth.json").read_text())
    assert [p["id"] for p in truth["problems"]] == [f"P{i}" for i in range(1, 10)]
    assert all(p["details"]["seed"] == 7 for p in truth["problems"][5:])
    assert "verified against real recordings" in (out / "fixtures" / "README.md").read_text()


def test_generate_refuses_non_empty_out_and_naive_end(tmp_path: Path, source: Path) -> None:
    (tmp_path / "busy").mkdir()
    (tmp_path / "busy" / "f").write_text("x")
    with pytest.raises(FileExistsError):
        gh.generate(tmp_path / "busy", 1, gh.DEFAULT_END, source)
    with pytest.raises(ValueError):
        gh.generate(tmp_path / "new", 1, "2026-12-01T12:00:00", source)


def test_cli_returns_error_code(tmp_path: Path) -> None:
    (tmp_path / "busy").mkdir()
    (tmp_path / "busy" / "f").write_text("x")
    assert gh.main(["--out", str(tmp_path / "busy")]) == 2
