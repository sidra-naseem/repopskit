## Commit messages
Never add attribution to commits or PRs: no "Co-Authored-By" trailer, no "Generated with Claude Code" line, no mention of Claude or Anthropic in commit messages, PR bodies or code comments. Commit messages contain only the Conventional Commit text.

# RepOpsKit — Claude Code project memory

RepOpsKit automates GitHub repo operations: releases, dependency updates, CVE remediation, CI/DORA metrics, flaky-test and friction detection. The sample target app is **OrderTrack** (`examples/ordertrack/`, FastAPI). It exists to carry planted problems that RepOpsKit finds and fixes.

## Working agreement (read first, every session)
1. Read `docs/progress.md` to learn the current phase. Then read ONLY the docs that phase needs (table below). Never read the whole repo.
2. Build ONE phase per session. Follow `docs/development-plan.md` for that phase. Do not start the next phase.
3. Tests first for parsing, scoring and state-machine logic. Run only the relevant tests while working; run the full suite once at the end.
4. Never invent facts: GitHub/OSV/PyPI API fields, package versions, CVE IDs, CLI flags. Use `docs/external-apis.md`. If a fact is not there, verify it (fetch a real response into `tests/fixtures/`) or mark `TODO(verify)` and ask me. Never guess a CVE ID or version.
5. No network in tests. Use fixtures and `FakeLLM`. Real LLM or GitHub calls only in explicit `--live` commands.
6. Safe by default: dry-run is the default for every action that writes to GitHub. Every automated action writes an audit record (`docs/architecture.md` §Audit).
7. At the end of the session: update `docs/progress.md` (done / next / open questions), add ADRs to `docs/decisions.md` for non-obvious choices, commit with a Conventional Commit message. Never `git push`; I push.
8. If a requirement is ambiguous or conflicts with these docs, stop and ask one concise question instead of guessing.

## Which docs to read per phase
| Phase | Read |
|---|---|
| 1 Foundation | requirements, architecture, development-plan §1 |
| 2 OrderTrack | requirements §OrderTrack, database-design §OrderTrack, testing-strategy, development-plan §2 |
| 3 Metrics | architecture, database-design §RepOpsKit, external-apis, development-plan §3 |
| 4 Release | architecture, external-apis, development-plan §4 |
| 5 Dependency | architecture, external-apis, development-plan §5 |
| 6 CVE | architecture, external-apis, development-plan §6 |
| 7 ML | database-design, testing-strategy, development-plan §7 |
| 8 Friction | architecture, development-plan §8 |
| 9 Polish | all docs headings only, development-plan §9 |

Detailed conventions live in `.claude/rules/*.md` (auto-loaded). Reusable procedures live in `.claude/skills/`. Delegated reviewers live in `.claude/agents/`.

## Stack
Python 3.11+, `src/` layout, package `repopskit`. Typer (CLI), httpx (HTTP), pydantic v2 (models/config), SQLAlchemy 2 + SQLite (storage), scikit-learn (ML), anthropic SDK (LLM), Streamlit (dashboard, optional extra), pytest, ruff, mypy.

## Commands
- Install: `pip install -e ".[dev]"`
- Tests: `pytest -q` · one file: `pytest tests/test_x.py -q` · coverage: `pytest --cov=repopskit -q`
- Lint/format/types: `ruff check . && ruff format --check . && mypy src`
- CLI: `repopskit --help`
- OrderTrack tests: `cd examples/ordertrack && pytest -q`

## Layout
```
src/repopskit/   core, config, github/, store/, metrics/, release/, deps/, cve/, ml/, friction/, llm/, cli.py
tests/           mirrors src/, fixtures in tests/fixtures/
examples/ordertrack/   sample app (deliberately flawed, see docs/requirements.md)
scripts/         plant_problems.py, gen_history.py
data/            curated data (vuln_symbols.yml)
docs/            design docs   .claude/  rules, skills, agents
```

## Hard "never"
Never commit secrets or `.env`. Never call a real API in tests. Never auto-merge without the policy checks in `docs/architecture.md`. Never silence a failing test to make it pass; fix the cause or report it. Never add a dependency not listed in `pyproject.toml` without an ADR. Never write files outside the repo.
