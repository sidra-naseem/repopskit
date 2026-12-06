# Weekly digest, week ending 2026-12-01

> data is synthetic

## Delivery and CI metrics

Window: last 7 days.

**DORA**
- deployment frequency: 2.0 per week
- lead time: 30.5 h
- change failure rate: 25.0%
- time to restore: n/a

**Pull requests**
- opened: 12, merged: 10, stale open: 1
- median time to first review: 4.0 h
- median cycle time: 20.0 h
- bot share: 10.0%

**CI**
- runs: 35, success rate: 100.0%, retry rate: 28.6%
- median queue: 0 s
- median job duration: install 68 s, test 55 s

## Flaky tests

| test | P(flaky) | rule | failed attempts | wasted min (upper bound) |
|---|---|---|---|---|
| tests/test_a.py::test_x | 0.910 | yes | 5 | 8.0 |

## Friction findings

- **high** `stale_pr` PR #36 open 6.1 days without a review (age_hours=147.0, reviews=0; ids: 36)
