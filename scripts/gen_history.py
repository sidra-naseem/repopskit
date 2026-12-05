# ruff: noqa: E501
"""Generate OrderTrack's synthetic history: backdated commits plus fixture JSON.

    python scripts/gen_history.py --out out/ordertrack-history --seed 42

Creates, under --out (must not exist or be empty):
  repo/       a new local git repo: a copy of the app plus 35 backdated
              Conventional Commits (one squash-merged PR each; P6)
  fixtures/   pulls.json, reviews.json, runs.json, jobs.json, ground_truth.json,
              test_results.json, build_runs.json, build_jobs.json

Problems encoded (see examples/ordertrack planted_problems.json for P1-P5):
  P6 mixed feat/fix/chore/`!` commits across 30+ PRs
  P7 one PR open and unreviewed for 5+ days
  P8 the `test` CI job is retried in ~30% of runs
  P9 duplicate bot PRs (same title, same files)
  P10 a 3x slowdown of the `test` job in a synthetic `build` workflow (additive)

Everything is derived from --seed and --end-date (no wall clock), so the same
arguments give the same commit SHAs and fixtures. The fixtures are synthetic,
not GitHub captures; see fixtures/README.md. Nothing is pushed or sent anywhere.
"""

from __future__ import annotations

import argparse
import json
import os
import random
import shutil
import subprocess
import sys
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import history_extra  # noqa: E402
import planted_truth  # noqa: E402

DEFAULT_SOURCE = Path(__file__).resolve().parent.parent / "examples" / "ordertrack"
DEFAULT_END = "2026-12-01T12:00:00+00:00"
DEFAULT_SEED = 42
AUTHORS = ["ana", "ben", "chi", "dev"]
REVIEWERS = ["ana", "ben", "chi", "dev", "eli"]
BOT = "dep-bump-bot[bot]"
RETRY_FRACTION = 0.3
SLUG_MAX = 40

# (type, scope, subject, breaking, footer)
SPECS: list[tuple[str, str | None, str, bool, str | None]] = [
    ("feat", "orders", "add order creation endpoint", False, None),
    ("feat", "orders", "add order lookup by id", False, None),
    ("feat", "orders", "add status transition endpoint", False, None),
    ("feat", "orders", "list orders with pagination", False, None),
    ("feat", "ui", "add orders table page", False, None),
    ("feat", "ui", "add status dropdown", False, None),
    ("feat", "orders", "filter orders by status", False, None),
    ("feat", "api", "return total_cents on every order", False, None),
    ("feat", "orders", "record status history", False, None),
    (
        "feat",
        "api",
        "version the order payload",
        True,
        "BREAKING CHANGE: order payload fields renamed",
    ),
    ("feat", "ui", "show inline transition errors", False, None),
    ("fix", "orders", "reject zero quantity", False, None),
    ("fix", "orders", "return 404 for unknown order", False, None),
    ("fix", "api", "validate email format", False, None),
    ("fix", "ui", "escape customer email in table", False, None),
    ("fix", "orders", "keep updated_at in sync with status", False, None),
    ("fix", "db", "enforce foreign key on history", False, None),
    ("fix", "orders", "cap quantity at 1000", False, None),
    ("fix", "api", "return 409 for terminal orders", False, None),
    ("fix", "ui", "preserve selected status after swap", False, None),
    ("fix", "orders", "order list ascending by id", False, None),
    ("chore", None, "bump pytest", False, None),
    ("chore", None, "tidy gitignore", False, None),
    ("chore", "deps", "pin runtime dependencies", False, None),
    ("chore", None, "add editorconfig", False, None),
    ("chore", "ci", "add workflow", False, None),
    ("chore", None, "remove unused imports", False, None),
    ("docs", None, "document the state machine", False, None),
    ("docs", "api", "add endpoint examples", False, None),
    ("refactor", "orders", "extract service layer", False, None),
    ("refactor", "db", "rename status column constraint", True, None),
    ("perf", "orders", "index orders by status", False, None),
    ("ci", None, "run tests on pull requests", False, None),
    ("test", "orders", "cover every invalid transition", False, None),
    ("test", "ui", "cover htmx partials", False, None),
]
assert len(SPECS) >= 30


@dataclass
class Plan:
    commits: list[dict[str, Any]] = field(default_factory=list)
    pulls: list[dict[str, Any]] = field(default_factory=list)
    reviews: dict[str, list[dict[str, Any]]] = field(default_factory=dict)
    runs: list[dict[str, Any]] = field(default_factory=list)
    jobs: dict[str, list[dict[str, Any]]] = field(default_factory=dict)
    ground_truth: list[dict[str, Any]] = field(default_factory=list)
    # additive synthetic data (history_extra.py); never read by the original outputs
    test_results: list[dict[str, Any]] = field(default_factory=list)
    build_runs: list[dict[str, Any]] = field(default_factory=list)
    build_jobs: dict[str, list[dict[str, Any]]] = field(default_factory=dict)
    test_history_truth: dict[str, Any] = field(default_factory=dict)


def iso(dt: datetime) -> str:
    return dt.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def cc_subject(spec: tuple[str, str | None, str, bool, str | None]) -> str:
    typ, scope, subject, breaking, _ = spec
    return f"{typ}{f'({scope})' if scope else ''}{'!' if breaking else ''}: {subject}"


def slugify(text: str) -> str:
    out = "".join(c if c.isalnum() else "-" for c in text.lower())
    return "-".join(p for p in out.split("-") if p)[:SLUG_MAX]


def build_plan(seed: int, end: datetime, source: Path | None = None) -> Plan:
    rng = random.Random(seed)
    plan = Plan()
    n = len(SPECS)
    start = end - timedelta(days=60)
    last_commit = end - timedelta(days=8)
    step = (last_commit - start) / n
    prev_created = start - timedelta(days=1)
    retry_runs = set(rng.sample(range(n), round(RETRY_FRACTION * n)))

    for i, spec in enumerate(SPECS):
        number = i + 1
        committed = start + step * i + timedelta(minutes=rng.randint(0, 600))
        created = max(
            prev_created + timedelta(minutes=1), committed - timedelta(hours=rng.randint(2, 30))
        )
        prev_created = created
        author = rng.choice(AUTHORS)
        subject = cc_subject(spec)
        title = f"{subject} (#{number})"
        body = spec[4]
        plan.commits.append(
            {
                "number": number,
                "subject": title,
                "body": body,
                "author": author,
                "date": iso(committed),
                "slug": slugify(spec[2]),
                "index": i,
            }
        )
        plan.pulls.append(
            {
                "number": number,
                "title": title,
                "state": "closed",
                "created_at": iso(created),
                "closed_at": iso(committed),
                "merged_at": iso(committed),
                "user": {"login": author, "type": "User"},
                "head": {"ref": f"{spec[0]}/{slugify(spec[2])}"},
                "files": [f"docs/notes/{number:02d}-{slugify(spec[2])}.md"],
                "requested_reviewers": [],
            }
        )
        revs = []
        for r_i, reviewer in enumerate(
            rng.sample([r for r in REVIEWERS if r != author], rng.randint(1, 2))
        ):
            revs.append(
                {
                    "id": number * 10 + r_i,
                    "user": {"login": reviewer, "type": "User"},
                    "state": "APPROVED",
                    "submitted_at": iso(committed - timedelta(minutes=rng.randint(10, 600))),
                }
            )
        plan.reviews[str(number)] = revs

    # runs and jobs: one CI run per merge commit
    for c in plan.commits:
        i = c["index"]
        committed = datetime.fromisoformat(c["date"].replace("Z", "+00:00"))
        run_id = 1000 + c["number"]
        retried = i in retry_runs
        started = committed + timedelta(minutes=1)
        durations = {
            "install": rng.randint(55, 80),
            "test": rng.randint(40, 60),
            "package": rng.randint(8, 15),
        }
        cursor = started
        jobs = []
        for name, secs in durations.items():
            job_start = cursor
            if name == "test" and retried:
                secs *= 2  # first attempt failed, the retry ran the job again
            job_end = job_start + timedelta(seconds=secs)
            jobs.append(
                {
                    "id": run_id * 10 + len(jobs),
                    "name": name,
                    "status": "completed",
                    "conclusion": "success",
                    "started_at": iso(job_start),
                    "completed_at": iso(job_end),
                }
            )
            cursor = job_end
        plan.jobs[str(run_id)] = jobs
        plan.runs.append(
            {
                "id": run_id,
                "name": "ci",
                "head_sha": f"@commit:{c['number']}",  # real SHA filled in later
                "run_attempt": 2 if retried else 1,
                "event": "push",
                "status": "completed",
                "conclusion": "success",
                "created_at": iso(started),
                "run_started_at": iso(started),
                "updated_at": iso(cursor),
            }
        )

    # P7: open and unreviewed for 5+ days at `end`
    p7_number = n + 1
    p7_created = end - timedelta(days=6, hours=3)
    plan.pulls.append(
        {
            "number": p7_number,
            "title": "feat(orders): add bulk status update",
            "state": "open",
            "created_at": iso(p7_created),
            "closed_at": None,
            "merged_at": None,
            "user": {"login": "eli", "type": "User"},
            "head": {"ref": "feat/bulk-status-update"},
            "files": ["app/routes.py", "app/service.py"],
            "requested_reviewers": [{"login": "ana", "type": "User"}],
        }
    )
    plan.reviews[str(p7_number)] = []

    # P9: duplicate bot PRs
    bot_title = "chore(deps): bump jinja2 from 3.1.5 to 3.1.6"
    bot_numbers = []
    for k in range(4):
        num = p7_number + 1 + k
        bot_numbers.append(num)
        created = end - timedelta(days=3) + timedelta(minutes=17 * k)
        plan.pulls.append(
            {
                "number": num,
                "title": bot_title,
                "state": "open",
                "created_at": iso(created),
                "closed_at": None,
                "merged_at": None,
                "user": {"login": BOT, "type": "Bot"},
                "head": {"ref": f"deps/jinja2-3.1.6-{k}"},
                "files": ["requirements.txt"],
                "requested_reviewers": [],
            }
        )
        plan.reviews[str(num)] = []

    types: dict[str, int] = {}
    for spec in SPECS:
        types[spec[0]] = types.get(spec[0], 0) + 1
    common = {"seed": seed, "end_date": iso(end)}
    plan.ground_truth = [
        {
            "id": "P6",
            "kind": "commit_history",
            "location": ["fixtures/pulls.json", "repo (git log)"],
            "expected_module": "release",
            "expected_detection": "Next bump is major; changelog groups feat/fix/chore.",
            "how_to_verify": "Parse `git log` of repo/ and compare with details.",
            "details": {
                **common,
                "commit_count": n,
                "pr_count": n,
                "by_type": dict(sorted(types.items())),
                "breaking_subjects": [cc_subject(s) for s in SPECS if s[3]],
                "breaking_footer_subjects": [cc_subject(s) for s in SPECS if s[4]],
                "expected_bump": "major",
            },
        },
        {
            "id": "P7",
            "kind": "stale_pr",
            "location": ["fixtures/pulls.json", "fixtures/reviews.json"],
            "expected_module": "friction",
            "expected_detection": "PR open 5+ days with no reviews is flagged.",
            "how_to_verify": "pulls.json entry details.pr_number is open; reviews.json[number] is empty.",
            "details": {**common, "pr_number": p7_number, "min_open_days": 5, "reviews": 0},
        },
        {
            "id": "P8",
            "kind": "retried_job",
            "location": ["fixtures/runs.json", "fixtures/jobs.json"],
            "expected_module": "friction",
            "expected_detection": "Job `test` is flagged as retried in about 30% of runs.",
            "how_to_verify": "Fraction of runs with run_attempt > 1 in runs.json.",
            "details": {
                **common,
                "job": "test",
                "approx_retry_fraction": RETRY_FRACTION,
                "run_count": n,
            },
        },
        {
            "id": "P9",
            "kind": "duplicate_prs",
            "location": ["fixtures/pulls.json"],
            "expected_module": "traffic",
            "expected_detection": "Bot PRs with the same title and files are grouped as duplicates.",
            "how_to_verify": "Group pulls.json by (title, files); details.pr_numbers matches.",
            "details": {
                **common,
                "pr_numbers": bot_numbers,
                "title": bot_title,
                "files": ["requirements.txt"],
                "author": BOT,
            },
        },
    ]
    add_extra(plan, seed, end, start, last_commit, source)
    return plan


def add_extra(
    plan: Plan,
    seed: int,
    end: datetime,
    start: datetime,
    last_commit: datetime,
    source: Path | None,
) -> None:
    """Attach test results, the `build` workflow and P10 without touching existing data."""
    run_id_of = {c["number"]: 1000 + c["number"] for c in plan.commits}
    stable = history_extra.stable_test_ids(source) if source else []
    plan.test_results = history_extra.build_test_results(seed, plan.commits, run_id_of, stable)
    plan.build_runs, plan.build_jobs = history_extra.build_workflow(seed, start, last_commit, iso)
    plan.ground_truth.append(history_extra.p10_entry(seed, iso(end)))
    plan.test_history_truth = history_extra.test_history_truth(sorted(run_id_of.values()))


def git(repo: Path, args: list[str], env: dict[str, str] | None = None) -> str:
    cmd = ["git", "-c", "commit.gpgsign=false", "-c", "core.autocrlf=false", *args]
    res = subprocess.run(
        cmd, cwd=repo, env={**os.environ, **(env or {})}, capture_output=True, text=True, check=True
    )
    return res.stdout.strip()


def build_repo(plan: Plan, source: Path, repo: Path) -> dict[int, str]:
    """Create the git repo and return {pr_number: commit sha}."""
    repo.mkdir(parents=True)
    shutil.copytree(
        source,
        repo,
        dirs_exist_ok=True,
        ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache", "*.db", ".git"),
    )
    git(repo, ["init", "-q", "-b", "main"])
    first = datetime.fromisoformat(plan.commits[0]["date"].replace("Z", "+00:00")) - timedelta(
        days=1
    )
    commit(repo, "chore: initial import", None, "ana", iso(first))
    shas: dict[int, str] = {}
    for c in plan.commits:
        note = repo / "docs" / "notes" / f"{c['number']:02d}-{c['slug']}.md"
        note.parent.mkdir(parents=True, exist_ok=True)
        note.write_text(f"# {c['subject']}\n", encoding="utf-8", newline="\n")
        shas[c["number"]] = commit(repo, c["subject"], c["body"], c["author"], c["date"])
    return shas


def commit(repo: Path, subject: str, body: str | None, author: str, when: str) -> str:
    git(repo, ["add", "-A"])
    env = {
        "GIT_AUTHOR_NAME": author,
        "GIT_AUTHOR_EMAIL": f"{author}@example.com",
        "GIT_COMMITTER_NAME": author,
        "GIT_COMMITTER_EMAIL": f"{author}@example.com",
        "GIT_AUTHOR_DATE": when,
        "GIT_COMMITTER_DATE": when,
    }
    msg = [subject] + ([body] if body else [])
    args = ["commit", "-q", "--no-verify", "--allow-empty"]
    for part in msg:
        args += ["-m", part]
    git(repo, args, env)
    return git(repo, ["rev-parse", "HEAD"])


FIXTURES_README = """\
# Synthetic OrderTrack history

Generated by `scripts/gen_history.py` (seed {seed}, end date {end}). Not a GitHub capture.

- `runs.json`, `jobs.json`: shaped after the fields listed in `docs/external-apis.md`
  (runs: id, name, head_sha, run_attempt, event, status, conclusion, created_at,
  run_started_at, updated_at; jobs: id, name, status, conclusion, started_at, completed_at).
  `jobs.json` maps run id to the jobs of its latest attempt.
- `pulls.json`, `reviews.json`: field names verified against real recordings in
  `tests/fixtures/github/` (see `docs/external-apis.md`). Used here: number, title, state, created_at, closed_at, merged_at,
  user.login, user.type, head.ref, requested_reviewers; review id, user, state, submitted_at.
  `files` on a PR is a synthetic shortcut for the separate files endpoint.
- `test_results.json`: SYNTHETIC per-test outcomes per ci run and attempt (run_id, run_attempt, test_id, outcome, duration_s). Flaky probabilities are assumptions (ADR-022). The old ci jobs stay all-success and do not reflect these failures.
- `build_runs.json`, `build_jobs.json`: SYNTHETIC `build` workflow, 40 runs, with the P10 slowdown on its `test` job.
- `ground_truth.json`: P1-P10 plus `test_history` (flaky labels); P6-P9 come from the generator (with the seed), P1-P5 from the app's planted_problems.json.
"""


def write_fixtures(plan: Plan, shas: dict[int, str], fixtures: Path, seed: int, end: str) -> None:
    fixtures.mkdir(parents=True, exist_ok=True)
    for run in plan.runs:
        number = int(run["head_sha"].split(":")[1])
        run["head_sha"] = shas[number]
    for pr in plan.pulls:
        if pr["number"] in shas:
            pr["merge_commit_sha"] = shas[pr["number"]]

    def dump(name: str, data: Any) -> None:
        text = json.dumps(data, indent=2, sort_keys=True) + "\n"
        (fixtures / name).write_text(text, encoding="utf-8", newline="\n")

    dump("pulls.json", plan.pulls)
    dump("reviews.json", plan.reviews)
    dump("runs.json", {"total_count": len(plan.runs), "workflow_runs": plan.runs})
    dump("jobs.json", {k: {"total_count": len(v), "jobs": v} for k, v in plan.jobs.items()})
    shas_by_index = [shas[c["number"]] for c in plan.commits]
    build_runs = [
        {
            **r,
            "head_sha": shas_by_index[
                int(r["head_sha"].split(":")[1]) * len(shas_by_index) // len(plan.build_runs)
            ],
        }
        for r in plan.build_runs
    ]
    dump("build_runs.json", {"total_count": len(build_runs), "workflow_runs": build_runs})
    dump(
        "build_jobs.json",
        {k: {"total_count": len(v), "jobs": v} for k, v in plan.build_jobs.items()},
    )
    dump(
        "test_results.json",
        {"total_count": len(plan.test_results), "test_results": plan.test_results},
    )
    (fixtures / "README.md").write_text(
        FIXTURES_README.format(seed=seed, end=end), encoding="utf-8", newline="\n"
    )


def generate(out: Path, seed: int, end_iso: str, source: Path = DEFAULT_SOURCE) -> Plan:
    if out.exists() and any(out.iterdir()):
        raise FileExistsError(f"{out} is not empty")
    end = datetime.fromisoformat(end_iso)
    if end.tzinfo is None:
        raise ValueError("--end-date must include a timezone offset")
    plan = build_plan(seed, end, source)
    shas = build_repo(plan, source, out / "repo")
    write_fixtures(plan, shas, out / "fixtures", seed, end_iso)
    truth_dir = out / "fixtures"
    inherited = planted_truth.load(source)
    planted_truth.save(truth_dir, {**inherited, **{p["id"]: p for p in plan.ground_truth}})
    (truth_dir / "planted_problems.json").rename(truth_dir / "ground_truth.json")
    gt_path = truth_dir / "ground_truth.json"
    gt = json.loads(gt_path.read_text(encoding="utf-8"))
    gt["test_history"] = plan.test_history_truth
    gt_path.write_text(
        json.dumps(gt, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n"
    )
    return plan


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--out", type=Path, default=Path("out/ordertrack-history"))
    ap.add_argument("--seed", type=int, default=DEFAULT_SEED)
    ap.add_argument(
        "--end-date", default=DEFAULT_END, help="ISO time with offset (default %(default)s)"
    )
    ap.add_argument("--source", type=Path, default=DEFAULT_SOURCE)
    args = ap.parse_args(argv)
    try:
        plan = generate(args.out, args.seed, args.end_date, args.source)
    except (FileExistsError, ValueError, subprocess.CalledProcessError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    print(f"wrote {len(plan.commits)} commits, {len(plan.pulls)} PRs to {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
