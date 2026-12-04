"""Deterministic LLM stand-in for tests: replays canned responses and records calls."""

from dataclasses import dataclass

from repopskit.errors import LLMError


@dataclass(frozen=True)
class FakeCall:
    system: str
    user: str
    max_tokens: int


class FakeLLM:
    def __init__(self, responses: list[str] | None = None, *, error: bool = False) -> None:
        self._responses = list(responses or [])
        self._error = error
        self.calls: list[FakeCall] = []

    def complete(self, system: str, user: str, *, max_tokens: int) -> str:
        self.calls.append(FakeCall(system, user, max_tokens))
        if self._error:
            raise LLMError("fake llm failure")
        return self._responses.pop(0) if self._responses else ""
