from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from pydantic import BaseModel
from sqlalchemy import func, select

from repopskit.clock import FixedClock
from repopskit.config import LLMSettings
from repopskit.errors import LLMError
from repopskit.llm.fake import FakeLLM
from repopskit.llm.wrapper import AuditedLLM, cache_key
from repopskit.store.db import LlmCacheRow, LlmCallRow, open_session

NOW = datetime(2026, 12, 4, 12, tzinfo=UTC)


class Verdict(BaseModel):
    label: str


UNKNOWN = Verdict(label="unknown")


def settings(**kw: Any) -> LLMSettings:
    base: dict[str, Any] = {
        "model": "m1",
        "input_usd_per_mtok": 1000.0,
        "output_usd_per_mtok": 2000.0,
        "monthly_budget_usd": 1.0,
    }
    return LLMSettings(**{**base, **kw})


def make(fake: FakeLLM, **kw: Any) -> tuple[AuditedLLM, Any, FixedClock]:
    s = open_session(":memory:")
    clock = FixedClock(NOW)
    return AuditedLLM(fake, s, clock, settings(**kw)), s, clock


def calls(s: Any) -> list[LlmCallRow]:
    return list(s.scalars(select(LlmCallRow).order_by(LlmCallRow.id)))


def test_cache_key_is_sha256_of_model_system_user() -> None:
    assert cache_key("m", "s", "u") == cache_key("m", "s", "u")
    assert len(cache_key("m", "s", "u")) == 64
    assert cache_key("m", "s", "u") != cache_key("m2", "s", "u")
    assert cache_key("m", "ab", "c") != cache_key("m", "a", "bc")


def test_second_identical_call_is_served_from_cache() -> None:
    fake = FakeLLM(["hello"])
    llm, s, _ = make(fake)
    assert llm.complete("sys", "usr", max_tokens=10) == "hello"
    assert llm.complete("sys", "usr", max_tokens=10) == "hello"
    assert len(fake.calls) == 1
    rows = calls(s)
    assert [r.cached for r in rows] == [False, True]
    assert rows[1].cost_usd == 0.0


def test_every_call_is_recorded_with_cost_from_config_prices() -> None:
    fake = FakeLLM(["x" * 40])  # fake tokens: len // 4
    llm, s, _ = make(fake)
    llm.complete("s" * 8, "u" * 4, max_tokens=10, purpose="t")
    row = calls(s)[0]
    assert (row.model, row.purpose, row.status) == ("m1", "t", "ok")
    assert (row.input_tokens, row.output_tokens) == (3, 10)
    assert row.cost_usd == pytest.approx(3 * 1000 / 1e6 + 10 * 2000 / 1e6)


def test_budget_cap_blocks_the_next_call_and_is_recorded() -> None:
    fake = FakeLLM(["a" * 4000, "b"])
    llm, s, _ = make(fake, monthly_budget_usd=0.5)
    llm.complete("s", "one", max_tokens=5000)
    with pytest.raises(LLMError, match="budget"):
        llm.complete("s", "two", max_tokens=5)
    assert len(fake.calls) == 1
    assert calls(s)[-1].status == "budget_exceeded"


def test_budget_resets_in_a_new_month() -> None:
    fake = FakeLLM(["a" * 4000, "b"])
    llm, _, clock = make(fake, monthly_budget_usd=0.5)
    llm.complete("s", "one", max_tokens=5000)
    clock.advance(timedelta(days=31))
    assert llm.complete("s", "two", max_tokens=5) == "b"


def test_missing_prices_fail_closed_without_calling_the_model() -> None:
    fake = FakeLLM(["x"])
    llm, _, _ = make(fake, input_usd_per_mtok=None)
    with pytest.raises(LLMError, match="prices"):
        llm.complete("s", "u", max_tokens=5)
    assert fake.calls == []


def test_disabled_llm_raises_for_text_and_falls_back_for_json() -> None:
    llm, _, _ = make(FakeLLM(["x"]), enabled=False)
    with pytest.raises(LLMError):
        llm.complete("s", "u", max_tokens=5)
    assert llm.complete_json("s", "u", Verdict, UNKNOWN, max_tokens=5) == UNKNOWN


def test_provider_error_is_recorded_and_reraised() -> None:
    llm, s, _ = make(FakeLLM(error=True))
    with pytest.raises(LLMError):
        llm.complete("s", "u", max_tokens=5)
    assert calls(s)[0].status == "error"


def test_json_valid_response_is_parsed_and_cached() -> None:
    fake = FakeLLM(['{"label": "flaky"}'])
    llm, s, _ = make(fake)
    assert llm.complete_json("s", "u", Verdict, UNKNOWN, max_tokens=20) == Verdict(label="flaky")
    assert llm.complete_json("s", "u", Verdict, UNKNOWN, max_tokens=20) == Verdict(label="flaky")
    assert len(fake.calls) == 1
    assert s.scalar(select(func.count()).select_from(LlmCacheRow)) == 1


def test_invalid_json_retries_once_then_succeeds() -> None:
    fake = FakeLLM(["not json", '{"label": "ok"}'])
    llm, s, _ = make(fake)
    assert llm.complete_json("s", "u", Verdict, UNKNOWN, max_tokens=20) == Verdict(label="ok")
    assert len(fake.calls) == 2
    assert [r.status for r in calls(s)] == ["invalid_json", "ok"]


def test_invalid_json_twice_falls_back_to_unknown_and_is_not_cached() -> None:
    fake = FakeLLM(["nope", '{"wrong": 1}'])
    llm, s, _ = make(fake)
    assert llm.complete_json("s", "u", Verdict, UNKNOWN, max_tokens=20) == UNKNOWN
    assert len(fake.calls) == 2
    assert s.scalar(select(func.count()).select_from(LlmCacheRow)) == 0


def test_prompt_content_is_passed_through_unchanged() -> None:
    fake = FakeLLM(["ok"])
    llm, _, _ = make(fake)
    llm.complete("SYSTEM", "<data>x</data>", max_tokens=7)
    assert (fake.calls[0].system, fake.calls[0].user, fake.calls[0].max_tokens) == (
        "SYSTEM",
        "<data>x</data>",
        7,
    )


def test_retry_that_hits_a_provider_error_falls_back_instead_of_raising() -> None:
    class Flaky(FakeLLM):
        def complete(self, system: str, user: str, *, max_tokens: int) -> str:
            if self.calls:
                self.calls.append(self.calls[0])
                raise LLMError("down")
            return super().complete(system, user, max_tokens=max_tokens)

    llm, _, _ = make(Flaky(["not json"]))
    assert llm.complete_json("s", "u", Verdict, UNKNOWN, max_tokens=5) == UNKNOWN


def test_unvalidated_cached_text_is_overwritten_by_a_valid_json_answer() -> None:
    fake = FakeLLM(["plain words", '{"label": "ok"}'])
    llm, _, _ = make(fake)
    llm.complete("s", "u", max_tokens=5)
    assert llm.complete_json("s", "u", Verdict, UNKNOWN, max_tokens=5) == Verdict(label="ok")
    assert llm.complete_json("s", "u", Verdict, UNKNOWN, max_tokens=5) == Verdict(label="ok")
    assert len(fake.calls) == 2


def test_non_llm_client_exceptions_are_audited_and_wrapped() -> None:
    class Boom:
        def complete_ex(self, system: str, user: str, *, max_tokens: int) -> Any:
            raise RuntimeError("secret detail")

    s = open_session(":memory:")
    llm = AuditedLLM(Boom(), s, FixedClock(NOW), settings())
    with pytest.raises(LLMError, match="RuntimeError") as exc:
        llm.complete("s", "u", max_tokens=5)
    assert "secret detail" not in str(exc.value)
    assert calls(s)[0].status == "error"
