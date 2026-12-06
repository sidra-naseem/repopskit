# RepOpsKit: onboarding handoff, Phases 1 to 7

Written at the end of Phase 7 (2026-12-04) so a new person or a new Claude session can pick the project up cold. It explains what exists, why it was built that way, what went wrong along the way, and what is still open. For the decision log in its original form read `docs/decisions.md`; this file is the story around it.

## 1. What the project is

RepOpsKit automates GitHub repository operations: release preparation, dependency updates, CVE remediation, CI and DORA metrics, flaky-test and CI-anomaly detection, log triage, and (Phase 8) friction and duplicate-PR detection. It is a Python 3.11+ package (`src/repopskit`, Typer CLI, httpx, pydantic v2, SQLAlchemy 2 + SQLite, scikit-learn, anthropic SDK, Streamlit as an optional extra).

It needs something to find problems in, so the repo also contains **OrderTrack** (`examples/ordertrack`): a small FastAPI orders app. A clean copy is committed. `scripts/plant_problems.py` plants known problems (P1 to P5) into it, and `scripts/gen_history.py` generates a synthetic Git/CI history (P6 to P10). The ground truth for every planted problem lives in `examples/ordertrack/planted_problems.json` and, for the generated history, in the generator's `fixtures/ground_truth.json`. Each RepOpsKit module is evaluated by whether it finds its planted problem.

## 2. Working rules (read these first)

All in `CLAUDE.md` and `.claude/rules/*.md`. The ones that shaped most decisions:

- One phase per session, tests first for parsing, scoring and state logic, then the narrowest tests, then the full suite once.
- No network in tests. Fixtures plus `FakeLLM`. Real network or LLM only behind explicit `--live` flags, and only after asking.
- Never invent API fields, versions or CVE IDs. Facts come from `docs/external-apis.md` or from a recorded real response in `tests/fixtures/`; otherwise mark `TODO(verify)`.
- Dry-run is the default for anything that would write to GitHub. Every automated action writes an audit record (JSONL).
- Deterministic logic first; the LLM only summarises or classifies leftovers, behind a cache, a budget and JSON validation.
- Conventional Commits, one coherent slice per commit, work on a `phase-N-name` branch, never commit on `main`, **never `git push`** (the owner pushes), no AI attribution anywhere in commits, PRs or code comments.
- Reviewer agent runs once at the end of a phase; fix its defects before the final commit.
- Update `docs/progress.md` and add ADRs at the end of every session.

Gate before every commit: `ruff check . && ruff format --check . && mypy src && pytest -q`.

## 3. Repository map

```
src/repopskit/
  config.py clock.py audit.py models.py errors.py cli.py     Phase 1 core
  github/      GitHubClient Protocol, FixtureClient, LiveClient   Phase 3A
  store/       SQLAlchemy tables + idempotent ingest              Phase 3B, 7
  metrics/     dora, pr_metrics, ci_metrics, report                Phase 3B
  release/     commit parser, bump, notes, risk flags, flow         Phase 4
  deps/        requirements parser, PyPI client, risk score, flow   Phase 5
  cve/         OSV client, range match, AST reachability, plan      Phase 6
  llm/         client Protocols, FakeLLM, AuditedLLM, Anthropic    Phase 4, 7
  ml/          features, flaky, anomaly, triage, evaluate, report   Phase 7
examples/ordertrack/   sample app + planted_problems.json
scripts/               plant_problems.py gen_history.py history_extra.py record_*.py planted_truth.py
data/                  vuln_symbols.yml framework_implied.yml
tests/                 mirrors src/, fixtures in tests/fixtures/{github,osv,pypi,ml}
docs/                  requirements architecture database-design external-apis testing-strategy
                       development-plan decisions progress (and this file)
.claude/               rules, skills (phase-kickoff, phase-done, plant-problem, add-module), agents (reviewer, test-writer, fixture-builder)
```

Local-only files (gitignored): `handoff_*.md`, `summary.md`, `gitcommands.md`, `out/`, `*.db`.

## 4. Phase by phase

### Phase 1 Foundation
Config (strict pydantic `Settings`, unknown keys are errors), `Clock` (`SystemClock`, `FixedClock`; the only place wall time is read), JSONL `AuditLog`, models skeleton, CLI `version` and `config validate`.
- Reviewer found six minor issues, all fixed: `Action` moved to `models.py`, `mode` typed as a Literal, `audit_id` now includes `inputs_hash`, a single `Severity`, extra tests.
- ADR-008: `audit_id` is the first 12 hex of a sha256 so PR/issue footers can reference it and identical inputs give identical records.
- Problem: both Phase 1 commits carry a `Co-Authored-By` trailer the owner did not want (it came from an environment instruction). It is already on GitHub; removing it needs a history rewrite and force push, which was never done. New commits carry no attribution, and the rule was written into `CLAUDE.md` (commit `506c037`).
- Problem: my first merge-and-push was denied by the permission system; the owner pushed. That is why "never push" is now a project rule.

### Phase 2 OrderTrack
Clean FastAPI app (52 tests), clean pins, CI workflow, then the planting tools.
- `plant_problems.py` holds the clean and planted text of every file it touches, applies or reverts, is idempotent, and refuses (exit 2) to overwrite content that is neither (ADR-011). A test plants then reverts and compares sha256 hashes.
- Planted: P1 outdated pins (requests 2.33.1, pydantic 2.13.5, chosen because OSV has no advisory for them), P2 python-multipart 0.0.30 with a reachable advisory (GHSA-v9pg-7xvm-68hf), P3 Jinja2 3.1.5 with an unreachable one (GHSA-cpwx-vrp4-4pq7), P4 four flaky tests (time, ordering, shared state, seeded random) in `tests/test_regressions.py`, P5 slow CI (no pip cache, serial jobs, `time.sleep` in a fixture).
- `gen_history.py` (ADR-012, ADR-002): GitHub cannot backdate, so P6 to P9 are a separate local git repo with 35 backdated Conventional Commits plus API-shaped JSON fixtures, driven by `--seed` (default 42) and `--end-date`, never touching this repo. P6 mixed commits incl. breaking, P7 PR open and unreviewed 5+ days, P8 `test` job retried about 30 percent, P9 duplicate bot PRs.
- ADR-009 clock injection (`create_app(database_url, clock)`, no module-level app), ADR-010 pin sources.
- Problems and fixes: `pip` and `python -m pip` pointed at different environments (use `python -m pip`); a Windows heredoc wrote `progress.md` as cp1252 (rewritten UTF-8); the planted `test_forms.py` needed string header keys; ruff E501 on embedded strings (file-level noqa); the first Part B pass missed the committed `planted_problems.json`, the hash-based test and the per-call network approval, fixed in a follow-up commit; requests 2.32.5 was rejected as a P1 pin because OSV lists advisories for it.

### Phase 3 Metrics
Part A: `github/` with a Protocol, `FixtureClient`, `LiveClient` (Link-header pagination, rate-limit wait/raise, bounded GET retry, writes blocked in dry-run), plus **real GitHub recordings** in `tests/fixtures/github/` (secret scan clean). That resolved the `TODO(verify)` field names in `external-apis.md` and in the generator. Part B: SQLAlchemy store with idempotent upserts, pure metric functions (DORA, PR, CI) tested against hand-computed numbers, CLI `metrics ingest|report`.
- ADR-013 `head_branch` on `workflow_runs` (time to restore needs the default-branch run). ADR-014 metrics config keys. Releases come only from a JSON file because no releases endpoint was recorded.
- Problem: three `plant` tests failed on Windows because of CRLF; fixed with `.gitattributes` (`* text=auto eol=lf`).
- Deferred: the Streamlit metrics page (Phase 9). Reviewer notes: no 10k-run ingest timing, per-run calls could be costly in live mode.

### Phase 4 Release
Conventional-commit parser, bump (including pre-1.0 rule), deterministic notes with an optional LLM summary, risk flags, dry-run release-PR flow, local git reader, reusable `release.yml` (`workflow_call`, plan only), CLI `release plan|prepare`.
- ADR-015 inputs (`--commits FILE` or `--repo-path DIR`, no GitHub call). ADR-016: the LLM wrapper was deliberately deferred, only the Protocol and `FakeLLM` existed, so no CLI path could call a model. (Built in Phase 7.)
- Reviewer defects fixed: prompt-tag escaping, typed errors, audited refusals, workflow env injection.

### Phase 5 Dependency
Parser (exact `==` pins only; everything else is reported, never an error), PyPI client Protocol with fixture and httpx versions, target choice, 0 to 100 risk score where every row is tested, auto-merge decision, grouping, dry-run flow, CLI `deps scan|plan`, reusable `deps.yml`.
- ADR-017 scope and inputs, ADR-018 added `dependencies.auto_merge.exclude` because architecture.md required it but Phase 1 config lacked it.
- Limit: only requests and pydantic have full PyPI fixtures; others report "no PyPI data". Apply mode (create PR) is not built.

### Phase 6 CVE
OSV client, version-range matching with boundary and withdrawn handling, severity taken only from advisory data (never converted from a CVSS vector), AST reachability with file:line evidence, dry-run fix plan, MTTR and SLA report, CLI `cve scan|plan|report`.
- ADR-019 symbol data in `data/vuln_symbols.yml` (stated vs inferred entries, source URL enforced by a test), ADR-020 severity/SLA, ADR-021 framework-implied reachability (`data/framework_implied.yml`) added after review: a FastAPI app parses forms through python-multipart without importing it, so the plain AST scan wrongly said "unreachable".
- A follow-up fix corrected the P3 symbol (the `|attr` filter, `jinja2.filters.do_attr`).
- Default `min_severity: medium` skips P2 (reachable but low severity); lower it to include it.

### Phase 7 ML
Split into two parts by the owner's request.

**Data check (the decision that shaped the phase).** The classifier needs per-test outcomes across runs and commits, and the generator had none (all jobs `success`). I stopped and proposed an extension; the owner approved with conditions:
1. Flaky probabilities fixed up front (time 0.15, ordering 0.20, shared state 0.10, random 0.25), recorded as synthetic assumptions, never tuned after seeing results.
2. Additive only: no existing generator output may change. A regression test pins sha256 hashes of runs, jobs, PRs, reviews, P6 to P9 and the commit SHAs (captured before the change).
3. A new synthetic `build` workflow (40 runs, 3x `test`-job slowdown over 8 runs, plus-minus 10 percent noise, one transient spike as a hard negative) added as P10; the `ci` workflow is untouched.
4. Real OrderTrack test node ids, labels only in `ground_truth.json`; hard negatives (two always-failing tests, one test failing in all attempts on a single commit); test_results table with `run_attempt`, idempotent ingest.
Result: `scripts/history_extra.py` (own seeded RNG so the main stream is unchanged), ADR-022. Side effect worth knowing: adding P10 to `planted_problems.json` (copied into the generated repo) changes commit SHAs when generating from the real source; the regression test pins a one-file source so it is unaffected.

**Part A, LLM wrapper.** `AuditedLLM`: cache keyed by sha256 of JSON `[model, system, user]`, monthly budget (sum of `llm_calls.cost_usd` this UTC month, checked before the call), every call audited in `llm_calls` including cache hits and refusals, JSON validated with pydantic, retry once then an `unknown` fallback. Prices come from config only (`input_usd_per_mtok`, `output_usd_per_mtok`) and have **no default**; unset prices refuse a real call. They are still `TODO(verify)` in `repopskit.yml`. The Anthropic adapter exists and is tested only with an injected stub.

**Part A, flaky and anomaly.** Rule label = a commit where the test both passed and failed. A seeded `LogisticRegression` is trained on rule labels from the first 60 percent of commits, scored with the rule on the later 40 percent, ranked by wasted CI minutes (reruns times an assumed 2.0 minutes per attempt). Anomaly = rolling median plus MAD robust z-score per (workflow, job), threshold 3.5, plus a "sustained" rule (3 consecutive flags) to tell a slowdown from a spike. ADR-023.
- **Reviewer found a real leak:** `commits_with_failure_frac` minus `all_attempts_failed_frac` equals the rule label exactly, so the first eval (classifier 1.0/1.0) was an artefact. The feature was removed and the numbers re-measured; ADR-023 and progress say so. Other review fixes: the retry path falls back instead of raising, a non-LLM client exception is audited and wrapped, UTC conversion, an overwrite path for unvalidated cached text, an assertion on the run-id scheme, `ml flaky` documented as writing to `metrics.db_path`.

**Part B, triage and eval.** Ordered regex rules; they decide only when exactly one category matches, otherwise the log goes to the LLM (closed category list, 60 max tokens, last 3000 characters, token-shaped strings redacted, `<` `>` replaced, wrapped in `<log>` with a system prompt that says it is data). `ml triage` is rules-only unless `--live`. `ml eval` writes `out/eval.md` and refuses paths outside `--repo-root`. 18 hand-written synthetic logs in `tests/fixtures/ml/triage`. ADR-024.

Measured numbers (all synthetic, seed 42, reproduce with the commands in section 7):
- Flaky, held-out 14 of 35 commits: rule precision/recall/F1 1.000/1.000/1.000; classifier 1.000/0.750/0.857 (3 of 4 found, no false positives). The classifier learns the rule's labels, so it is not independent evidence.
- Anomaly: planted slowdown flagged 8 of 8 (sustained 8 of 8); the spike is flagged but not sustained; 4 other single flags (1 in `build/test`, 3 in `build/package` where whole-second rounding makes MAD zero), 0 sustained false positives. The data is easy to separate by construction, so do not quote this as detector accuracy.
- Triage rules: coverage 16/18, accuracy on covered 16/16; abstained on `conflict_dep_and_test.log` and `opaque_exit1.log`. The LLM stage is not measured. The fixtures were written next to the rules, so this is a regression floor, not an accuracy claim.

## 5. Cross-cutting decisions and the reasoning

- **CLI plus reusable workflows, no GitHub App** (ADR-001): most value is logic, and App auth costs time. Token auth only.
- **Dry-run default and audit trail** (ADR-003): every write is planned first and logged; apply needs an explicit config change. Write methods are blocked at the client layer and checked again in flows.
- **Fixture-driven history** (ADR-002): GitHub cannot backdate, so historical metrics use a seeded generator. Anything derived from it must say it is synthetic.
- **Deterministic first, LLM second** (ADR-005): bump, risk score, reachability and triage rules are deterministic and explainable; tests need no model.
- **Conservative reachability** (ADR-006): unknown counts as reachable; output never says "safe", only "unreachable (inferred)".
- **SQLite and scikit-learn** (ADR-004): local demo friendly; not multi-tenant.
- **Honest numbers:** evals print measured values only, mark synthetic data, and state when a model learns its own labels.

## 6. Lessons that cost time (so you do not repeat them)

- Use `python -m pip` and the conda env the project was installed into; bare `pip` hit a different interpreter.
- On Windows, set LF endings (`.gitattributes`), write files as UTF-8, and beware heredocs that embed backslashes or newlines inside Python strings (a `\n` inside a quoted heredoc replacement produced a broken string literal twice).
- Do not name a function or class `test_*` / `Test*` in library code that tests import; pytest collects it. This is why the feature code uses `compute_features` and `ResultRecord`.
- Anything copied into the generated repo (for example `planted_problems.json`) feeds the commit SHAs; changing it changes SHAs.
- A feature derived from the same data as the label can leak it (see Phase 7). Check algebraically, not just by score.
- A classifier trained on rule labels is not evidence the rule is right.
- The permission system denied some compound commands (push, `rm -rf`); run steps separately and never delete without asking.
- `handoff_*.md`, `summary.md` and `gitcommands.md` are gitignored on purpose. This file is named `handoff-phases-1-7.md` (hyphens) so it is tracked.

## 7. How to run everything

```
pip install -e ".[dev]"
ruff check . && ruff format --check . && mypy src && pytest -q          # full gate (a couple of minutes)
repopskit --help
cd examples/ordertrack && pytest -q                                      # clean app

python scripts/gen_history.py --out out/ordertrack-history --seed 42     # --out must not exist
repopskit ml flaky   --fixtures out/ordertrack-history/fixtures --truth examples/ordertrack/planted_problems.json
repopskit ml anomaly --fixtures out/ordertrack-history/fixtures --eval
repopskit ml eval    --fixtures out/ordertrack-history/fixtures --truth examples/ordertrack/planted_problems.json --logs tests/fixtures/ml/triage --out out/eval.md
repopskit ml triage tests/fixtures/ml/triage/*.log                       # rules only; --live calls the LLM
```
`ml flaky` and `ml eval` ingest into `metrics.db_path` (default `out/repopskit.db`); point a scratch config at another path to keep runs separate.

## 8. Open items and risks

- **LLM prices unset** (`TODO(verify)`); real calls are refused until set. No real model call has ever been made by this project.
- `flaky.attempt_minutes: 2.0` is an assumption. The generator's flaky probabilities differ from the older `rate` values in P4 of `planted_problems.json` (ADR-022 explains why P4 was left alone).
- Release flow still uses the plain `LLMClient`, not `AuditedLLM`; apply modes (create release PR, dependency PR, fix PR) are not built; live PyPI/OSV paths and `deps.yml` have not been exercised; OSV querybatch pagination is unverified.
- Phase 6 leftovers: legacy `multipart` import name not in `vuln_symbols`; two advisories on one package give two PRs; doc pages backing `framework_implied.yml` are not recorded.
- Phase 2 leftovers: planted pins requests 2.33.1 and pydantic 2.13.5 were never test-installed against fastapi 0.165.0; `fastapi.testclient` warns httpx is deprecated; SQLAlchemy 2.0.50 and pytest 8.4.2 pins not re-verified on PyPI; ADR-009 holds a note that belongs under ADR-007.
- Phase 3: no timing measured for a 10k-run ingest; PR changed-file paths need an unrecorded endpoint.
- ML: `ml flaky` ranking is in-sample (stated in its header); `ml flaky` reads every row in `test_results`, not only the ingested file; the anomaly noise model is too clean to measure false positives meaningfully (a heavier-tailed noise or a 1.3x slowdown would be a better test); `commits_with_failure_frac` is computed but intentionally unused as a model input.
- The two Phase 1 commits still carry the unwanted attribution trailer on GitHub.
- The GitHub Actions CI has never been confirmed green on GitHub; only local gates were run.

## 9. Next: Phase 8 and 9

Phase 8 (Friction Miner and Traffic Controller): read `docs/architecture.md` and `docs/development-plan.md` section 8. The synthetic history already carries P7 (stale PR), P8 (retried job) and P9 (duplicate bot PRs) as ground truth. Friction config keys exist (`stale_pr_hours`, `retry_rate_threshold`, `max_issues_per_run`). Phase 9 is polish: Streamlit metrics page, README, demo repo publication (ADR-007), optional webhook.

Start a session with: read `CLAUDE.md` and `docs/progress.md`, run the phase-kickoff skill, create `phase-8-friction`, tests first.
