"""LLM client interface. Real clients arrive with the LLM wrapper; flows depend only on this."""

from typing import Protocol


class LLMClient(Protocol):
    def complete(self, system: str, user: str, *, max_tokens: int) -> str: ...
