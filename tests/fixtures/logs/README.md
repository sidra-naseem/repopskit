# Labelled CI failure logs

`labelled.json`: `dev_ids` / `test_ids` (split by id) and `logs` (id, label, source, ambiguous, note, log).
Captured 2026-12-06. Labels: infra, flaky, real_bug, dependency, unknown.

- **source "real"**: pytest output captured by running the tests of a *planted* copy of OrderTrack
  (made with `scripts/plant_problems.py --target out/<copy>`, pytest 8.4.2, Windows, Python 3.12).
  Flaky logs: `tests/test_regressions.py` run repeatedly; three of the four planted flaky tests
  failed in those runs. `test_orders_start_empty` never failed there (it needs shared state across
  a random test order, and `pytest-randomly` was not installed: no network), so it has no real log.
  real_bug logs: the state machine in the copy was edited to break a transition and the tests were run.
  The flaky label is the planted ground truth (P4), not something the log proves on its own.
- **source "synthetic"**: hand-written snippets (infra, dependency, some bugs/flaky/unknown). They are
  NOT GitHub run logs and not claimed to match any real log format.
- `ambiguous: true` marks logs with more than one plausible cause.
- Rules in `data/triage_rules.yml` were written from the dev split only. The test split was scored
  once (`repopskit ml eval`, report in `out/eval.md`).
- Caveat: real dev and test logs come from the same three flaky tests, so the real test logs are
  near-duplicates of the dev ones; the real-log accuracy is optimistic.
