"""
magi/core/debate.py

DebateLoop: run agents through multiple rounds of deliberation.

In each round after round 1, agents receive the prior round's responses
as context and may revise their positions. The final round's responses
are passed to the decision engine (voting or judge).

Conviction adjustment:
After all rounds, each agent's self-reported confidence is adjusted based
on how much their answer shifted across rounds. A 'substantial change'
(SequenceMatcher similarity < 0.7 between consecutive rounds) suggests
positional instability — the agent's stated confidence should reflect that.
This is not a penalty for rational updating; it's a measure of conviction
stability. Cap: at most 2 changes counted regardless of round count.

  revised_confidence = max(0.0, confidence - 0.1 * min(change_count, 2))
"""

from __future__ import annotations

from magi.agents.base import BaseAgent
from magi.output.schemas import AgentResponse


class DebateLoop:

    def __init__(self, agents: list[BaseAgent], rounds: int = 2) -> None:
        if rounds < 1:
            raise ValueError("DebateLoop requires at least 1 round.")
        self.agents = agents
        self.rounds = rounds

    def run(
        self,
        question: str,
        search_context: str = "",
        progress_callback=None,
    ) -> tuple[list[AgentResponse], list[list[AgentResponse]]]:
        """
        Run the debate loop.

        Returns:
            (final_responses, all_rounds)
            - final_responses: final round's AgentResponses, with round_number set
              and revised_confidence applied where applicable.
            - all_rounds: list of all rounds (each a list of AgentResponses),
              empty list if only 1 round ran.

        Round 1: all agents answer independently (no context).
        Round N (N>1): all agents see round N-1 responses as context.
        search_context is passed to every agent in every round.

        progress_callback(event, name, role, data=None) is called for:
          "round_start"  — before each round (name=round_num str, role=None)
          "agent_start"  — before each agent call
          "agent_done"   — after each agent call (data=AgentResponse)
        """
        all_rounds: list[list[AgentResponse]] = []
        current_responses: list[AgentResponse] = []

        for round_num in range(1, self.rounds + 1):
            if progress_callback:
                progress_callback("round_start", str(round_num), None)

            context = current_responses if round_num > 1 else None
            round_responses: list[AgentResponse] = []

            for agent in self.agents:
                if progress_callback:
                    progress_callback("agent_start", agent.config.name, agent.config.role)
                response = agent.respond(question, context=context, search_context=search_context)
                response.round_number = round_num
                if progress_callback:
                    progress_callback("agent_done", agent.config.name, agent.config.role, response)
                round_responses.append(response)

            all_rounds.append(round_responses)
            current_responses = round_responses

        # Apply conviction adjustment when there were multiple rounds
        if len(all_rounds) > 1:
            current_responses = self._apply_conviction_adjustment(all_rounds)

        return current_responses, (all_rounds if len(all_rounds) > 1 else [])

    # ------------------------------------------------------------------
    # Private
    # ------------------------------------------------------------------

    @staticmethod
    def _apply_conviction_adjustment(all_rounds: list[list[AgentResponse]]) -> list[AgentResponse]:
        """
        Adjust confidence on final-round responses to reflect conviction stability.

        Compares each agent's answer across consecutive rounds. A 'substantial
        answer change' (similarity < 0.7) is counted. The adjustment is:
            revised_confidence = max(0.0, confidence - 0.1 * change_count)
        change_count is capped at 2 to avoid runaway discounts in long debates.

        Only sets revised_confidence when at least one substantial change occurred
        and the agent reported a confidence value. Agents that held their position
        throughout are left unchanged (revised_confidence stays None).
        """
        # Inline similarity — avoids coupling to VotingEngine.
        # TODO: move to magi/utils/similarity.py when cleaning up inter-module deps.
        def _sim(a: str, b: str) -> float:
            from difflib import SequenceMatcher
            return SequenceMatcher(None, a.lower().strip(), b.lower().strip()).ratio()

        final = all_rounds[-1]
        for resp in final:
            agent_answers = [
                r.answer
                for round_r in all_rounds
                for r in round_r
                if r.agent_name == resp.agent_name
            ]
            change_count = sum(
                1 for i in range(1, len(agent_answers))
                if _sim(agent_answers[i - 1], agent_answers[i]) < 0.7
            )
            change_count = min(change_count, 2)
            if resp.confidence is not None and change_count > 0:
                resp.revised_confidence = max(0.0, resp.confidence - 0.1 * change_count)

        return final
