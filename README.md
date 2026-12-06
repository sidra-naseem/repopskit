# RepOpsKit

AI-augmented GitHub repo operations in one toolkit: release management, autonomous dependency updates, proactive CVE remediation (with reachability), and metric-driven CI health. Built to handle the PR and CI volume of an AI-augmented engineering team.

> Status: all nine phases built; see `docs/progress.md`. Every number below was produced by a command shown next to it, on one Windows machine, offline. Synthetic data is labelled as such.

## Modules
| Module | What it does |
|---|---|
| Metrics Engine | DORA metrics, PR cycle/review time, CI duration, retry rate |
| Release Agent | Conventional commits → semver bump → release notes → release PR |
| Dependency Agent | Grouped update PRs, risk score, policy-based auto-merge |
| CVE Agent | OSV.dev lookup, static reachability check, fix PR, MTTR |
| ML layer | Flaky-test classifier, CI duration anomaly detection, failure-log triage |
| Friction Miner / Traffic Controller | Finds workflow friction, opens evidence-backed issues, labels and dedupes PRs |

## Quickstart
```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
pytest -q
repopskit --help
```
All write actions default to `mode: dry-run` in `repopskit.yml`.

## Demo target
`examples/ordertrack/` is a small FastAPI order service seeded with realistic problems (old pins, a vulnerable dependency, a vulnerable-but-unused dependency, flaky tests, slow CI). `scripts/plant_problems.py` and `scripts/gen_history.py` create them reproducibly.

## Measured results
GitHub cannot backdate PRs or runs, so history for metrics, ML and friction comes from a seeded generator (`scripts/gen_history.py`, seed 42): those numbers are **synthetic** and describe the generator, not a real team.

**Before/after on the demo app** (`python scripts/before_after.py --runs 3 --flaky-runs 15` → `out/before_after.md`; clean vs planted OrderTrack; local wall seconds, not GitHub CI):

| measurement | clean | planted |
|---|---|---|
| pins with an available update (`deps scan`, recorded PyPI data for 2 packages only) | 0 | 2 |
| known advisories (`cve scan`, recorded OSV data) | 0 | 2 (1 reachable) |
| local suite, median wall seconds of 3 runs | 6.37 | 11.83 |
| local suite, progress marks per run (`.` pass, F fail, E error) | 52 pass | 59-60 pass, 1-2 F, 1 E |
| regression tests, 15 runs: failures per test | none | `test_status_names_listed_in_order` 8, `test_updated_at_same_second_after_status_change` 5 |

The planted copy has more tests, so the time difference is not only the planted slow fixture. `test_orders_start_empty` and `test_upstream_latency_within_budget` did not fail in these 15 runs.

**Detectors on the synthetic history** (`repopskit ml eval ...` → `out/eval.md`; `repopskit friction scan --fixtures ...`):
- Flaky tests (held-out later commits): rule P/R/F1 1.000/1.000/1.000; classifier 1.000/0.750/0.857. The classifier is trained on the rule's labels, so it is not independent evidence.
- Anomaly: the planted 3x slowdown is flagged in 8/8 runs; the transient spike is flagged but not sustained; 4 other point flags, 0 sustained false positives.
- Friction: stale PR #36 (147 h, no review), re-run rate 0.286 (10 of 35 runs; reported for the whole `ci` workflow because re-runs cannot be tied to one job), duplicate bot PRs 37-40.
- Log triage (19 held-out logs, 6 real pytest logs and 13 hand-written synthetic ones): rules decided 9, all 9 correct; accuracy 0.579 and unknown rate 0.526 with a stand-in that always answers unknown. The real LLM stage is unmeasured. Rules were written from the dev split only.

## Limits
- Apply modes (creating PRs, issues, labels) are not built; every write action is dry-run and audited (`out/audit.jsonl`).
- No live GitHub run has been recorded for ingest at scale; the live loaders for PR file paths and issues are unverified.
- LLM prices are unset in `repopskit.yml`, so `--live` calls are refused until you set them.
- The webhook/GitHub App is a stretch goal and not built.

## Commands
```bash
pip install -e ".[dev]"            # add ".[dashboard]" for Streamlit
pytest -q && ruff check . && mypy src
python scripts/gen_history.py --out out/ordertrack-history --seed 42   # synthetic history
repopskit release plan --repo-path .          # CHANGELOG.md was produced this way
repopskit friction scan --fixtures out/ordertrack-history/fixtures --now 2026-12-01T12:00:00+00:00
repopskit metrics ingest --history out/ordertrack-history/fixtures   # scratch db_path advised
repopskit ml flaky --fixtures out/ordertrack-history/fixtures        # ingests test_results.json
repopskit digest --fixtures out/ordertrack-history/fixtures          # writes out/digest.md
streamlit run src/repopskit/dashboard/app.py  # REPOPSKIT_FIXTURES=out/ordertrack-history/fixtures for friction
```

## How this maps to a real engineering org
| Org need | RepOpsKit answer |
|---|---|
| Automated release lifecycle | Release Agent with human approval gate |
| Autonomous dependency updates and CVE fixes | Dependency + CVE Agents with risk scoring and reachability |
| Metric-driven CI/velocity work | Metrics Engine, anomaly detection, bottleneck report |
| Stakeholder collaboration and best practices | Policy-as-code (`repopskit.yml`), ADRs in `docs/decisions.md`, weekly digest |
| Friction → automation at AI scale | Friction Miner and PR Traffic Controller |

## Docs
`docs/demo-script.md` · `CHANGELOG.md` · `docs/requirements.md` · `architecture.md` · `database-design.md` · `development-plan.md` · `decisions.md` · `testing-strategy.md` · `external-apis.md` · `progress.md`

## Building with Claude Code
Open the repo in VS Code with the Claude Code extension. `CLAUDE.md` and `.claude/` are already configured. Use the per-phase prompts in `docs/development-plan.md`.
