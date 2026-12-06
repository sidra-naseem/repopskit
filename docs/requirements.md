# Requirements

## 1. Goal
Show, with measurable before/after evidence, a toolkit that automates a GitHub repo's release, dependency, CVE and CI-health workflows and scales to high PR/CI volume. Target audience: an AI/ML engineering role focused on AI-augmented engineering, metric-driven CI optimisation, stakeholder collaboration, and turning friction into self-sustaining automation.

## 2. Scope decisions
- Delivery: CLI + reusable GitHub Actions workflows (`workflow_call`). A webhook receiver (GitHub App) is a stretch goal, only after Phase 9.
- GitHub access: `GitHubClient` protocol with `LiveClient` (httpx + token) and `FixtureClient` (JSON files). All logic is tested via `FixtureClient`.
- Ecosystem: Python (`requirements.txt`) first. npm is out of scope unless added later by ADR.
- GitHub cannot backdate PRs, reviews, or workflow runs. Historical data for metrics/friction comes from a deterministic fixture generator that mimics the real API schema (`scripts/gen_history.py`). Git commit history can be backdated locally. The README must say this plainly.

## 3. Functional requirements (RepOpsKit)
| ID | Requirement | Acceptance |
|---|---|---|
| FR-CFG-1 | Load and validate `repopskit.yml` | Unknown key or bad type → clear error; defaults documented |
| FR-MET-1 | Ingest workflow runs, jobs, PRs, reviews into SQLite | Idempotent upsert; re-ingest creates no duplicates |
| FR-MET-2 | Compute DORA: deployment frequency, lead time for changes, change failure rate, time to restore | Unit-tested against hand-computed fixture values |
| FR-MET-3 | PR cycle time, time to first review, CI duration p50/p90, retry rate | Same |
| FR-REL-1 | Parse Conventional Commits, compute semver bump | Covers feat, fix, `!` and `BREAKING CHANGE:`; non-conventional commits reported, not crashed on |
| FR-REL-2 | Generate release notes grouped by type with PR links | Deterministic template; LLM only polishes the summary paragraph |
| FR-REL-3 | Open a release PR (changelog + version bump); tag only after human merge | Dry-run prints the PR body, writes nothing |
| FR-REL-4 | Release risk flag | Triggered by files-changed threshold on critical paths or missing tests |
| FR-DEP-1 | Parse `requirements.txt` pins and fetch latest versions from PyPI JSON | Offline fixture tests |
| FR-DEP-2 | Group updates by policy | One group per (bump level) by default |
| FR-DEP-3 | Risk score 0–100 per update | Formula in architecture.md §Risk score; unit-tested |
| FR-DEP-4 | Auto-merge decision | Only if policy enabled AND score ≤ threshold AND CI green AND no open CVE regression |
| FR-CVE-1 | Query OSV for each pinned dependency | Fixture-tested; no network in tests |
| FR-CVE-2 | Reachability: is a vulnerable symbol used in the code | Static AST analysis; result `reachable`, `unreachable`, or `unknown`, never silently guessed |
| FR-CVE-3 | Fix PR with bumped pin, tests run, plain-language impact text | Dry-run prints the PR |
| FR-CVE-4 | MTTR and SLA breach report | From advisory published date (or detected date) to fix merge |
| FR-ML-1 | Flaky detection and classifier | Evaluated against `planted_problems.json`; report precision/recall |
| FR-ML-2 | CI duration anomaly detection | Detects the planted slowdown; false-positive rate reported |
| FR-ML-3 | Failure-log triage into infra / flaky / real_bug / dependency / unknown | Rules first, LLM only for `unknown`; accuracy reported on labelled fixtures |
| FR-FRI-1 | Mine friction patterns (stale PR, high retry rate, slow job) | Each finding carries evidence (numbers, run/PR ids) |
| FR-FRI-2 | Open improvement issues, capped per run, deduplicated | Dry-run prints; marker in body prevents duplicates |
| FR-FRI-3 | PR traffic control: label, detect duplicate/bot-spam PRs, suggest batching | Heuristics documented, tested |
| FR-DASH-1 | Streamlit dashboard + weekly Markdown digest | Digest generated from DB; snapshot-tested |

## 4. Non-functional requirements
- Safety: dry-run default; audit record for every action; no secret in logs or fixtures.
- Determinism: same input → same output (seeded randomness, injected clock).
- Cost: LLM calls go through one wrapper with budget cap, caching by input hash, and `FakeLLM` in tests.
- Performance: ingest 10k runs and compute metrics in under 30 s on a laptop (measure, do not assume).
- Quality: ruff and mypy strict clean; coverage ≥ 85% on `src/repopskit` (excluding `cli.py` glue).
- Reproducibility: `scripts/gen_history.py --seed N` regenerates identical fixtures.

## 5. OrderTrack (sample app) requirements
### Endpoints
| Method/Path | Behaviour |
|---|---|
| `POST /orders` | Body: `customer_email` (valid email), `sku` (1–64 chars), `quantity` (int ≥ 1, ≤ 1000), `unit_price_cents` (int ≥ 0). Creates order with status `created`, `total_cents = quantity*unit_price_cents`. 201 |
| `GET /orders/{id}` | 200 or 404 |
| `PATCH /orders/{id}/status` | Body `{"status": ...}`. Enforces the state machine. Invalid transition → 409. Unknown order → 404. Unknown status → 422 |
| `GET /orders?status=&limit=&offset=` | Filter by status (invalid → 422), `limit` 1–100 default 20, ordered by `id` ascending |
| `GET /health` | `{"status":"ok"}` |
| `GET /` | HTML page (Jinja2 + htmx, vendored JS file, no CDN) listing orders with a status dropdown; htmx partial at `GET /ui/orders` and `POST /ui/orders/{id}/status` |

### State machine
`created→paid`, `created→cancelled`, `paid→shipped`, `paid→cancelled`, `shipped→delivered`. `delivered` and `cancelled` are terminal. Every change appends a row to `order_status_history`.

### Tests
50 tests ±10: unit (state machine, schemas), API (every endpoint, every error path), UI partials, DB. Fast when healthy (< 10 s) except the planted slow fixture.

### Planted problems (ground truth in `examples/ordertrack/planted_problems.json`)
The file is committed (excluded from the published demo repo), holds all of P1-P10, and is rewritten identically by plant and revert. Each entry has `id, kind, location, expected_module, expected_detection, how_to_verify` (plus optional `details`). P6-P10 entries point to the generator's `fixtures/ground_truth.json` and carry the generator seed.
| # | Problem | Module that must find it |
|---|---|---|
| P1 | `requirements.txt` pins old versions of `requests` and `pydantic` (versions chosen so a newer release exists and OSV reports no advisory for them; confirmed from recorded PyPI/OSV fixtures). `jinja2` 3.1.5 is outdated too but counts as P3 only | Dependency Agent |
| P2 | One pinned dependency with a real, OSV-confirmed advisory whose vulnerable code path IS used (candidates to verify via OSV: an old `starlette` or `python-multipart`) | CVE Agent (reachable) |
| P3 | One pinned dependency with a real OSV advisory whose vulnerable symbol is used nowhere. For jinja2 GHSA-cpwx-vrp4-4pq7 the symbol is the `\|attr` filter (`jinja2.filters.do_attr`, per fix commit 90457bbf), so reachability scans templates (`*.html`, `*.jinja`, `*.j2`, `templates/`) for `\|attr` plus Python references; `jinja2.sandbox` is only the exploit precondition and is reported separately | CVE Agent (unreachable → deprioritised) |
| P4 | 4 flaky tests: time-based, set/dict ordering, shared DB state, seeded-random failure at 20–30% rate | Flaky classifier |
| P5 | Slow CI: no pip cache, serial jobs, `time.sleep` in a fixture | Bottleneck detector |
| P6 | 30+ Conventional Commit commits across 30+ PRs, mixed feat/fix/chore/`!` | Release Agent |
| P7 | One PR open and unreviewed for 5+ days (fixture history) | Friction Miner |
| P8 | One CI job retried ~30% of the time (fixture history) | Friction Miner |
| P9 | Duplicate/bot-spam PRs (same title/files, fixture history) | Traffic Controller |
| P10 | Synthetic `build` workflow (own fixture runs, not the `ci` workflow): the `test` job runs 3x slower over about 8 consecutive runs of 40, +/-10% noise elsewhere, plus one transient single-run spike that must not be flagged. Per-test results for P4 are also synthetic (`fixtures/test_results.json`, ADR-022) | Anomaly detector |

Rule: every claim about a vulnerable or outdated version must be verified against OSV/PyPI responses saved to `tests/fixtures/`. Do not rely on memory.
