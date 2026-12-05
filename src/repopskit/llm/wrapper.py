"""Audited LLM wrapper: cache, monthly budget cap, `llm_calls` record, validated JSON output."""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from typing import TypeVar

from pydantic import BaseModel, ValidationError
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from repopskit.clock import Clock
from repopskit.config import LLMSettings
from repopskit.errors import LLMError
from repopskit.llm.client import LLMResponse, UsageClient
from repopskit.store.db import LlmCacheRow, LlmCallRow

T = TypeVar("T", bound=BaseModel)


def cache_key(model: str, system: str, user: str) -> str:
    """sha256 over (model, system, user); JSON framing keeps the three fields unambiguous."""
    return hashlib.sha256(json.dumps([model, system, user]).encode()).hexdigest()


class AuditedLLM:
    """Every call is cached by key, capped by `llm.monthly_budget_usd`, and recorded.

    Costs use `llm.input_usd_per_mtok` / `output_usd_per_mtok` (USD per million tokens) from
    config; with prices unset a real call is refused. The budget is checked before a call, so one
    call can overshoot the cap by its own cost.
    """

    def __init__(
        self, client: UsageClient, session: Session, clock: Clock, settings: LLMSettings
    ) -> None:
        self._client = client
        self._s = session
        self._clock = clock
        self._cfg = settings

    def complete(
        self, system: str, user: str, *, max_tokens: int | None = None, purpose: str = ""
    ) -> str:
        text, key, _ = self._call(system, user, max_tokens, purpose, read_cache=True)
        self._store(key, text)
        return text  # plain text is cached unvalidated; complete_json overwrites a bad entry

    def complete_json(
        self,
        system: str,
        user: str,
        model_cls: type[T],
        fallback: T,
        *,
        max_tokens: int | None = None,
        purpose: str = "",
    ) -> T:
        """Validated JSON; one retry on invalid output, then `fallback` (the 'unknown' value)."""
        if not self._cfg.enabled:
            return fallback
        for attempt in (0, 1):
            try:
                text, key, row = self._call(
                    system, user, max_tokens, purpose, read_cache=attempt == 0
                )
            except LLMError:
                if attempt == 0:
                    raise
                return fallback  # the retry hit the budget or a provider error
            try:
                value = model_cls.model_validate(json.loads(text))
            except (json.JSONDecodeError, ValidationError):
                row.status = "invalid_json"
                self._s.commit()
                continue
            self._store(key, text)
            return value
        return fallback

    def _call(
        self, system: str, user: str, max_tokens: int | None, purpose: str, *, read_cache: bool
    ) -> tuple[str, str, LlmCallRow]:
        key = cache_key(self._cfg.model, system, user)
        if not self._cfg.enabled:
            raise LLMError("llm is disabled (llm.enabled: false)")
        cached = self._s.get(LlmCacheRow, key) if read_cache else None
        if cached is not None:
            return cached.response, key, self._record(key, purpose, cached=True)
        if self._spent_this_month() >= self._cfg.monthly_budget_usd:
            self._record(key, purpose, status="budget_exceeded")
            raise LLMError(f"monthly llm budget of {self._cfg.monthly_budget_usd} USD reached")
        in_price, out_price = self._cfg.input_usd_per_mtok, self._cfg.output_usd_per_mtok
        if in_price is None or out_price is None:
            self._record(key, purpose, status="error")
            raise LLMError("llm prices not configured (llm.input_usd_per_mtok/output_usd_per_mtok)")
        try:
            res: LLMResponse = self._client.complete_ex(
                system, user, max_tokens=max_tokens or self._cfg.max_tokens
            )
        except Exception as e:  # any client failure is audited, then surfaced as LLMError
            self._record(key, purpose, status="error")
            if isinstance(e, LLMError):
                raise
            raise LLMError(f"llm client failed: {type(e).__name__}") from e
        cost = (res.input_tokens * in_price + res.output_tokens * out_price) / 1e6
        row = self._record(
            key,
            purpose,
            input_tokens=res.input_tokens,
            output_tokens=res.output_tokens,
            cost_usd=cost,
        )
        return res.text, key, row

    def _record(
        self,
        key: str,
        purpose: str,
        *,
        cached: bool = False,
        input_tokens: int = 0,
        output_tokens: int = 0,
        cost_usd: float = 0.0,
        status: str = "ok",
    ) -> LlmCallRow:
        row = LlmCallRow(
            created_at=self._now(),
            model=self._cfg.model,
            purpose=purpose,
            key=key,
            cached=cached,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            cost_usd=cost_usd,
            status=status,
        )
        self._s.add(row)
        self._s.commit()
        return row

    def _store(self, key: str, text: str) -> None:
        row = self._s.get(LlmCacheRow, key)
        if row is None:
            self._s.add(LlmCacheRow(key=key, response=text, created_at=self._now()))
        else:
            row.response = text
        self._s.commit()

    def _now(self) -> datetime:
        return self._clock.now().astimezone(UTC).replace(tzinfo=None)

    def _spent_this_month(self) -> float:
        start = self._now().replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        total = self._s.scalar(
            select(func.coalesce(func.sum(LlmCallRow.cost_usd), 0.0)).where(
                LlmCallRow.created_at >= start
            )
        )
        return float(total or 0.0)
