# RepOpsKit

AI-augmented GitHub repo operations in one toolkit: release management, autonomous dependency updates, proactive CVE remediation (with reachability), and metric-driven CI health. Built to handle the PR and CI volume of an AI-augmented engineering team.

> Status: see `docs/progress.md`. Metrics in this README are filled in during Phase 9 from real runs; none are claimed before then.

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

## How this maps to a real engineering org
| Org need | RepOpsKit answer |
|---|---|
| Automated release lifecycle | Release Agent with human approval gate |
| Autonomous dependency updates and CVE fixes | Dependency + CVE Agents with risk scoring and reachability |
| Metric-driven CI/velocity work | Metrics Engine, anomaly detection, bottleneck report |
| Stakeholder collaboration and best practices | Policy-as-code (`repopskit.yml`), ADRs in `docs/decisions.md`, weekly digest |
| Friction → automation at AI scale | Friction Miner and PR Traffic Controller |

## Docs
`docs/requirements.md` · `architecture.md` · `database-design.md` · `development-plan.md` · `decisions.md` · `testing-strategy.md` · `external-apis.md` · `progress.md`

## Building with Claude Code
Open the repo in VS Code with the Claude Code extension. `CLAUDE.md` and `.claude/` are already configured. Use the per-phase prompts in `docs/development-plan.md`.
