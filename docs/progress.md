# Progress (update at the end of every session)

Current phase: **9 Polish** done. All phases built; remaining items are in Open questions. Streamlit metrics page stays in Phase 9

| Phase | Status |
|---|---|
| 1 Foundation | done |
| 2 OrderTrack | done |
| 3 Metrics | done (Streamlit page deferred to Phase 9) |
| 4 Release | done |
| 5 Dependency | done |
| 6 CVE | done |
| 7 ML | done |
| 8 Friction/Traffic | done |
| 9 Polish | done |

## Last session
Phase 9: `repopskit digest` (golden snapshot), `collect.py`, optional Streamlit dashboard (Metrics, Flaky tests, Friction pages; AppTest smoke tests), `HistoryClient` + `metrics ingest --history`, Mermaid diagram in architecture.md, `scripts/before_after.py` (clean vs planted OrderTrack, measured locally: median suite 6.37 s vs 11.83 s over 3 runs, 0 vs 2 updatable pins, 0 vs 2 advisories of which 1 reachable), CHANGELOG.md from the Release Agent dry-run, README with measured results and limits, `docs/demo-script.md` (you record the GIF). ADR-027.

Previous: Phase 8.
Phase 8: `friction/` (types, fixture loader, `miner.py` stale_pr/retried_job/slow_job/long_queue with numeric evidence and ids, `issues.py` marker dedupe + cap + audit, dry-run only, `traffic.py` labels/duplicates/bot spam/batching), config `friction.min_runs/slow_job_minutes/long_queue_minutes` and `traffic.*`, CLI `friction scan|issues`, `traffic plan`. ADR-026. On the seed-42 history: P7 (#36, 147 h), P8 (0.286 = 10/35, reported per workflow because reruns cannot be attributed to the `test` job), P9 (37-40, keep 37). Not built: live loader (PR files endpoint unrecorded), apply mode for issues/labels (APIs unrecorded). slow_job/long_queue thresholds are assumptions with no planted data; only unit-tested.

Previous: Phase 7 triage v2.
Phase 7 triage v2 (ADR-025, supersedes ADR-024 categories): categories infra/flaky/real_bug/dependency/unknown; YAML rules `data/triage_rules.yml`; `ml/triage_cluster.py` (exact-match clustering after normalisation); `tests/fixtures/logs/labelled.json` (11 real pytest logs from a planted OrderTrack copy + synthetic, dev/test split) and README; `ml eval` reports dev and test per-category precision/recall, confusion, rule vs LLM share (FakeLLM stand-in always unknown). Measured TEST: 9/19 resolved by rules, all correct, accuracy 0.579, unknown rate 0.526; rules not tuned after the test run. `test_orders_start_empty` has no real failure log (pytest-randomly not installed, no network).

Previous: Phase 7 part B (v1).
Phase 7 part B: `ml/triage.py` (rules then audited LLM, JSON validated, untrusted log redacted and delimited), prompt `log_triage.md`, 18 labelled synthetic logs in `tests/fixtures/ml/triage`, `ml/triage_eval.py`, CLI `ml triage [--live]` and `ml eval` (writes `out/eval.md`). ADR-024. Measured: triage coverage 16/18, accuracy on covered 16/16 (rules only; LLM stage unmeasured). Onboarding handoff: `docs/handoff-phases-1-7.md`.

Phase 7 part A (below).
Phase 7 part A, two commits. (1) `scripts/history_extra.py`: additive synthetic `test_results.json`, `build_runs.json`/`build_jobs.json` (40 runs) and P10 (3x `test`-job slowdown over 8 runs, one spike); existing runs/jobs/PRs/reviews/P6-P9/SHAs hash-pinned unchanged. ADR-022 (flaky probabilities 0.15/0.20/0.10/0.25 are synthetic assumptions, never tuned). (2) `llm/wrapper.py` (cache, monthly budget, `llm_calls`, JSON retry then fallback), `llm/anthropic_client.py` (built, stub-tested only), `ml/` (features, flaky, anomaly, evaluate, load, report), store tables `test_results`/`llm_calls`/`llm_cache`, CLI `repopskit ml flaky|anomaly`. ADR-023. Measured on the seed-42 synthetic history (held-out 14 of 35 commits): rule P/R/F1 1.000/1.000/1.000, classifier 1.000/0.750/0.857 (tp=3 fp=0 fn=1; 4 train positives; a first run scored 1.0/1.0 only because a feature leaked the rule label, removed after review); planted slowdown 8/8 flagged and sustained; spike flagged but not sustained; 4 other point flags (1 in `build/test`, 3 in `build/package`, where whole-second rounding makes MAD 0), 0 sustained false positives.

Earlier: Phase 6.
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
Nothing queued. Candidates: record the demo GIF; apply modes (create PR/issue/labels) once the endpoints are recorded in external-apis.md; set LLM prices and run one `--live` triage; webhook stretch (ADR-001).

(old) Phase 9 Polish per `docs/development-plan.md` §9 (includes the Streamlit metrics page). Earlier next-step text below is superseded.

(old) Phase 8: Friction Miner and Traffic Controller per `docs/development-plan.md` §8. Verify LLM prices (and set them in `repopskit.yml`) before any `--live` call.

## Open questions
- The planted pins requests 2.33.1 / pydantic 2.13.5 were not test-installed with the other planted pins (no further network used); resolution against fastapi 0.165.0 is unverified.
- `fastapi.testclient` warns httpx is deprecated in favour of `httpx2`; left as is.
- Changed-file paths for a PR need the PR files endpoint, which is not recorded (TODO(verify) before metrics use it).
- SQLAlchemy 2.0.50 / pytest 8.4.2 pins not re-verified on PyPI (ADR-010).
- ADR-009 got the demo-repo exclusion note; ADR-007 is the demo-repo ADR, move it there if preferred.
- Phase 4: the release flow still uses the plain `LLMClient`, not `AuditedLLM` (wrapper exists since Phase 7A); release apply mode needs the create-PR API verified (ADR-015).
- Phase 5: only requests/pydantic have full PyPI fixtures; other packages report 'no PyPI data'. Live `deps` path and `deps.yml` never exercised. Apply mode (create PR) not built.
- Phase 6 reviewer, not fixed: legacy `multipart` import name (pre-rename python-multipart) is not in vuln_symbols (unverified); framework-mediated use is now handled by ADR-021 (name-based, file-local); querybatch pagination not followed; two advisories on one package give two PRs.
- Phase 6: apply mode (create fix PR) not built; live OSV client and querybatch pagination (`next_page_token`) unverified; `cve report` reads a records JSON file (no detection-time store yet); two advisories on one package give two PRs. P2 is reachable but low severity, so the default `min_severity: medium` skips it in `plan`.
- Phase 6: framework-implied reachability added (`data/framework_implied.yml`, ADR-021); python-multipart only. Doc pages backing the mapping not recorded (TODO(verify)).
- Phase 7A: `input_usd_per_mtok`/`output_usd_per_mtok` are unset (TODO(verify)); real LLM calls are refused until set. `attempt_minutes: 2.0` is an assumption. Flaky eval is on synthetic data with an easy separation; `P4.rate` values in planted_problems.json differ from the generator's probabilities (ADR-022). Adding P10 to planted_problems.json changes generated commit SHAs for the real source (regression test pins a one-file source).
