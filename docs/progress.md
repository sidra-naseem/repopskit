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
Phase 2 part B: `scripts/plant_problems.py` (P1-P5, idempotent, `--revert`, `--status`, `--dry-run`, refuses unknown content), `scripts/gen_history.py` (P6-P9: 35 backdated Conventional Commits in a separate repo under `out/`, synthetic PR/review/run/job fixtures, `--seed`, `--end-date`), `scripts/planted_truth.py`. Versions verified on OSV/PyPI and recorded in `tests/fixtures/osv|pypi/`: P2 python-multipart 0.0.30 (GHSA-v9pg-7xvm-68hf), P3 jinja2 3.1.5 (GHSA-cpwx-vrp4-4pq7), P1 requests 2.33.0 / pydantic 2.9.2 / jinja2 3.1.5. Planted app run in a temp copy: healthy suite passes (56), all four flaky tests fail intermittently. ADR-011, ADR-012. `examples/ordertrack` itself stays clean (52 tests). Root suite 51 tests.

## Next step
Run §3 prompt from `docs/development-plan.md` (Metrics Engine).

## Open questions
- Reviewer minor from part A left open: `fastapi.testclient` warns httpx is deprecated in favour of `httpx2`.
- PR and review payload fields in the generated fixtures are synthetic: TODO(verify) against a real capture (not listed in `docs/external-apis.md`).
- SQLAlchemy 2.0.50 / pytest 8.4.2 pins not re-verified on PyPI (ADR-010).
- Planted jinja2 3.1.5 serves both P1 and P3 (ADR-011); say if P3 should be a different package.
- P6-P9 ground truth is in the generator output only, not in `examples/ordertrack/planted_problems.json` (ADR-012).
