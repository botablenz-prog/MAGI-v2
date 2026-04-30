"""
magi/providers/base.py

Abstract provider interface. All LLM providers implement BaseProvider.
Agents only interact with this interface — never with provider internals.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field


@dataclass
class CompletionRequest:
    messages: list[dict]   # [{"role": "system", "content": "..."}, {"role": "user", "content": "..."}]
    model: str
    temperature: float
    max_tokens: int


@dataclass
class CompletionResponse:
    content: str
    model: str
    finish_reason: str
    usage: dict = field(default_factory=dict)  # prompt_tokens, completion_tokens, total_tokens


class ProviderError(Exception):
    """Raised when the provider returns a non-200 response."""
    def __init__(self, status_code: int, body: str):
        self.status_code = status_code
        self.body = body
        super().__init__(f"Provider error {status_code}: {body[:200]}")


class ProviderTimeoutError(Exception):
    """Raised when the provider request times out."""
    pass


class BaseProvider(ABC):

    @abstractmethod
    def complete(self, request: CompletionRequest) -> CompletionResponse:
        """Send a synchronous chat completion request and return the response."""
        ...

    @abstractmethod
    def is_available(self) -> bool:
        """Return True if this provider is configured and ready (e.g., API key present)."""
        ...

    def close(self) -> None:
        """Release any held resources (e.g., HTTP client). Override if needed."""
        pass
