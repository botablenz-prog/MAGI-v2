"""
magi/core/judge.py

JudgeEngine: use a dedicated judge model to synthesize a final answer
from all agent responses.

When a MissionSpec is provided (constraints extracted from the question), the judge:
1. Receives a SCORECARD block listing all hard constraints with evidence
2. Scores each agent per-constraint → ConstraintScore[] (Pass/Partial/Fail)
3. Applies Conviction Tax: conviction_weight = compliance_score × (confidence²)
4. Selects the final answer based on conviction_weight, not strategic elegance

When no MissionSpec is provided, behavior is identical to the original judge.

Returns (final_answer, decision_method_string, raw_grid_or_None).
"""

from __future__ import annotations

from magi.output.parser import JSONCleaner
from magi.output.schemas import AgentResponse, JudgeConfig, MissionSpec
from magi.providers.base import CompletionRequest, BaseProvider


class JudgeEngine:

    def __init__(self, judge_config: JudgeConfig, provider: BaseProvider) -> None:
        self.config = judge_config
        self.provider = provider

    def evaluate(
        self,
        question: str,
        responses: list[AgentResponse],
        mission_spec: MissionSpec | None = None,
    ) -> tuple[str, str, list[dict] | None]:
        """
        Synthesize a final answer using the judge model.

        Args:
            question: The original question (not enriched).
            responses: All agent responses from the final debate round.
            mission_spec: Extracted constraints (optional). When provided, the judge
                          uses the Conviction Tax to weight agents and produces a
                          synthesis_grid with per-constraint compliance scores.

        Returns:
            (final_answer, decision_method, raw_grid_or_None) tuple.
            raw_grid is a list of dicts matching SynthesisGridRow fields, or None.
        """
        has_spec = mission_spec is not None and bool(mission_spec.constraints_summary)
        prompt = self._build_judge_prompt(question, responses, mission_spec if has_spec else None)

        request = CompletionRequest(
            messages=[
                {"role": "system", "content": self.config.persona},
                {"role": "user", "content": prompt},
            ],
            model=self.config.model,
            temperature=self.config.temperature,
            max_tokens=self.config.max_output_tokens,
        )

        completion = self.provider.complete(request)
        parsed = JSONCleaner.extract(completion.content)

        verdict = parsed.get(
            "final_answer",
            parsed.get("answer", completion.content.strip()),
        )
        # Some models return final_answer as a structured dict instead of a string.
        # Flatten it into readable text: primary_recommendation first, then remaining fields.
        if isinstance(verdict, dict):
            parts = []
            primary = verdict.get("primary_recommendation") or verdict.get("recommendation")
            if primary:
                parts.append(str(primary))
            for k, v in verdict.items():
                if k in ("primary_recommendation", "recommendation"):
                    continue
                label = k.replace("_", " ").capitalize()
                parts.append(f"\n**{label}:** {v}")
            verdict = "\n".join(parts) if parts else str(verdict)

        reasoning = parsed.get("synthesis_reasoning", "")
        final_answer = f"{verdict}\n\n{reasoning}".strip() if reasoning else verdict

        raw_grid = parsed.get("synthesis_grid") if has_spec else None
        if raw_grid is not None and not isinstance(raw_grid, list):
            raw_grid = None

        method = f"judge:{self.config.model}"
        return final_answer, method, raw_grid

    # ------------------------------------------------------------------
    # Private
    # ------------------------------------------------------------------

    @staticmethod
    def _build_agent_summaries(responses: list[AgentResponse]) -> str:
        parts = []
        for r in responses:
            effective_conf = r.revised_confidence if r.revised_confidence is not None else r.confidence
            conf_str = f"{effective_conf:.2f}" if effective_conf is not None else "unknown"
            stability_note = (
                f" (conviction-adjusted from {r.confidence:.2f};"
                " answer shifted substantially across debate rounds)"
                if r.revised_confidence is not None else ""
            )
            parts.append(
                f"Agent: {r.agent_name} ({r.role}, model: {r.model})\n"
                f"Answer: {r.answer}\n"
                f"Reasoning: {r.reasoning or '(none provided)'}\n"
                f"Confidence: {conf_str}{stability_note}"
            )
        return "\n\n".join(parts)

    @staticmethod
    def _build_scorecard_block(spec: MissionSpec) -> str:
        lines = [
            "SCORECARD — constraints extracted from the question.",
            "HARD constraints are strict requirements. Score 0 if ignored, 10 if fully satisfied.",
            "SOFT constraints are preferences (optional/ideally/if possible). Score 0–10 but",
            "they do NOT penalize if unmet — only contribute a small bonus when met.",
            "An answer correct for a multi-year thesis but wrong for the stated time horizon",
            "must score low on that constraint, regardless of strategic elegance.",
            "",
            "TIMING RULE: For the time_horizon constraint — score ≤ 3/10 if the agent's primary",
            "recommendation is a slow-moving structural trend whose mechanism does not materially",
            "manifest within the stated window, even if the agent mentioned the timeframe in passing.",
            "Ask: could an observer confirm or refute this prediction within the stated window?",
            "If the constraint operates on a multi-year cycle by its nature, score it low",
            "regardless of strategic validity.",
            "",
        ]
        if spec.decision_constraints:
            lines.append("Decision constraints:")
            for c in spec.decision_constraints:
                ev = f'  [evidence: "{c.evidence}"]' if c.evidence else ""
                tag = "[HARD]" if c.strictness == "hard" else "[SOFT]"
                lines.append(f"  • {tag} [{c.type}] {c.value}{ev}")
        if spec.output_requirements:
            lines.append("Output requirements:")
            for c in spec.output_requirements:
                ev = f'  [evidence: "{c.evidence}"]' if c.evidence else ""
                tag = "[HARD]" if c.strictness == "hard" else "[SOFT]"
                lines.append(f"  • {tag} {c.value}{ev}")
        if spec.other_constraints:
            lines.append("Other constraints:")
            for c in spec.other_constraints:
                tag = "[HARD]" if c.strictness == "hard" else "[SOFT]"
                lines.append(f"  • {tag} {c.value}")
        return "\n".join(lines)

    @staticmethod
    def _build_conviction_tax_instruction() -> str:
        return (
            "CONVICTION TAX — for each agent, compute overall_compliance_score and conviction_weight:\n"
            "  1. Score each constraint 0–10 (integer). 0 = totally ignored, 10 = fully satisfied.\n"
            "  2. For HARD constraints: overall_compliance_score = mean(hard_scores) / 10.0\n"
            "     (If no hard constraints, overall_compliance_score = 1.0)\n"
            "  3. SOFT constraints: each soft constraint with score >= 5 adds +0.05 bonus.\n"
            "     overall_compliance_score = min(1.0, hard_compliance + soft_bonus)\n"
            "  4. timing_multiplier from the agent's timing_fit:\n"
            '     "Strong"→1.0, "Moderate"→0.85, "Weak"→0.5, "Mismatched"→0.0\n'
            "  5. conviction_weight = overall_compliance_score × (agent_confidence²) × timing_multiplier\n"
            "This penalizes agents that ignored hard constraints but rewards those that also\n"
            "satisfied optional soft preferences. Include both fields in each grid row.\n"
            "Select the final answer from the agent with the highest conviction_weight.\n"
            "TIEBREAKER: If two agents are within 0.05 of each other, choose the answer that is\n"
            "more specific and easier to test or disprove within the stated time horizon.\n"
            "Falsifiability is a proxy for analytical rigor — vague claims lose ties."
        )

    @staticmethod
    def _sanitize_question(question: str) -> str:
        """Prevent format-string injection and limit length."""
        sanitized = question.replace("{", "{{").replace("}", "}}").strip()
        return sanitized[:4096]  # type: ignore[index]

    @classmethod
    def _build_judge_prompt(
        cls,
        question: str,
        responses: list[AgentResponse],
        mission_spec: MissionSpec | None,
    ) -> str:
        agent_summaries = cls._build_agent_summaries(responses)
        safe_question = cls._sanitize_question(question)

        if mission_spec is not None:
            scorecard = cls._build_scorecard_block(mission_spec)
            conviction = cls._build_conviction_tax_instruction()
            json_schema = (
                '{\n'
                '  "synthesis_grid": [\n'
                '    {\n'
                '      "agent_name": "...",\n'
                '      "recommendation": "...",\n'
                '      "near_term_catalyst": "...",\n'
                '      "structural_tailwind": "...",\n'
                '      "timing_fit": "Strong|Moderate|Weak|Mismatched",\n'
                '      "narrative_risk": "...",\n'
                '      "agent_confidence": 0.85,\n'
                '      "constraint_scores": [\n'
                '        {"constraint_type": "time_horizon", "constraint_value": "3 months",\n'
                '         "score": 8, "notes": "Agent focused on 3-month catalysts"}\n'
                '      ],\n'
                '      "overall_compliance_score": 0.80,\n'
                '      "conviction_weight": 0.58\n'
                '    }\n'
                '  ],\n'
                '  "final_answer": "your synthesized answer",\n'
                '  "synthesis_reasoning": "why you chose this answer given the constraints",\n'
                '  "confidence": 0.9\n'
                '}'
            )
            return (
                f"The following agents have analyzed the question:\n"
                f"[USER QUESTION]\n{safe_question}\n[/USER QUESTION]\n\n"
                f"{scorecard}\n\n"
                f"Agent responses:\n{agent_summaries}\n\n"
                f"{conviction}\n\n"
                "Your task:\n"
                "1. For each agent, produce a constraint_scores[] entry per constraint (score 0-10)\n"
                "2. Compute overall_compliance_score using the formula above\n"
                "3. Compute conviction_weight = compliance × confidence² × timing_multiplier\n"
                "4. Select the final answer from the agent with the highest conviction_weight\n"
                "5. In synthesis_reasoning: explain why the winner was chosen AND explicitly state\n"
                "   the failure mode of each non-winning agent. Do not say 'aligns better with trends.'\n"
                "   Name the specific failure: wrong timeframe, mechanism too vague, reasoning gap, etc.\n"
                "   One sentence per losing agent, minimum.\n\n"
                "Respond ONLY in valid JSON:\n"
                f"{json_schema}"
            )

        # No mission spec — original behavior, zero regression
        return (
            f"The following agents have analyzed the question:\n"
            f"[USER QUESTION]\n{safe_question}\n[/USER QUESTION]\n\n"
            f"Agent responses:\n{agent_summaries}\n\n"
            "Your task:\n"
            "1. Evaluate the quality and merit of each response\n"
            "2. Identify where agents agree and disagree\n"
            "3. Produce a single authoritative final answer\n\n"
            "Respond ONLY in valid JSON:\n"
            '{"final_answer": "your synthesized answer", '
            '"synthesis_reasoning": "why you chose this answer", '
            '"confidence": 0.9}'
        )
