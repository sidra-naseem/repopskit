# Development plan

One phase per Claude Code session. Start each session with `/clear`, then paste that phase's prompt. Each phase ends with: tests green, ruff/mypy clean, `docs/progress.md` updated, one or more Conventional Commits.

Definition of done (all phases): acceptance criteria met · tests added and passing · `ruff check`, `ruff format --check`, `mypy src` clean · no network in tests · dry-run default respected · docs updated.

---
## §1 Foundation
Deliver: `config.py` (Settings + `load_settings`, validates `repopskit.yml`), `clock.py`, `audit.py`, `models.py` (skeleton), `cli.py` with `repopskit version` and `repopskit config validate`, `.vscode/extensions.json` (empty recommendations ok), tests, CI passing locally.
Tests: valid config loads; unknown key rejected; bad enum rejected; audit writes one JSON line; FixedClock.
Prompt: "Read CLAUDE.md and docs/progress.md. Implement development-plan §1 only. Tests first. Do not touch other modules."

## §2 OrderTrack
Deliver in `examples/ordertrack/`: `app/` (main, models, schemas, state_machine, db, routes, templates, static/htmx vendored), `tests/` (50 ± 10), `requirements.txt` (clean first), `.github/workflows/ci.yml` (clean first, then planted variant), `planted_problems.json` schema. Then `scripts/plant_problems.py` (applies P1–P5 idempotently; `--revert` restores clean) and `scripts/gen_history.py` (P6–P9: backdated local git commits via `GIT_AUTHOR_DATE`/`GIT_COMMITTER_DATE`; fixture JSON for runs, jobs, PRs, reviews with `--seed`).
Rules: follow requirements §5 exactly. Verify the vulnerable/outdated versions against live OSV/PyPI (record to `tests/fixtures/`), then pin. Healthy test suite must pass when planted flaky tests are excluded.
Prompt: "Implement §2 in two steps: first the clean app with tests green; then plant script and history generator. Verify each pinned version via OSV/PyPI before writing it; record responses as fixtures. Ask me before any network call."

## §3 Metrics Engine
First step: record real GitHub PR, review and run responses into `tests/fixtures/github/` with a `--record` helper (human-supplied token), then resolve every `TODO(verify)` (PR/review payload fields, e.g. in `docs/external-apis.md` and the synthetic fixtures from `scripts/gen_history.py`).
Deliver: `github/` (Protocol, FixtureClient, LiveClient with pagination/rate-limit handling), `store/` (tables, ingest), `metrics/` (DORA, PR, CI), `repopskit metrics ingest|report`, Streamlit page for metrics (extra).
Tests: hand-computed expectations on small fixtures; ingest idempotent; LiveClient with respx (headers `Accept: application/vnd.github+json`, `X-GitHub-Api-Version`, bearer token, `Link` pagination).
Prompt: "Implement §3. Build tests from tiny hand-made fixtures first, then the code."

## §4 Release Agent
Deliver: commit parser, bump, notes (template + optional LLM summary via `FakeLLM`-tested path), release risk, release-PR flow in dry-run, CLI `repopskit release plan|prepare`, reusable workflow `.github/workflows/release.yml` (`workflow_call`).
Tests: table-driven parser cases (feat, fix, scope, `!`, footer, merge commits, non-conventional); bump matrix incl. pre-1.0; notes snapshot; risk flags.
Prompt: "Implement §4. Parser tests first (table-driven)."

## §5 Dependency Agent
Deliver: requirements parser (`==` pins, comments, extras, markers; report unsupported lines instead of failing), PyPI client (fixture-tested), grouping, risk score exactly per architecture.md, decision function, flow (dry-run), CLI `repopskit deps scan|plan`, reusable workflow.
Tests: parser edge cases, risk table, auto-merge matrix, grouping.
Prompt: "Implement §5. Risk score weights exactly as architecture.md; test every row."

## §6 CVE Agent
Deliver: OSV client (`querybatch` + `vulns/{id}`), affected-range matching via `packaging`, severity extraction (no invention), reachability scanner (AST), `data/vuln_symbols.yml` with sourced entries for P2/P3 only, fix PR flow (dry-run), MTTR report, CLI `repopskit cve scan|plan|report`.
Tests: range matching incl. boundaries; reachability reachable/unreachable/unknown; fixture advisories for P2 and P3; MTTR math.
Prompt: "Implement §6. Use the OSV fixtures recorded in §2. For vuln_symbols.yml, derive symbols from the advisory text/patch and cite the source URL; if unsure, leave the result `unknown` and tell me."

## §7 ML layer
Deliver: features, flaky rule + LogisticRegression classifier, MAD anomaly detector, log triage (rules then LLM fallback with JSON validation), eval scripts producing a Markdown report in `out/eval.md`, CLI `repopskit ml flaky|anomaly|triage|eval`.
Tests: rule detects same-commit pass/fail; classifier deterministic with seed; anomaly flags planted 3× slowdown and ignores noise; triage accuracy on labelled fixtures asserted ≥ a threshold you measure and record in ADR.
Prompt: "Implement §7. Evaluation uses planted_problems.json as ground truth. Report measured numbers only."

## §8 Friction Miner and Traffic Controller
Deliver: miner (stale PR, retry rate, slow job, long queue), issue renderer with dedupe marker and cap, traffic controller (labels by changed paths/size, duplicate and bot-spam detection, batching suggestions), CLI `repopskit friction scan|issues`, `repopskit traffic plan`.
Tests: each finding detected in generated history; dedupe; cap; heuristics boundaries.
Prompt: "Implement §8. Every finding must carry numeric evidence and ids."

## §9 Polish
Deliver: before/after run on the demo (record real measured numbers in README), weekly digest (`repopskit digest`), dashboard pages, architecture diagram (Mermaid in architecture.md), ADRs finalised, demo GIF script/instructions (I record it), README final with "How this maps to a real engineering org", CHANGELOG generated by Release Agent on itself, full-suite green.
Prompt: "Implement §9. Fill README numbers only from `out/` reports generated by real runs; show the commands used."

---
## Token and limit discipline (Pro plan)
- Use Sonnet (`/model sonnet`). Do not use Opus for this project.
- `/clear` between phases; `/compact` if a phase runs long.
- Ask Claude to use Plan Mode for §2 and §6 only, then implement.
- Do not paste whole files into chat; refer to paths. Let tests report failures; fix from the failure text.
- If a limit is near: finish the current test-green slice, commit, update `docs/progress.md`, stop. The next session resumes from progress.md.
