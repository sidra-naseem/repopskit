"""Anthropic SDK client behind the UsageClient interface. Never constructed in tests or CI."""

from __future__ import annotations

import os
from typing import Any

from repopskit.errors import LLMError
from repopskit.llm.client import LLMResponse


class AnthropicClient:
    """Thin adapter. Key comes from ANTHROPIC_API_KEY only; errors never echo headers."""

    def __init__(self, model: str, *, sdk_client: Any | None = None) -> None:
        self._model = model
        if sdk_client is not None:  # tests inject a stub; no network
            self._sdk = sdk_client
            return
        key = os.environ.get("ANTHROPIC_API_KEY")
        if not key:
            raise LLMError("ANTHROPIC_API_KEY is not set")
        import anthropic

        self._sdk = anthropic.Anthropic(api_key=key)

    def complete_ex(self, system: str, user: str, *, max_tokens: int) -> LLMResponse:
        try:
            msg = self._sdk.messages.create(
                model=self._model,
                max_tokens=max_tokens,
                system=system,
                messages=[{"role": "user", "content": user}],
            )
        except Exception as e:  # SDK raises its own hierarchy; surface only the type name
            raise LLMError(f"anthropic call failed: {type(e).__name__}") from e
        text = "".join(b.text for b in msg.content if getattr(b, "type", "") == "text")
        return LLMResponse(text, int(msg.usage.input_tokens), int(msg.usage.output_tokens))
