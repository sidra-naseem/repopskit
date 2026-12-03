---
paths:
  - "tests/**/*.py"
  - "examples/ordertrack/tests/**/*.py"
---
# Testing rules
- Test names state behaviour: `test_bump_is_major_for_breaking_footer`.
- Table-driven with `pytest.mark.parametrize` for parsers/scorers.
- No network, no real clock, no unseeded randomness, no real LLM. Use fixtures, `FixedClock`, `FakeLLM`, respx.
- Each test asserts one behaviour. Use in-memory SQLite (`sqlite://`) for DB tests.
- Fixtures go in `tests/fixtures/<area>/` with a `README.md` giving source and capture date.
- Never weaken or delete a test to get green. If a test is wrong, say why in the commit message.
- Exception: OrderTrack's planted flaky tests are intentional; they are created only by `scripts/plant_problems.py`, not committed in the clean app.
