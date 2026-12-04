# Progress (update at the end of every session)

Current phase: **3 Metrics**, parts A and B done except the Streamlit page. Next: 3 part C (Streamlit metrics page, optional extra), then Phase 4

| Phase | Status |
|---|---|
| 1 Foundation | done |
| 2 OrderTrack | done |
| 3 Metrics | A, B done; Streamlit page pending |
| 4 Release | todo |
| 5 Dependency | todo |
| 6 CVE | todo |
| 7 ML | todo |
| 8 Friction/Traffic | todo |
| 9 Polish | todo |

## Last session
Phase 3 part B: `store/` (SQLAlchemy tables, idempotent `ingest_github`/`ingest_releases`), `metrics/` (dora, pr_metrics, ci_metrics, report; pure functions, hand-computed tests), CLI `repopskit metrics ingest|report` (`--fixtures DIR` or `--live`; `--releases FILE`). Added `head_branch` to workflow_runs (needed for time to restore) and metrics config keys (db_path, default_branch, failure_release_pattern, failure_window_days). Releases come only from a JSON file (no GitHub releases endpoint recorded). Ruff, mypy green; same 3 pre-existing plant test failures.

Earlier: part A (GitHub client).
Phase 3 part A done. Real GitHub recordings committed (`tests/fixtures/github/`, secret grep clean). TODO(verify) resolved in external-apis.md and gen_history.py (PR detail-only fields documented). Added `src/repopskit/github/` (GitHubClient Protocol, FixtureClient, LiveClient with Link pagination, rate-limit wait/raise, bounded GET retry, writes blocked in dry-run), pydantic models, errors, respx tests in `tests/github/`. Ruff and mypy clean; 3 pre-existing failures in `tests/scripts/test_plant_problems.py` (see open questions).

Previous session (Phase 2 cleanup): see git log.
Phase 2 cleanup after part B review. `planted_problems.json` is now committed with P1-P9 in the skill's schema (id, kind, location, expected_module, expected_detection, how_to_verify, details); plant/revert rewrite it identically and never delete it; P6-P9 point to the generator output and carry seed 42. Plant/revert test moved to `tests/scripts/` and compares sha256 hashes. P1 re-chosen with `scripts/record_p1_fixtures.py` (one approved batch: 2 PyPI GETs, 1 OSV querybatch, 2 vuln GETs; full responses saved): requests 2.33.1 and pydantic 2.13.5 have no OSV advisory; jinja2 3.1.5 is P3 only. Docs updated: requirements §5, ADR-009 addendum, plant-problem skill, development-plan §3 first step. Ruff, mypy, pytest green.

## Next step
Run §3 prompt from `docs/development-plan.md` (Metrics Engine), starting with `--record` of real GitHub PR, review and run responses.

## Open questions
- The planted pins requests 2.33.1 / pydantic 2.13.5 were not test-installed with the other planted pins (no further network used); resolution against fastapi 0.165.0 is unverified.
- `fastapi.testclient` warns httpx is deprecated in favour of `httpx2`; left as is.
- Changed-file paths for a PR need the PR files endpoint, which is not recorded (TODO(verify) before metrics use it).
- `tests/scripts/test_plant_problems.py` (3 tests) fails on Windows with core.autocrlf=true: working copy of planted_problems.json is CRLF but the script writes LF, so hashes differ. Fails on a clean tree too; not touched this session.
- SQLAlchemy 2.0.50 / pytest 8.4.2 pins not re-verified on PyPI (ADR-010).
- ADR-009 got the demo-repo exclusion note; ADR-007 is the demo-repo ADR, move it there if preferred.
