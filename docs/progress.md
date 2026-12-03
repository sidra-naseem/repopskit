# Progress (update at the end of every session)

Current phase: **2 OrderTrack** — Phase 2 part A done (clean app); part B (plant script, history generator) todo

| Phase | Status |
|---|---|
| 1 Foundation | done |
| 2 OrderTrack | Phase 2 part A done |
| 3 Metrics | todo |
| 4 Release | todo |
| 5 Dependency | todo |
| 6 CVE | todo |
| 7 ML | todo |
| 8 Friction/Traffic | todo |
| 9 Polish | todo |

## Last session
Phase 2 part A: clean OrderTrack in `examples/ordertrack/` (FastAPI, SQLAlchemy 2, Jinja2 + vendored htmx 2.0.11). 52 tests, all green offline in ~2.5 s; ruff/mypy clean; clean `requirements.txt` and `.github/workflows/ci.yml`. No planted problems, no `planted_problems.json`. ADR-009, ADR-010. Pins checked against PyPI (summary fixture in `tests/fixtures/pypi/`).

## Next step
Phase 2 part B: `scripts/plant_problems.py` (P1-P5, `--revert`), `scripts/gen_history.py` (P6-P9), `planted_problems.json`. Verify P1-P3 versions against OSV/PyPI first (ask before network).

## Open questions
- `fastapi.testclient` warns that httpx is deprecated in favour of `httpx2`; left as is (not verified what `httpx2` is). Decide in part B.
- SQLAlchemy 2.0.50 / pytest 8.4.2 pins not re-verified on PyPI (see ADR-010).
- Reviewer minor 4 (httpx deprecation warning) left open. `examples/ordertrack` tests are not part of root `pytest`; CI for them runs only if the dir becomes its own repo.
