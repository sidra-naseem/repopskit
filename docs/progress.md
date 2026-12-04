# Progress (update at the end of every session)

Current phase: **2 OrderTrack** done (parts A and B). Next: 3 Metrics

| Phase | Status |
|---|---|
| 1 Foundation | done |
| 2 OrderTrack | done |
| 3 Metrics | todo |
| 4 Release | todo |
| 5 Dependency | todo |
| 6 CVE | todo |
| 7 ML | todo |
| 8 Friction/Traffic | todo |
| 9 Polish | todo |

## Last session
Phase 2 cleanup after part B review. `planted_problems.json` is now committed with P1-P9 in the skill's schema (id, kind, location, expected_module, expected_detection, how_to_verify, details); plant/revert rewrite it identically and never delete it; P6-P9 point to the generator output and carry seed 42. Plant/revert test moved to `tests/scripts/` and compares sha256 hashes. P1 re-chosen with `scripts/record_p1_fixtures.py` (one approved batch: 2 PyPI GETs, 1 OSV querybatch, 2 vuln GETs; full responses saved): requests 2.33.1 and pydantic 2.13.5 have no OSV advisory; jinja2 3.1.5 is P3 only. Docs updated: requirements §5, ADR-009 addendum, plant-problem skill, development-plan §3 first step. Ruff, mypy, pytest green.

## Next step
Run §3 prompt from `docs/development-plan.md` (Metrics Engine), starting with `--record` of real GitHub PR, review and run responses.

## Open questions
- The planted pins requests 2.33.1 / pydantic 2.13.5 were not test-installed with the other planted pins (no further network used); resolution against fastapi 0.165.0 is unverified.
- `fastapi.testclient` warns httpx is deprecated in favour of `httpx2`; left as is.
- PR/review payload fields in generated fixtures are synthetic (TODO(verify), resolved by the §3 first step).
- SQLAlchemy 2.0.50 / pytest 8.4.2 pins not re-verified on PyPI (ADR-010).
- ADR-009 got the demo-repo exclusion note; ADR-007 is the demo-repo ADR, move it there if preferred.

