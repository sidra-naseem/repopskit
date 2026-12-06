from sqlalchemy import func, select

from repopskit.store import TestResultIn, ingest_test_results, open_session
from repopskit.store.db import TestResultRow


def rows() -> list[TestResultIn]:
    return [
        TestResultIn(run_id=1, run_attempt=1, test_id="t::a", outcome="failed", duration_s=0.1),
        TestResultIn(run_id=1, run_attempt=2, test_id="t::a", outcome="passed", duration_s=0.2),
    ]


def test_ingest_test_results_is_idempotent() -> None:
    s = open_session(":memory:")
    assert ingest_test_results(s, rows()) == 2
    assert ingest_test_results(s, rows()) == 0
    assert s.scalar(select(func.count()).select_from(TestResultRow)) == 2


def test_ingest_updates_outcome_of_an_existing_attempt() -> None:
    s = open_session(":memory:")
    ingest_test_results(s, rows())
    changed = [rows()[0].model_copy(update={"outcome": "passed"})]
    assert ingest_test_results(s, changed) == 0
    first = s.scalar(select(TestResultRow).where(TestResultRow.run_attempt == 1))
    assert first is not None and first.outcome == "passed"
