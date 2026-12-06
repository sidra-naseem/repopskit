from types import SimpleNamespace
from typing import Any

import pytest

from repopskit.errors import LLMError
from repopskit.llm.anthropic_client import AnthropicClient


class StubSdk:
    def __init__(self) -> None:
        self.kwargs: dict[str, Any] = {}
        self.messages = SimpleNamespace(create=self._create)

    def _create(self, **kwargs: Any) -> Any:
        self.kwargs = kwargs
        return SimpleNamespace(
            content=[SimpleNamespace(type="text", text="hi")],
            usage=SimpleNamespace(input_tokens=11, output_tokens=3),
        )


def test_client_maps_request_and_usage_without_network() -> None:
    sdk = StubSdk()
    res = AnthropicClient("model-x", sdk_client=sdk).complete_ex("sys", "usr", max_tokens=9)
    assert (res.text, res.input_tokens, res.output_tokens) == ("hi", 11, 3)
    assert sdk.kwargs == {
        "model": "model-x",
        "max_tokens": 9,
        "system": "sys",
        "messages": [{"role": "user", "content": "usr"}],
    }


def test_missing_api_key_is_a_typed_error(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    with pytest.raises(LLMError, match="ANTHROPIC_API_KEY"):
        AnthropicClient("m")
