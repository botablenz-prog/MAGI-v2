"""
magi/output/parser.py

JSONCleaner: robust JSON extraction from raw LLM output.

Attempts extraction in four layers:
  1. Direct json.loads()
  2. Extract from markdown code fence (```json ... ```)
  3. Balanced brace scan for first {...} object
  4. json-repair library (if installed)

Always returns a dict. Never raises. Never uses eval.
On total failure, returns an error sentinel dict with raw text preserved.
"""

from __future__ import annotations

import json
import re
from typing import Any


class JSONCleaner:
    # Sentinel key used to signal a failed parse while preserving raw output
    _ERROR_KEY = "__parse_error__"

    @classmethod
    def extract(cls, raw: str) -> dict[str, Any]:
        """
        Extract a valid JSON dict from raw LLM output.

        Returns a dict always. On failure, returns:
            {"__parse_error__": True, "answer": <raw>, "reasoning": None, "confidence": None}
        """
        # Layer 1: direct parse
        result = cls._try_direct(raw)
        if result is not None:
            return result

        # Layer 2: markdown code fence extraction
        result = cls._try_fence(raw)
        if result is not None:
            return result

        # Layer 3: balanced brace scan
        result = cls._try_brace_scan(raw)
        if result is not None:
            return result

        # Layer 4: json-repair (optional dependency)
        result = cls._try_json_repair(raw)
        if result is not None:
            return result

        # Total failure — return sentinel so callers can detect and flag
        return {
            cls._ERROR_KEY: True,
            "answer": raw.strip(),
            "reasoning": None,
            "confidence": None,
        }

    @staticmethod
    def is_error(parsed: dict[str, Any]) -> bool:
        """Check whether a parsed result is an error sentinel."""
        return bool(parsed.get(JSONCleaner._ERROR_KEY))

    # ------------------------------------------------------------------
    # Private layer methods
    # ------------------------------------------------------------------

    @staticmethod
    def _try_direct(raw: str) -> dict[str, Any] | None:
        try:
            result = json.loads(raw.strip())
            if isinstance(result, dict):
                return result
        except (json.JSONDecodeError, ValueError):
            pass
        return None

    @staticmethod
    def _try_fence(raw: str) -> dict[str, Any] | None:
        # Extract everything between ```json ... ``` or ``` ... ``` fences,
        # then use the brace scanner on the contents (handles large/nested JSON)
        pattern = re.compile(r"```(?:json)?\s*([\s\S]*?)\s*```")
        match = pattern.search(raw)
        if match:
            inner = match.group(1).strip()
            # Try direct parse first
            try:
                result = json.loads(inner)
                if isinstance(result, dict):
                    return result
            except (json.JSONDecodeError, ValueError):
                pass
            # Fall back to brace scan inside the fence block
            extracted = JSONCleaner._extract_first_json_object(inner)
            if extracted:
                try:
                    result = json.loads(extracted)
                    if isinstance(result, dict):
                        return result
                except (json.JSONDecodeError, ValueError):
                    pass
        return None

    @staticmethod
    def _try_brace_scan(raw: str) -> dict[str, Any] | None:
        extracted = JSONCleaner._extract_first_json_object(raw)
        if extracted:
            try:
                result = json.loads(extracted)
                if isinstance(result, dict):
                    return result
            except (json.JSONDecodeError, ValueError):
                pass
        return None

    @staticmethod
    def _try_json_repair(raw: str) -> dict[str, Any] | None:
        try:
            import json_repair  # pip install json-repair
            repaired = json_repair.repair_json(raw)
            result = json.loads(repaired)
            if isinstance(result, dict):
                return result
        except (ImportError, Exception):
            pass
        return None

    @staticmethod
    def _extract_first_json_object(text: str) -> str | None:
        """
        Scan for the first '{' and find its matching '}' using depth counting.
        Returns the substring including both braces, or None if not found.
        """
        start = text.find("{")
        if start == -1:
            return None
        depth = 0
        in_string = False
        escape_next = False
        for i, ch in enumerate(text[start:], start):
            if escape_next:
                escape_next = False
                continue
            if ch == "\\" and in_string:
                escape_next = True
                continue
            if ch == '"':
                in_string = not in_string
                continue
            if in_string:
                continue
            if ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
            if depth == 0:
                return text[start : i + 1]
        return None
