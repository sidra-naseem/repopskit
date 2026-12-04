# Progress (update at the end of every session)

Current phase: **6 CVE** done. Next: Phase 7 (ML). Streamlit metrics page stays in Phase 9

| Phase | Status |
|---|---|
| 1 Foundation | done |
| 2 OrderTrack | done |
| 3 Metrics | done (Streamlit page deferred to Phase 9) |
| 4 Release | done |
| 5 Dependency | done |
| 6 CVE | done |
| 7 ML | todo |
| 8 Friction/Traffic | todo |
| 9 Polish | todo (includes Streamlit metrics page from Phase 3) |

## Last session
Phase 6: `cve/` (OSV client Protocol + fixture/httpx clients, range matching incl. boundaries and withdrawn, severity from advisory data only, ast reachability with file:line evidence, `data/vuln_symbols.yml` for P2/P3, dry-run fix plan with audit, MTTR/SLA report), CLI `repopskit cve scan|plan|report`. ADR-019/020. Tests offline (respx + `tests/fixtures/osv`), fixtures untouched. Acceptance on a planted copy of OrderTrack (in ignored `out/`): P2 reachable at `app/forms.py:15` (`parse_form` call), P3 unreachable (inferred symbol).

Earlier: Phase 5.
Phase 5: `deps/` (parser, PyPI client Protocol + fixture/httpx clients, target choice, risk score with every row tested, auto-merge decision, grouping, dry-run flow with audit), CLI `repopskit deps scan|plan`, reusable `deps.yml`. ADR-017/018. Tests offline (respx + `tests/fixtures/pypi`), fixtures untouched. P1 verified: requests 2.33.1->2.34.2, pydantic 2.13.5->2.14.4 (minor, risk 20).

Earlier: Phase 4.
Phase 4: `release/` (commits parser, bump incl. pre-1.0, deterministic notes + optional LLM summary via `FakeLLM`, risk flags, dry-run release-PR flow, local git reader), minimal `llm/` (Protocol, FakeLLM, prompt), CLI `repopskit release plan|prepare` (every action audited), reusable `.github/workflows/release.yml` (`workflow_call`, plan only). ADR-015/016. Reviewer defects fixed (prompt-tag escaping, typed errors, audited refusals, workflow env injection). Ruff, mypy, pytest green.

Earlier: Phase 3 part B.
Phase 3 part B: `store/` (SQLAlchemy tables, idempotent `ingest_github`/`ingest_releases`), `metrics/` (dora, pr_metrics, ci_metrics, report; pure functions, hand-computed tests), CLI `repopskit metrics ingest|report` (`--fixtures DIR` or `--live`; `--releases FILE`). Added `head_branch` to workflow_runs (needed for time to restore) and metrics config keys (db_path, default_branch, failure_release_pattern, failure_window_days). Releases come only from a JSON file (no GitHub releases endpoint recorded). Ruff, mypy, pytest green. The 3 plant test failures on Windows are fixed by `.gitattributes` (`* text=auto eol=lf`). Reviewer notes: no 10k-run ingest timing measured yet; ingest makes per-run/per-PR calls (live-mode risk); metric boundary tests could be broader.

Earlier: part A (GitHub client).
Phase 3 part A done. Real GitHub recordings committed (`tests/fixtures/github/`, secret grep clean). TODO(verify) resolved in external-apis.md and gen_history.py (PR detail-only fields documented). Added `src/repopskit/github/` (GitHubClient Protocol, FixtureClient, LiveClient with Link pagination, rate-limit wait/raise, bounded GET retry, writes blocked in dry-run), pydantic models, errors, respx tests in `tests/github/`. Ruff and mypy clean; 3 pre-existing failures in `tests/scripts/test_plant_problems.py` (see open questions).

Previous session (Phase 2 cleanup): see git log.
Phase 2 cleanup after part B review. `planted_problems.json` is now committed with P1-P9 in the skill's schema (id, kind, location, expected_module, expected_detection, how_to_verify, details); plant/revert rewrite it identically and never delete it; P6-P9 point to the generator output and carry seed 42. Plant/revert test moved to `tests/scripts/` and compares sha256 hashes. P1 re-chosen with `scripts/record_p1_fixtures.py` (one approved batch: 2 PyPI GETs, 1 OSV querybatch, 2 vuln GETs; full responses saved): requests 2.33.1 and pydantic 2.13.5 have no OSV advisory; jinja2 3.1.5 is P3 only. Docs updated: requirements §5, ADR-009 addendum, plant-problem skill, development-plan §3 first step. Ruff, mypy, pytest green.

## Next step
Phase 7: ML layer per `docs/development-plan.md` §7.

## Open questions
- The planted pins requests 2.33.1 / pydantic 2.13.5 were not test-installed with the other planted pins (no further network used); resolution against fastapi 0.165.0 is unverified.
- `fastapi.testclient` warns httpx is deprecated in favour of `httpx2`; left as is.
- Changed-file paths for a PR need the PR files endpoint, which is not recorded (TODO(verify) before metrics use it).
- SQLAlchemy 2.0.50 / pytest 8.4.2 pins not re-verified on PyPI (ADR-010).
- ADR-009 got the demo-repo exclusion note; ADR-007 is the demo-repo ADR, move it there if preferred.
- Phase 4: LLM wrapper (cache, budget, `llm_calls`) not built (ADR-016); release apply mode needs the create-PR API verified (ADR-015).
- Phase 5: only requests/pydantic have full PyPI fixtures; other packages report 'no PyPI data'. Live `deps` path and `deps.yml` never exercised. Apply mode (create PR) not built.
- Phase 6 reviewer, not fixed: legacy `multipart` import name (pre-rename python-multipart) is not in vuln_symbols (unverified); framework-mediated use (FastAPI `Form`/`UploadFile` calls parse_form internally) reports unreachable, only caveated; querybatch pagination not followed; two advisories on one package give two PRs.
- Phase 6 OPEN: verify the P3 symbol (`jinja2.sandbox`, inferred from advisory text) against the fix commit 90457bbf33b8662926ae65cdde4c4c32e756e403.
- Phase 6: apply mode (create fix PR) not built; live OSV client and querybatch pagination (`next_page_token`) unverified; `cve report` reads a records JSON file (no detection-time store yet); two advisories on one package give two PRs. P2 is reachable but low severity, so the default `min_severity: medium` skips it in `plan`.
