# Testing strategy

## Principles
Offline, deterministic, fast. Tests are written before the logic for parsers, scorers and state machines. A test that needs the network is a bug.

## Layers
| Layer | Tooling | What |
|---|---|---|
| Unit | pytest | Pure functions: commit parser, bump, risk score, DORA, MAD anomaly, reachability AST scan |
| Component | pytest + `FixtureClient`, in-memory SQLite | Ingest idempotency, flows in dry-run, issue dedupe |
| HTTP clients | respx | `LiveClient` and OSV/PyPI clients against recorded JSON; headers, pagination, errors |
| LLM | `FakeLLM` | Prompt construction, JSON validation, cache, budget cap. No real model in CI |
| ML eval | scripts + pytest marker `eval` | Precision/recall vs `planted_problems.json`; thresholds asserted loosely and results printed |
| CLI | typer `CliRunner` | Exit codes, dry-run output |
| OrderTrack | pytest + FastAPI `TestClient` | 50 ± 10 tests, see requirements §5 |

## Fixtures
`tests/fixtures/` holds saved real or generated API payloads: `github/runs_*.json`, `github/jobs_*.json`, `github/pulls_*.json`, `osv/<id>.json`, `pypi/<pkg>.json`, `logs/labelled.json`. Each fixture folder has `README.md` stating source and capture date. Real captures come from running the `--record` helper once, with a human-supplied token; never hand-edit a real capture without noting it.

## Determinism rules
Inject `Clock`. Seed every RNG (`random.Random(seed)`, `random_state=seed`). Sort before comparing. No `datetime.now()` in `src/` outside `SystemClock`.

## Coverage and gates
`pytest --cov=repopskit` ≥ 85%. CI runs ruff, mypy strict, pytest. Phase is "done" only when all pass.

## Planted flaky tests (OrderTrack) — design
1. Time-based: asserts `updated_at` second equals `created_at` second after a short operation; fails at second boundaries.
2. Ordering: asserts a list built from a `set` of statuses equals a fixed list.
3. Shared state: two tests share a module-level DB and one assumes an empty table; fails when order of execution changes (use `pytest-randomly`-style shuffle via a CI flag or `-p no:randomly` off).
4. Seeded-random: `random.random() < 0.25` triggers a simulated timeout failure; seed comes from `PYTHONHASHSEED`/time so it varies.
Ground truth names go in `planted_problems.json`. Mark them with a comment `# PLANTED` only in the generator, not in the committed test source the detector reads, so detection is blind.

## Eval protocol (Phase 7)
Run OrderTrack tests N=30 times across fixture commits (synthetic run history generated with the same flaky probabilities), compute per-test features, report precision/recall/F1 of the classifier and rule baseline. Report numbers as measured; never hard-code claimed results.
