# Triage log fixtures

Hand-written, synthetic CI log excerpts (no network capture, no real repository or secrets), created 2026-12-04 to
test `repopskit.ml.triage`. Each file has one ground-truth category in `labels.json`. Two logs
(`conflict_dep_and_test`, `opaque_exit1`) defeat the rules (measured), so the LLM fallback path is exercised. `conflict_timeout_in_test` has timeout wording inside a test failure and is decided as test_failure by the rules.
The labels reflect the author's judgement of the dominant cause, so they are not independent ground truth.
