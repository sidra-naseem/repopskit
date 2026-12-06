"""LLM client interface. Real clients arrive with the LLM wrapper; flows depend only on this."""

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class LLMResponse:
    text: str
    input_tokens: int
    output_tokens: int


class UsageClient(Protocol):
    """A provider client that reports token usage (needed for cost accounting)."""

    def complete_ex(self, system: str, user: str, *, max_tokens: int) -> LLMResponse: ...


class LLMClient(Protocol):
    def complete(self, system: str, user: str, *, max_tokens: int) -> str: ...
