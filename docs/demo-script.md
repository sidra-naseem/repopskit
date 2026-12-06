# Demo recording script (about 3 minutes)

Record with any screen recorder; keep the terminal at 100 columns. Everything is offline.

1. `python scripts/gen_history.py --seed 42 --out out/ordertrack-history` (see its `--help` for the exact flags) and `python scripts/before_after.py` ("planted vs clean").
2. Show `out/before_after.md`: updates, advisories, reachable one, local suite time.
3. `repopskit cve scan --requirements out/ba/planted/requirements.txt --fixtures tests/fixtures/osv --source out/ba/planted`: point at `app/forms.py:15` (reachable) and the unreachable jinja2 advisory.
4. `repopskit friction scan --fixtures out/ordertrack-history/fixtures --now 2026-12-01T12:00:00+00:00` then `repopskit traffic plan ...`: stale PR #36, retry rate 0.286, duplicates 37-40.
5. `repopskit metrics ingest --history out/ordertrack-history/fixtures`, `repopskit ml flaky --fixtures out/ordertrack-history/fixtures` (it ingests `test_results.json`), then `repopskit digest --fixtures out/ordertrack-history/fixtures` and open `out/digest.md`. Use a scratch `metrics.db_path`.
6. `streamlit run src/repopskit/dashboard/app.py` and click the three pages.
7. End on `out/audit.jsonl`: every action above is dry-run and recorded.
