"""
magi/tools/websearch.py

WebSearchTool: fetch live search results and format them for injection
into agent system prompts.

Providers:
  - "duckduckgo": uses duckduckgo-search package, no API key required.
  - "tavily": uses tavily-python, requires TAVILY_API_KEY in .env.

The formatted string is injected into each agent's system prompt so all
agents reason over the same current data before answering.
"""

from __future__ import annotations

import os

from magi.output.schemas import WebSearchConfig


_SEARCH_CONTEXT_HEADER = (
    "\n\n=== Current Web Data (retrieved live for this question) ===\n"
)
_SEARCH_CONTEXT_FOOTER = (
    "\n=== End of Web Data ===\n"
    "Use the above as factual grounding where relevant. "
    "Treat it as supplementary context, not as definitive truth.\n"
)


class WebSearchTool:

    @staticmethod
    def _sanitize_field(value: str, max_len: int) -> str:
        """Strip newlines and control characters from untrusted search result fields."""
        cleaned = value.replace("\n", " ").replace("\r", " ").replace("\t", " ")
        return cleaned[:max_len]  # type: ignore[index]

    @staticmethod
    def fetch(query: str, config: WebSearchConfig) -> str:
        """
        Run a web search for query and return a formatted string ready for
        injection into an agent system prompt.

        Returns an empty string if search is disabled or fails silently.
        """
        if not config.enabled:
            return ""

        # S6: limit query length before sending to provider
        query = query.strip()[:2048]  # type: ignore[index]

        try:
            if config.provider == "tavily":
                results = WebSearchTool._search_tavily(query, config.max_results)
            else:
                results = WebSearchTool._search_duckduckgo(query, config.max_results)
        except Exception:
            # S5: never expose raw exception details into the LLM context
            return "\n\n[Web search unavailable]\n"

        if not results:
            return ""

        lines = [_SEARCH_CONTEXT_HEADER]
        for i, r in enumerate(results, 1):
            # S4: sanitize all fields from untrusted external sources
            title = WebSearchTool._sanitize_field(r.get("title", ""), 120)
            url = WebSearchTool._sanitize_field(r.get("url", ""), 500)
            snippet = WebSearchTool._sanitize_field(r.get("snippet", ""), 500)
            lines.append(f"[{i}] {title}")
            lines.append(f"    Source: {url}")
            lines.append(f"    {snippet}")
            lines.append("")
        lines.append(_SEARCH_CONTEXT_FOOTER)
        return "\n".join(lines)

    # ------------------------------------------------------------------
    # Providers
    # ------------------------------------------------------------------

    @staticmethod
    def _search_duckduckgo(query: str, max_results: int) -> list[dict]:
        from duckduckgo_search import DDGS
        results = []
        with DDGS() as ddgs:
            for r in ddgs.text(query, max_results=max_results):
                results.append({
                    "title": r.get("title", ""),
                    "url": r.get("href", ""),
                    "snippet": r.get("body", ""),
                })
        return results

    @staticmethod
    def _search_tavily(query: str, max_results: int) -> list[dict]:
        from tavily import TavilyClient
        api_key = os.getenv("TAVILY_API_KEY")
        if not api_key:
            raise RuntimeError(
                "TAVILY_API_KEY not set in .env. "
                "Either set the key or switch web_search.provider to duckduckgo."
            )
        client = TavilyClient(api_key=api_key)
        response = client.search(query, max_results=max_results)
        return [
            {
                "title": r.get("title", ""),
                "url": r.get("url", ""),
                "snippet": r.get("content", ""),
            }
            for r in response.get("results", [])
        ]
