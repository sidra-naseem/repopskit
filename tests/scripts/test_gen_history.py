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
    assert [p["id"] for p in truth["problems"]] == [f"P{i}" for i in range(1, 11)]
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


# ---- additive extension: per-test results, `build` workflow, P10 (ADR-022) ----

import hashlib  # noqa: E402

import history_extra as he  # noqa: E402

# sha256 of the pre-extension outputs (generator at f4077f5), seed 42, one-file source written as
# LF bytes so the pins are identical on Windows and Linux.
PRE_CHANGE_HASHES = {
    "runs.json": "af783fb74a39b375442af8c07d803bce73cbc19f96d165a4fe3ceba29dc07807",
    "jobs.json": "d9a1db7246bd8bdf296dfda6f6c83189411b25cf59b479c824f82668274ec198",
    "pulls.json": "a8b9d7df3743763fa74aad6f3f2388875c17320e6ef8fe46391cd88482aca052",
    "reviews.json": "778edb88eea32972336f8055b2b2ee8cb3398a56b0578d203974133e1df7b241",
}
PRE_CHANGE_P6_P9 = "e86ea890f75858167bd33cbbe6f6559faeb9a3aaf063c39825524b1e8e93cd2e"
PRE_CHANGE_SHAS = "3eee4614afc1888b8edcf2c2dac07a4d4c2995cda80d1ade2525b8ca3b253fa5"


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


@pytest.fixture(scope="module")
def seed42(tmp_path_factory: pytest.TempPathFactory) -> Path:
    root = tmp_path_factory.mktemp("seed42")
    src = root / "src"
    (src / "app").mkdir(parents=True)
    (src / "app" / "main.py").write_bytes(b"x = 1" + bytes([10]))  # LF on every platform
    gh.generate(root / "out", 42, gh.DEFAULT_END, src)
    return root / "out"


def test_existing_outputs_are_byte_identical_to_pre_change(seed42: Path) -> None:
    for name, expected in PRE_CHANGE_HASHES.items():
        assert sha((seed42 / "fixtures" / name).read_bytes()) == expected, name


def test_existing_ground_truth_p6_to_p9_unchanged(seed42: Path) -> None:
    problems = json.loads((seed42 / "fixtures" / "ground_truth.json").read_text())["problems"]
    old = [p for p in problems if p["id"] in ("P6", "P7", "P8", "P9")]
    assert sha(json.dumps(old, sort_keys=True).encode()) == PRE_CHANGE_P6_P9


def test_commit_shas_unchanged(seed42: Path) -> None:
    out = subprocess.run(
        ["git", "log", "--format=%H"], cwd=seed42 / "repo", capture_output=True, text=True
    ).stdout
    assert sha(out.encode()) == PRE_CHANGE_SHAS


def load_results(out: Path) -> list[dict[str, object]]:
    data = json.loads((out / "fixtures" / "test_results.json").read_text())
    rows: list[dict[str, object]] = data["test_results"]
    return rows


def failures(rows: list[dict[str, object]], test_id: str) -> list[dict[str, object]]:
    return [r for r in rows if r["test_id"] == test_id and r["outcome"] == "failed"]


def test_test_results_use_real_ordertrack_node_ids(seed42: Path) -> None:
    ids = {r["test_id"] for r in load_results(seed42)}
    assert set(he.FLAKY) <= ids
    assert "tests/test_regressions.py::test_upstream_latency_within_budget" in ids
    assert all(r["run_attempt"] in (1, 2, 3) for r in load_results(seed42))


def test_flaky_tests_pass_and_fail_on_the_same_commit(seed42: Path) -> None:
    rows = load_results(seed42)
    for test_id in he.FLAKY:
        by_run: dict[object, set[object]] = {}
        for r in rows:
            if r["test_id"] == test_id:
                by_run.setdefault(r["run_id"], set()).add(r["outcome"])
        assert any(o == {"passed", "failed"} for o in by_run.values()), test_id


def test_stable_failing_tests_fail_in_every_attempt(seed42: Path) -> None:
    rows = load_results(seed42)
    for test_id in he.STABLE_FAILING:
        mine = [r for r in rows if r["test_id"] == test_id]
        assert mine and all(r["outcome"] == "failed" for r in mine)


def test_single_commit_failure_fails_all_attempts_then_is_fixed(seed42: Path) -> None:
    rows = [r for r in load_results(seed42) if r["test_id"] == he.SINGLE_COMMIT_FAILING]
    bad = {r["run_id"] for r in failures(rows, he.SINGLE_COMMIT_FAILING)}
    assert bad == {1000 + he.SINGLE_COMMIT_INDEX + 1}
    in_bad = [r for r in rows if r["run_id"] in bad]
    assert len(in_bad) == he.MAX_ATTEMPTS and all(r["outcome"] == "failed" for r in in_bad)
    later = [r for r in rows if r["run_id"] > max(bad)]
    assert later and all(r["outcome"] == "passed" for r in later)


def test_test_history_labels_live_in_ground_truth_only(seed42: Path) -> None:
    truth = json.loads((seed42 / "fixtures" / "ground_truth.json").read_text())["test_history"]
    assert truth["synthetic"] is True
    probs = {f["test_id"]: f["fail_probability"] for f in truth["flaky"]}
    assert sorted(probs.values()) == [0.10, 0.15, 0.20, 0.25]
    assert "flaky" not in (seed42 / "fixtures" / "test_results.json").read_text()


def test_build_workflow_has_planted_slowdown_and_spike(seed42: Path) -> None:
    jobs = json.loads((seed42 / "fixtures" / "build_jobs.json").read_text())
    truth = next(
        p
        for p in json.loads((seed42 / "fixtures" / "ground_truth.json").read_text())["problems"]
        if p["id"] == "P10"
    )["details"]

    def test_seconds(run_id: int) -> float:
        job = next(j for j in jobs[str(run_id)]["jobs"] if j["name"] == "test")
        return (parse(job["completed_at"]) - parse(job["started_at"])).total_seconds()

    assert len(jobs) == he.BUILD_RUNS
    slow = [test_seconds(r) for r in truth["slow_run_ids"]]
    normal_ids = [
        he.BUILD_RUN_ID_BASE + k
        for k in range(he.BUILD_RUNS)
        if he.BUILD_RUN_ID_BASE + k not in truth["slow_run_ids"] + [truth["spike_run_id"]]
    ]
    normal = [test_seconds(r) for r in normal_ids]
    assert len(slow) == 8 and min(slow) > 2.4 * max(normal)
    assert max(normal) <= 50 * 1.1 + 1 and min(normal) >= 50 * 0.9 - 1
    assert test_seconds(truth["spike_run_id"]) > 2.4 * max(normal)


def test_extension_is_deterministic_per_seed() -> None:
    a = gh.build_plan(5, END)
    assert a.test_results == gh.build_plan(5, END).test_results
    assert a.test_results != gh.build_plan(6, END).test_results
