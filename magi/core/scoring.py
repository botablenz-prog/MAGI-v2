"""
magi/core/scoring.py

DisagreementScorer: compute how much agents disagreed.

MVP: pairwise string distance using stdlib difflib (no extra dependencies).
Upgrade path: "semantic" method using sentence-transformers (opt-in via config).

Score range: 0.0 = perfect consensus, 1.0 = completely divergent.

Interpretation guide:
    0.00–0.15  Strong consensus
    0.16–0.40  Moderate agreement
    0.41–0.65  Notable divergence
    0.66–1.00  Strong disagreement (minority report most valuable here)
"""

from __future__ import annotations

from difflib import SequenceMatcher

from magi.output.schemas import AgentResponse


class DisagreementScorer:

    @staticmethod
    def compute(responses: list[AgentResponse], method: str = "string_distance") -> float:
        """
        Compute a disagreement score in [0.0, 1.0] across agent answers.

        Args:
            responses: List of agent responses.
            method: "string_distance" (default) or "semantic".

        Returns:
            Float disagreement score. Returns 0.0 for fewer than 2 responses.
        """
        answers = [r.answer for r in responses if r.parse_success]
        if len(answers) < 2:
            return 0.0

        if method == "semantic":
            return DisagreementScorer._semantic_score(answers)
        return DisagreementScorer._string_distance_score(answers)

    # ------------------------------------------------------------------
    # Methods
    # ------------------------------------------------------------------

    @staticmethod
    def _string_distance_score(answers: list[str]) -> float:
        """
        Average pairwise string similarity (via SequenceMatcher), inverted.
        1.0 - avg_similarity → disagreement score.
        """
        pairs = [
            (a, b)
            for i, a in enumerate(answers)
            for b in answers[i + 1 :]
        ]
        if not pairs:
            return 0.0

        avg_similarity = sum(
            SequenceMatcher(None, a.lower().strip(), b.lower().strip()).ratio()
            for a, b in pairs
        ) / len(pairs)

        return round(1.0 - avg_similarity, 4)

    @staticmethod
    def _semantic_score(answers: list[str]) -> float:
        """
        Optional semantic scoring using sentence-transformers.
        Requires: pip install sentence-transformers
        """
        try:
            from sentence_transformers import SentenceTransformer
            from sklearn.metrics.pairwise import cosine_similarity
            import numpy as np
        except ImportError:
            raise ImportError(
                "Semantic scoring requires sentence-transformers and scikit-learn. "
                "Install with: pip install sentence-transformers scikit-learn\n"
                "Or set scoring.method: string_distance in config/default.yaml"
            )

        from magi.core.embeddings import get_model
        model = get_model()
        embeddings = model.encode(answers)

        pairs = [
            (embeddings[i], embeddings[j])
            for i in range(len(embeddings))
            for j in range(i + 1, len(embeddings))
        ]
        avg_similarity = float(
            np.mean([
                cosine_similarity([a], [b])[0][0]
                for a, b in pairs
            ])
        )
        return round(1.0 - avg_similarity, 4)
