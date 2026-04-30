"""
magi/core/minority.py

MinorityReportBuilder: identify and preserve the best dissenting view.

"Best dissent" is the most *substantively* divergent response — one that
takes a meaningfully different *stance*, not just uses different wording.

When method="semantic" (default), divergence is measured as cosine distance
between embedded answers, which correctly identifies stance differences
regardless of wording. Balthasar saying "yes, undervalued" in 3 sentences
and the judge saying "yes, undervalued" in 5 sentences will score near-zero
divergence — correctly excluded from the minority report.

When method="string_distance", falls back to SequenceMatcher.

Composite dissent score formula:
    dissent_value = divergence * (1.0 + 0.3 * has_reasoning + 0.2 * high_confidence)
"""

from __future__ import annotations

from difflib import SequenceMatcher

from magi.output.schemas import AgentResponse, MinorityReport


DISSENT_FLOOR = 0.20  # minimum semantic divergence to be worth reporting


class MinorityReportBuilder:

    @staticmethod
    def build(
        responses: list[AgentResponse],
        final_answer: str,
        method: str = "semantic",
    ) -> MinorityReport | None:
        """
        Identify the best dissenting response and return a MinorityReport.

        Args:
            responses: All agent responses.
            final_answer: The selected or synthesized final answer.
            method: "semantic" (default) or "string_distance".

        Returns None if:
        - Fewer than 2 valid responses exist.
        - No response diverges enough from the final answer (< DISSENT_FLOOR).
        """
        valid = [r for r in responses if r.parse_success]
        if len(valid) < 2:
            return None

        # Compute all divergences in one batch (semantic: single encode call)
        divergences = MinorityReportBuilder._batch_divergences(
            [r.answer for r in valid], final_answer, method
        )

        scored = [
            (r, MinorityReportBuilder._dissent_value(r, div))
            for r, div in zip(valid, divergences)
        ]

        best_response, best_score = max(scored, key=lambda x: x[1])
        raw_divergence = divergences[valid.index(best_response)]

        if raw_divergence < DISSENT_FLOOR:
            return None

        if best_response.answer.strip().lower() == final_answer.strip().lower():
            return None

        return MinorityReport(
            agent_name=best_response.agent_name,
            answer=best_response.answer,
            reasoning=best_response.reasoning,
            dissent_basis=(
                f"Divergence score {raw_divergence:.2f} vs final answer "
                f"[{method}]. "
                f"Agent: {best_response.agent_name} | Model: {best_response.model} | "
                f"Role: {best_response.role}. "
                f"Selected as best dissent (composite score {best_score:.2f}) "
                f"{'with reasoning' if best_response.reasoning else 'without reasoning'}."
            ),
        )

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _batch_divergences(
        answers: list[str], reference: str, method: str
    ) -> list[float]:
        """Compute divergence of each answer vs reference in one batch."""
        if method == "semantic":
            return MinorityReportBuilder._semantic_divergences(answers, reference)
        return [
            MinorityReportBuilder._string_divergence(a, reference) for a in answers
        ]

    @staticmethod
    def _semantic_divergences(answers: list[str], reference: str) -> list[float]:
        """
        Encode all answers + reference in one batch, compute cosine distance.
        Falls back to string distance if sentence-transformers not installed.
        """
        try:
            from sklearn.metrics.pairwise import cosine_similarity
            import numpy as np
            from magi.core.embeddings import get_model

            model = get_model()
            embeddings = model.encode(answers + [reference])
            ref_emb = embeddings[-1].reshape(1, -1)
            similarities = cosine_similarity(embeddings[:-1], ref_emb).flatten()
            return [round(float(1.0 - s), 4) for s in similarities]

        except ImportError:
            return [
                MinorityReportBuilder._string_divergence(a, reference)
                for a in answers
            ]

    @staticmethod
    def _string_divergence(answer: str, reference: str) -> float:
        similarity = SequenceMatcher(
            None, answer.lower().strip(), reference.lower().strip()
        ).ratio()
        return 1.0 - similarity

    @staticmethod
    def _dissent_value(response: AgentResponse, divergence: float) -> float:
        """Composite score: weights divergence by reasoning quality and confidence."""
        has_reasoning = 1 if response.reasoning and response.reasoning.strip() else 0
        high_confidence = 1 if (
            response.confidence is not None and response.confidence >= 0.5
        ) else 0
        return divergence * (1.0 + 0.3 * has_reasoning + 0.2 * high_confidence)
