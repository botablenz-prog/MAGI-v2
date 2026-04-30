"""
magi/core/voting.py

VotingEngine: select a final answer from agent responses by majority clustering.

Algorithm:
1. Extract answers from all valid (parse_success=True) responses.
2. Greedy single-pass clustering: assign each answer to the first cluster
   whose centroid has SequenceMatcher similarity >= SIMILARITY_THRESHOLD.
   If none match, start a new cluster.
3. Largest cluster wins. Ties broken by highest average confidence, then first.
4. Within the winning cluster, select the "centroid" answer: the one with
   highest average similarity to all other cluster members.

Returns (final_answer, decision_method_string).
"""

from __future__ import annotations

from difflib import SequenceMatcher

from magi.output.schemas import AgentResponse


SIMILARITY_THRESHOLD = 0.65  # answers must be at least this similar to cluster together


class VotingEngine:

    @staticmethod
    def select(responses: list[AgentResponse]) -> tuple[str, str]:
        """
        Select the final answer by majority cluster.

        Args:
            responses: All agent responses (may include failed ones).

        Returns:
            (final_answer, decision_method) tuple.
            decision_method e.g. "vote:majority_cluster:2/3"
        """
        valid = [r for r in responses if r.parse_success]

        if not valid:
            # Fallback: return the first response answer regardless
            fallback = responses[0].answer if responses else "[No answer]"
            return fallback, "vote:fallback:no_valid_responses"

        if len(valid) == 1:
            return valid[0].answer, "vote:solo:1/1"

        answers = [r.answer for r in valid]
        clusters = VotingEngine._cluster(answers)

        # Pick the largest cluster (most votes); break ties by highest member confidence
        max_size = max(len(c) for c in clusters)
        top_clusters = [c for c in clusters if len(c) == max_size]

        if len(top_clusters) == 1:
            winning_cluster = top_clusters[0]
            tiebreak = False
        else:
            # Tiebreak: cluster whose best member has the highest conviction-adjusted confidence
            def _cluster_max_conf(cluster: list[str]) -> float:
                members = [r for r in valid if r.answer in cluster]
                return max(
                    (r.revised_confidence if r.revised_confidence is not None else (r.confidence or 0.0)
                     for r in members),
                    default=0.0,
                )
            winning_cluster = max(top_clusters, key=_cluster_max_conf)
            tiebreak = True

        final_answer = VotingEngine._centroid_answer(winning_cluster)
        tag = "top_confidence" if tiebreak else "majority_cluster"
        method = f"vote:{tag}:{len(winning_cluster)}/{len(valid)}"

        return final_answer, method

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _similarity(a: str, b: str) -> float:
        return SequenceMatcher(None, a.lower().strip(), b.lower().strip()).ratio()

    @staticmethod
    def _cluster(answers: list[str]) -> list[list[str]]:
        """
        Greedy single-pass clustering.
        Each answer is assigned to the first cluster whose first member
        (seed) is similar enough. Otherwise, a new cluster is started.
        """
        clusters: list[list[str]] = []
        for answer in answers:
            placed = False
            for cluster in clusters:
                seed = cluster[0]
                if VotingEngine._similarity(answer, seed) >= SIMILARITY_THRESHOLD:
                    cluster.append(answer)
                    placed = True
                    break
            if not placed:
                clusters.append([answer])
        return clusters

    @staticmethod
    def _centroid_answer(cluster: list[str]) -> str:
        """
        Return the answer with the highest average similarity to all other
        answers in the cluster — the most "central" representative.
        """
        if len(cluster) == 1:
            return cluster[0]

        best = cluster[0]
        best_score = -1.0
        for candidate in cluster:
            others = [a for a in cluster if a is not candidate]
            if not others:
                continue
            avg = sum(VotingEngine._similarity(candidate, o) for o in others) / len(others)
            if avg > best_score:
                best_score = avg
                best = candidate
        return best
