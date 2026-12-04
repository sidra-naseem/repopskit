# Architecture Decision Records

Format: `ADR-NNN Title — Status — Context — Decision — Consequences`. Add new ADRs at the bottom. Never delete; supersede.

## ADR-001 CLI + reusable workflows first; GitHub App is a stretch — Accepted
Context: Time and usage limits; most value is in the logic. Decision: Ship a Typer CLI and `workflow_call` workflows. Webhook/GitHub App only after Phase 9. Consequence: No app-installation auth code early; token auth only.

## ADR-002 Fixture-driven history because GitHub cannot backdate — Accepted
Context: PR, review and run timestamps are set by GitHub. Decision: Generate API-shaped fixtures with a seed for historical metrics; use real GitHub only for live smoke tests. Consequence: README must state which numbers come from synthetic history.

## ADR-003 Dry-run default and audit trail — Accepted
Decision: `mode: dry-run` default; all actions logged to JSONL and `actions` table. Consequence: Apply mode requires explicit config change.

## ADR-004 Python, SQLite, scikit-learn — Accepted
Decision: Python 3.11+, SQLite (no server), scikit-learn for small interpretable models. Consequence: Easy local demo; not for multi-tenant scale.

## ADR-005 Deterministic logic first, LLM second — Accepted
Decision: Bump, risk score, reachability, triage rules are deterministic. LLM only summarises or classifies leftovers, with JSON validation, caching and a budget cap. Consequence: Tests need no model; behaviour is explainable.

## ADR-006 Reachability is static and conservative — Accepted
Decision: AST import/call scan; result is reachable/unreachable/unknown; unknown is treated as reachable. Consequence: Documented false-positive risk; no false "safe" claims.

## ADR-007 Sample app lives in `examples/ordertrack` — Accepted
Decision: Develop inside the monorepo; publish it to a separate `ordertrack-demo` GitHub repo for live demos. Consequence: `scripts/` can copy it out.

## ADR-008 Audit record carries a deterministic `audit_id` — Accepted
Decision: Besides the 8 fields in architecture.md §Audit, each record has `audit_id` = first 12 hex of sha256(ts, module, action, target, inputs_hash), needed by the PR/issue footer. `inputs_hash` is sha256 of canonical (sorted-key) JSON. Consequence: Same inputs + FixedClock give identical records; only fully identical actions at the same instant share an id. `Action` lives in `models.py` as architecture.md states.

## ADR-009 OrderTrack clock injection and DB-per-app — Accepted
Decision: `create_app(database_url, clock)` keeps engine, sessionmaker and clock on `app.state`; routes get them via dependencies (`app/deps.py`). No module-level `app`, so importing never creates a DB file (run with `uvicorn app.main:create_app --factory`). Tests use in-memory SQLite and a `FixedClock`. Consequence: the clean suite is deterministic; planted flaky tests (P4) must be added deliberately by the plant script.

Addendum: `examples/ordertrack/planted_problems.json` (ground truth for P1-P9) is committed in the monorepo but excluded when publishing the `ordertrack-demo` repo (ADR-007), so detectors there never see the answers. Plant and revert both rewrite it identically and never delete it.

## ADR-010 OrderTrack clean pins and CI location — Accepted
Decision: Runtime pins are the PyPI latest as captured 2026-12-03 (`tests/fixtures/pypi/ordertrack_clean_pins.json`), except SQLAlchemy 2.0.50 (docs target 2.0; latest is 2.1.9) and pytest 8.4.2 (locally installed; latest 9.2.0), neither re-verified beyond the local install. `requests` is left out of the clean file; the plant script adds it for P1. The clean CI lives at `examples/ordertrack/.github/workflows/ci.yml`; GitHub runs it only once the directory is its own repo (ADR-007). Raw PyPI responses (9 MB) were reduced to two fields per package and not committed. htmx 2.0.11 vendored from unpkg.

## ADR-011 Planting is text replacement from embedded clean/planted copies — Accepted
Decision: `scripts/plant_problems.py` holds the clean and planted text of every file it touches, writes either one, and refuses (exit 2) to overwrite content that is neither. A test asserts the embedded clean text equals the committed app. `planted_problems.json` is written on apply and removed on revert (clean app has none). P2 = python-multipart 0.0.30 (GHSA-v9pg-7xvm-68hf, `parse_form` called in planted `app/forms.py`); P3 = jinja2 3.1.5 (GHSA-cpwx-vrp4-4pq7, sandbox never imported), which doubles as a P1 outdated pin because every older jinja2 has an advisory. pytest-randomly 5.1.0 is added to the planted `requirements-dev.txt` so the shared-state test (P4) can fail. Consequence: no backup files that a detector could read; the planted test file has no hints in its source.

## ADR-012 History generator builds a separate repo, never touches this one — Accepted
Decision: `scripts/gen_history.py` writes a new git repo (copy of the app, 35 backdated Conventional Commits, one squash-merged PR each) plus synthetic fixtures under `--out` (default `out/`, gitignored). Time comes from `--end-date`, randomness from `--seed`; same arguments give the same SHAs. PR/review payload fields are synthetic and marked TODO(verify) because `docs/external-apis.md` does not list them. Consequence: P6-P9 ground truth lives in `<out>/fixtures/ground_truth.json`, not in `examples/ordertrack`.

## ADR-013 head_branch added to workflow_runs — Accepted
Decision: `workflow_runs` gets a `head_branch` column (GitHub run field `head_branch`, already in recorded fixtures). Why: time to restore needs the first successful run on the default branch after a failed one; without the branch, PR-branch runs would be mixed in. Consequence: `docs/database-design.md` updated; existing DBs must be re-created (no migrations yet, DB is derived data from ingest).

## ADR-014 Metrics config keys — Accepted
Decision: `metrics:` gains `db_path` (default `out/repopskit.db`), `default_branch` (`main`), `failure_release_pattern` (`hotfix|revert`, regex on release name/tag) and `failure_window_days` (7). Why: the DB location, which branch counts for deploys/restore, and what counts as a failed change are policy, not code; defaults keep the demo working with no config. Consequence: documented in `repopskit.yml` and `docs/architecture.md`; unknown keys remain errors. Failure detection by release name is a heuristic (change failure rate is only as good as release naming).

## ADR-015 Release Agent inputs and scope — Accepted
Decision: `release plan|prepare` take commits from exactly one source: `--commits FILE` (JSON list of `{sha, message, files}`, needs `--current-version`) or `--repo-path DIR` (local `git log` since the latest tag, version from that tag, `0.0.0` if none). No GitHub call is needed, so no network. Merge commits are skipped silently; non-conventional commits are reported (shas) and counted in notes, never an error. `prepare` supports only dry-run: the create-PR endpoint is not in `docs/external-apis.md` (TODO(verify)), so apply mode is refused and the refusal is audited. Pre-release tags such as `v1.2.0-rc1` are rejected with `VersionError` (exit 2). Why: deterministic, offline, safe by default.

## ADR-016 LLM wrapper deferred; only Protocol and FakeLLM exist — Accepted
Decision: `repopskit.llm` has `LLMClient` (Protocol), `FakeLLM` and one prompt file. The cache, monthly budget and `llm_calls` recording required by `.claude/rules/llm-usage.md` are not built yet, and the CLI never passes an LLM, so the release summary is reachable only from tests. Consequence: build the wrapper before any CLI path enables a real model (open question in progress.md).

## ADR-017 Dependency Agent scope and inputs — Accepted
Decision: `deps scan|plan` read one `requirements.txt` and take PyPI data from exactly one of `--fixtures DIR` (full `GET /pypi/<pkg>/json` saved as `<name>.json`) or `--live` (read-only GETs, bounded retry). Only exact `==` pins are handled; every other line (ranges, URLs, `-r`, options, invalid versions) is reported, never an error. A version counts as yanked only if all its files are; the stale-package signal uses the newest non-yanked upload. Changelog text, CI state and "fixes advisory" come only from an optional `--signals FILE` (`{pkg: {changelog, ci, fixes_advisory}}`); PyPI has no changelog and none is invented. Unknown CI is not penalised but blocks auto-merge when `require_green_ci` is on. "Pre-1.0 +10" applies to a minor bump of a 0.x package. `plan` supports only dry-run (apply refused and audited, create-PR API unverified). Packages with no full fixture are listed as "no PyPI data" (the trimmed `ordertrack_*` fixtures lack release lists). Consequence: Phase 6 supplies `fixes_advisory`.

## ADR-018 `exclude` added to auto-merge policy — Accepted
Decision: `dependencies.auto_merge.exclude: list[str]` (default empty). Why: architecture.md requires "not in an exclude list" but the Phase 1 config had no such key. No new dependency (`packaging` was already listed).

## ADR-019 CVE reachability and symbol data — Accepted
Decision: `data/vuln_symbols.yml` maps advisory id to `{package, symbols, source, confidence, note}` (richer than the `advisory_id: [module.symbol]` in architecture.md, so inferred entries are labelled). `source` must be a reference URL of the recorded advisory; a test enforces it. P2 is `stated` (advisory details name `parse_form()`; the module path `python_multipart` is the package import name). P3 is `inferred`: the advisory never names a symbol, so `jinja2.sandbox` (module) plus `SandboxedEnvironment` and `ImmutableSandboxedEnvironment` are listed and any import or use of the sandbox module counts as reachable (ADR-006, conservative). Output for an inferred entry reads "unreachable (symbol inferred from advisory text; dynamic imports and transitive use are not detected)", never "safe". OSV `ecosystem_specific` symbols are not read: no recorded advisory has them, so the shape is unverified. Open: verify the P3 symbol against the fix commit. The scanner is name-based (imports, aliases, attribute and call uses); unparsable files make an otherwise-unreachable result `unknown`.

## ADR-020 CVE severity, SLA and report inputs — Accepted
Decision: severity band comes only from the advisory's `database_specific.severity` (LOW/MODERATE/HIGH/CRITICAL, present in both recorded GHSA advisories); the CVSS vector is shown but never converted to a band. Otherwise `unknown`. `unknown` is never filtered by `min_severity` and uses the `high` SLA in the report. `cve plan` is dry-run only (apply refused and audited) and edits are described by file, line and old/new pin; one draft PR per advisory (two advisories for one package are not merged yet). The MTTR report reads a JSON records file (`id, package, severity, detected_at, fixed_at`), as releases do in Phase 3; durations are days and breach means strictly over SLA. Consequence: P2 (severity low) is reachable but skipped by the default `min_severity: medium` plan; lower the setting to include it.

## ADR-021 Framework-implied reachability — Accepted
Decision: `data/framework_implied.yml` maps a package to framework use that implies it is exercised without being imported (one entry: `python-multipart`, triggered by `fastapi`/`starlette` imported in the same file plus use of `Form`, `UploadFile`, `File` or `request.form()`). A trigger makes the result `reachable (via framework, indirect; inferred, not proven)` with the trigger file:line as evidence. Direct evidence stays first and keeps the plain label. Why: a FastAPI app parses forms through python-multipart without importing it, so the AST scan alone said "unreachable". Rule applies only to listed packages (P3/jinja2 is unaffected); no trigger leaves the result unchanged. Matching is by name in one file (no type resolution; `request` is matched by variable name), so it can over-report, which is the safe side. The doc basis for the mapping is not yet recorded (TODO(verify) in the YAML).

## ADR-022 Synthetic per-test history and `build` workflow (P10) — Accepted
Decision: `scripts/history_extra.py` adds, without changing any existing output, `fixtures/test_results.json` (run_id, run_attempt, test_id, outcome, duration_s), a separate synthetic `build` workflow (`build_runs.json`, `build_jobs.json`, 40 runs) and P10 (3x `test`-job slowdown over 8 consecutive runs, +/-10% noise elsewhere, one transient single-run spike as a hard negative). It uses its own seeded RNG (`random.Random(f"test_results:{seed}")`), so runs, jobs, PRs, reviews, P6-P9 and commit SHAs stay byte-identical; a regression test hashes them against pre-change values.
**Synthetic assumptions, fixed before looking at results and never tuned:** per-attempt failure probability time-boundary 0.15, ordering 0.20, shared-state 0.10, seeded-random 0.25 (the P4 `rate` values in planted_problems.json are older and differ; P4 is unchanged and the eval uses these). Test ids are the real OrderTrack planted ids. Every run is re-run (max 3 attempts) while any test fails. Hard negatives: two stable-failing tests (fail in every attempt of every run) and one test failing in all attempts on a single commit and passing afterwards.
Consequences: attempt-level failures exist only in `test_results`. The old ci `jobs.json` conclusions are all `success` and `runs.json` `run_attempt` do not reflect them, so the ML layer reads `test_results` only. Flaky labels live in `ground_truth.json` (`test_history`) only. Adding P10 to `planted_problems.json` (copied into the generated repo) changes commit SHAs when the generator runs on the real OrderTrack source; the regression test pins a one-file source so it is independent of that.
