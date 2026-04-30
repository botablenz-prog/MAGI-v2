"""
magi/providers/openrouter.py

OpenRouter provider implementation.

OpenRouter exposes an OpenAI-compatible API endpoint. This client uses httpx
for HTTP, which supports both sync (default) and async usage.

Required env vars:
    OPENROUTER_API_KEY  — your OpenRouter API key (sk-or-v1-...)

Optional env vars:
    OPENROUTER_SITE_URL  — your site URL (for OpenRouter rankings/dashboard)
    OPENROUTER_APP_NAME  — app name shown in OpenRouter dashboard
"""

from __future__ import annotations

import os

import httpx

from magi.providers.base import (
    BaseProvider,
    CompletionRequest,
    CompletionResponse,
    ProviderError,
    ProviderTimeoutError,
)


class OpenRouterProvider(BaseProvider):
    BASE_URL = "https://openrouter.ai/api/v1/chat/completions"
    MODELS_URL = "https://openrouter.ai/api/v1/models"
    DEFAULT_TIMEOUT = 90.0  # seconds

    def __init__(
        self,
        api_key: str,
        site_url: str = "",
        app_name: str = "MAGI",
        timeout: float = DEFAULT_TIMEOUT,
    ):
        self._api_key = api_key
        self._headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        }
        # OpenRouter uses these headers for their analytics / rate-limiting tier
        if site_url:
            self._headers["HTTP-Referer"] = site_url
        if app_name:
            self._headers["X-Title"] = app_name

        # Single sync client reused across all calls in one run
        self._client = httpx.Client(timeout=timeout)

    # ------------------------------------------------------------------
    # Public interface
    # ------------------------------------------------------------------

    def complete(self, request: CompletionRequest) -> CompletionResponse:
        """
        Synchronous completion. Default for MVP orchestration.
        Raises ProviderError on non-200. Raises ProviderTimeoutError on timeout.
        """
        payload = {
            "model": request.model,
            "messages": request.messages,
            "temperature": request.temperature,
            "max_tokens": request.max_tokens,
        }
        try:
            response = self._client.post(
                self.BASE_URL, headers=self._headers, json=payload
            )
        except httpx.TimeoutException as exc:
            raise ProviderTimeoutError(
                f"Request timed out for model {request.model}"
            ) from exc
        except httpx.RequestError as exc:
            raise ProviderError(0, str(exc)) from exc

        if response.status_code != 200:
            raise ProviderError(response.status_code, response.text)

        return self._parse_response(response.json(), request.model)

    def is_available(self) -> bool:
        return bool(self._api_key)

    def close(self) -> None:
        self._client.close()

    def fetch_available_models(self) -> list[str]:
        """Return all model IDs currently listed on OpenRouter. Empty list on failure."""
        try:
            response = self._client.get(
                self.MODELS_URL, headers=self._headers, timeout=10.0
            )
            if response.status_code == 200:
                return [m["id"] for m in response.json().get("data", [])]
        except Exception:
            pass
        return []

    def validate_models(self, model_ids: list[str]) -> dict[str, list[str]] | None:
        """
        Check which model IDs are not listed on OpenRouter.
        Returns {missing_model: [close_match, ...]} for any that are absent.
        Returns None if OpenRouter could not be reached (network or auth issue).
        """
        import difflib
        available = self.fetch_available_models()
        if not available:
            return None
        available_set = set(available)
        result: dict[str, list[str]] = {}
        for model_id in model_ids:
            if model_id not in available_set:
                suggestions = difflib.get_close_matches(model_id, available, n=3, cutoff=0.6)
                result[model_id] = suggestions
        return result

    # ------------------------------------------------------------------
    # Class-level constructor from environment variables
    # ------------------------------------------------------------------

    @classmethod
    def from_env(cls) -> "OpenRouterProvider":
        """
        Build an OpenRouterProvider from environment variables.
        Raises ValueError if OPENROUTER_API_KEY is not set.
        """
        api_key = os.getenv("OPENROUTER_API_KEY", "")
        if not api_key:
            raise ValueError(
                "OPENROUTER_API_KEY environment variable is not set. "
                "Copy .env.example to .env and add your key."
            )
        return cls(
            api_key=api_key,
            site_url=os.getenv("OPENROUTER_SITE_URL", ""),
            app_name=os.getenv("OPENROUTER_APP_NAME", "MAGI"),
        )

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _parse_response(data: dict, fallback_model: str) -> CompletionResponse:
        choices = data.get("choices", [])
        if not choices:
            raise ProviderError(200, "Response contained no choices")

        choice = choices[0]
        content = choice.get("message", {}).get("content", "")
        finish_reason = choice.get("finish_reason", "unknown")
        # OpenRouter may report the actual routed model variant
        model = data.get("model", fallback_model)
        usage = data.get("usage", {})

        return CompletionResponse(
            content=content,
            model=model,
            finish_reason=finish_reason,
            usage=usage,
        )
