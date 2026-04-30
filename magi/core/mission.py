"""
magi/core/mission.py

MissionExtractor: pre-flight LLM call that extracts all hard constraints from the
question before agents run. Returns a MissionSpec — the shared contract that agents
and judge both receive.

Key design decisions:
- Fast model (Gemini Flash by default), temp=0, small token budget
- Session-scoped cache keyed by question hash — no re-extraction on iterative runs
- Fails silently: always returns MissionSpec() on any error; pipeline continues unchanged
- Evidence spans: every constraint stores the exact source phrase from the question
  so hallucinated constraints are immediately visible
"""

from __future__ import annotations

import hashlib

from magi.output.parser import JSONCleaner
from magi.output.schemas import (
    Constraint,
    MissionExtractorConfig,
    MissionSpec,
)
from magi.providers.base import BaseProvider, CompletionRequest


_EXTRACTOR_SYSTEM = (
    "You are a constraint extractor. Your only job is to read a question and "
    "identify all constraints that limit the valid answer space. "
    "Distinguish HARD constraints (strict requirements) from SOFT constraints (preferences). "
    "Respond ONLY in valid JSON. Do not include any other text."
)

_EXTRACTOR_PROMPT_TEMPLATE = """\
Identify all constraints in the question below. For each constraint, quote the \
EXACT phrase from the question that contains it.

Strictness rules:
- "hard": the constraint is a firm requirement — violating it makes the answer wrong.
  Signal words: "must", "only", "within X months", "no more than $X", "required".
- "soft": the constraint is a preference — meeting it is better, but not meeting it is acceptable.
  Signal words: "ideally", "if possible", "prefer", "could be", "try to", "where feasible",
  "as much as possible", "aim for", "roughly", "approximately".

Constraint categories:
- decision_constraints: reasoning limits — time horizons, budgets, geographic scope, \
risk limits, asset class restrictions
- output_requirements: required output sections or format — e.g. "choose one primary \
recommendation", "give the strongest genuine minority view", "state the biggest \
uncertainty", "end with a practical implementation plan"

Question:
[USER QUESTION]
{question}
[/USER QUESTION]

Respond ONLY in valid JSON using this exact schema:
{{
  "time_horizon": "<value>" or null,
  "budget_constraint": "<value>" or null,
  "risk_constraint": "<value>" or null,
  "scope_constraint": "<value>" or null,
  "decision_constraints": [
    {{"type": "time_horizon", "value": "3 months", "strictness": "hard", "evidence": "over the next 3 months"}},
    {{"type": "diversification", "value": "ideally diversified", "strictness": "soft", "evidence": "ideally diversified across sectors"}}
  ],
  "output_requirements": [
    {{"type": "output", "value": "primary recommendation", "strictness": "hard", "evidence": "Choose one primary recommendation"}},
    {{"type": "output", "value": "minority view", "strictness": "hard", "evidence": "give the strongest genuine minority view"}}
  ],
  "other_constraints": [],
  "constraints_summary": "one-line human-readable summary of all constraints"
}}
"""


class MissionExtractor:
    """
    Extracts hard constraints from a question via a single cheap LLM call.
    Results are cached in memory for the session — same question costs one call.
    """

    _cache: dict[str, MissionSpec] = {}

    def __init__(self, config: MissionExtractorConfig, provider: BaseProvider) -> None:
        self.config = config
        self.provider = provider

    def extract(self, question: str) -> MissionSpec:
        """
        Extract constraints from the question. Returns MissionSpec.
        On any failure, returns empty MissionSpec() — pipeline continues unchanged.
        """
        key = hashlib.md5(question.encode()).hexdigest()
        if key in self._cache:
            return self._cache[key]

        try:
            result = self._call(question)
        except Exception:
            result = MissionSpec()

        self._cache[key] = result
        return result

    @staticmethod
    def _sanitize_question(question: str) -> str:
        """Strip format-string metacharacters and limit length."""
        sanitized = question.replace("{", "{{").replace("}", "}}").strip()
        return sanitized[:4096]  # type: ignore[index]

    def _call(self, question: str) -> MissionSpec:
        prompt = _EXTRACTOR_PROMPT_TEMPLATE.format(question=self._sanitize_question(question))

        request = CompletionRequest(
            messages=[
                {"role": "system", "content": _EXTRACTOR_SYSTEM},
                {"role": "user", "content": prompt},
            ],
            model=self.config.model,
            temperature=self.config.temperature,
            max_tokens=self.config.max_output_tokens,
        )

        completion = self.provider.complete(request)
        parsed = JSONCleaner.extract(completion.content)

        if JSONCleaner.is_error(parsed):
            return MissionSpec()

        return self._parse_spec(parsed)

    @staticmethod
    def _parse_spec(data: dict) -> MissionSpec:
        def _coerce_constraints(raw_list: list | None) -> list[Constraint]:
            if not isinstance(raw_list, list):
                return []
            result = []
            for item in raw_list:
                if not isinstance(item, dict):
                    continue
                try:
                    result.append(Constraint(
                        type=str(item.get("type", "other")),
                        value=str(item.get("value", "")),
                        strictness=str(item.get("strictness", "hard")),
                        evidence=item.get("evidence"),
                    ))
                except Exception:
                    continue
            return result

        return MissionSpec(
            time_horizon=data.get("time_horizon"),
            budget_constraint=data.get("budget_constraint"),
            risk_constraint=data.get("risk_constraint"),
            scope_constraint=data.get("scope_constraint"),
            decision_constraints=_coerce_constraints(data.get("decision_constraints")),
            output_requirements=_coerce_constraints(data.get("output_requirements")),
            other_constraints=_coerce_constraints(data.get("other_constraints")),
            constraints_summary=str(data.get("constraints_summary", "")),
        )
