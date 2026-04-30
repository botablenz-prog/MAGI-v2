"""
magi/core/orchestrator.py

MAGIOrchestrator: top-level coordinator for a MAGI run.

Workflow:
1. Build agents from config.
2. Collect agent responses (independent or debate).
3. Select final answer (vote or judge).
4. Compute disagreement score and minority report.
5. Return a complete MAGIResult.

MVP uses synchronous sequential calls for ease of debugging.
Upgrading to parallel asyncio.gather() later requires only changing
_run_independent() — no other module changes needed.
"""

from __future__ import annotations

from datetime import datetime, timezone

from magi.agents.agent import MagiAgent
from magi.core.debate import DebateLoop
from magi.core.judge import JudgeEngine
from magi.core.minority import MinorityReportBuilder
from magi.core.mission import MissionExtractor
from magi.core.scoring import DisagreementScorer
from magi.core.voting import VotingEngine
from magi.output.schemas import (
    AgentResponse,
    ExecutionMetadata,
    MAGIConfig,
    MAGIResult,
    MissionSpec,
    SynthesisGridRow,
)
from magi.providers.base import BaseProvider
from magi.tools.context_loader import ContextLoader
from magi.tools.websearch import WebSearchTool


class MAGIOrchestrator:

    def __init__(self, config: MAGIConfig, provider: BaseProvider) -> None:
        self.config = config
        self.provider = provider
        self.agents: list[MagiAgent] = [
            MagiAgent(agent_cfg, provider)
            for agent_cfg in config.agents
        ]

    def run(self, question: str, progress_callback=None) -> tuple[MAGIResult, list[str]]:
        """
        Run MAGI on a question and return (result, loaded_doc_names).

        Args:
            question: The question to put to all agents.
            progress_callback: optional callable(event, name, role, data=None)
                Events: "agent_start", "agent_done", "round_start",
                        "judge_start", "judge_done"

        Returns:
            (MAGIResult, list of document filenames loaded from data/)
        """
        # Step 0: Extract mission spec (constraints pre-flight)
        mission_spec = MissionSpec()
        if self.config.mission_extractor.enabled:
            if progress_callback:
                progress_callback("mission_start", "Mission Extractor", None)
            extractor = MissionExtractor(self.config.mission_extractor, self.provider)
            mission_spec = extractor.extract(question)
            if progress_callback:
                progress_callback("mission_done", "Mission Extractor", None, mission_spec)

        # Enrich question string for agents — raw constraint facts only, no interpretation
        enriched_question = self._build_enriched_question(question, mission_spec)

        # Step 1: Load grounding context (documents + optional web search)
        doc_context, loaded_docs = ContextLoader.load()
        if progress_callback and self.config.web_search.enabled:
            progress_callback("search_start", "Web Search", None)
        search_context = WebSearchTool.fetch(enriched_question, self.config.web_search)
        if progress_callback and self.config.web_search.enabled:
            progress_callback("search_done", "Web Search", None)
        grounding = doc_context + search_context  # docs first, then live data

        # Step 2: Collect agent responses (agents receive enriched_question)
        debate_history: list[list[AgentResponse]] = []
        if self.config.debate.enabled:
            responses, debate_history = self._run_debate(enriched_question, grounding, progress_callback)
            debate_rounds = self.config.debate.rounds
        else:
            responses = self._run_independent(enriched_question, grounding, progress_callback)
            debate_rounds = 0

        # Step 3: Select final answer
        synthesis_grid = None
        if self.config.decision_mode == "judge" and self.config.judge.enabled:
            if progress_callback:
                progress_callback("judge_start", self.config.judge.model, None)
            judge = JudgeEngine(self.config.judge, self.provider)
            final_answer, decision_method, raw_grid = judge.evaluate(question, responses, mission_spec)
            if progress_callback:
                progress_callback("judge_done", self.config.judge.model, None)
            # Coerce raw grid dicts → typed SynthesisGridRow objects
            if raw_grid:
                coerced = []
                for row in raw_grid:
                    try:
                        coerced.append(SynthesisGridRow(**row))
                    except Exception:
                        continue  # discard malformed rows gracefully
                synthesis_grid = coerced if coerced else None
        else:
            final_answer, decision_method = VotingEngine.select(responses)

        # Step 4: Score disagreement and build minority report
        score = DisagreementScorer.compute(responses, method=self.config.scoring.method)
        if score >= self.config.scoring.minority_global_threshold:
            minority = MinorityReportBuilder.build(responses, final_answer, method=self.config.scoring.method)
        else:
            minority = None

        # Step 5: Build metadata
        metadata = ExecutionMetadata(
            timestamp=datetime.now(timezone.utc),
            decision_mode=self.config.decision_mode,
            debate_rounds=debate_rounds,
            models_used=list({r.model for r in responses}),
            provider=self.config.provider,
            total_agents=len(self.agents),
        )

        result = MAGIResult(
            question=question,
            agent_responses=responses,
            final_answer=final_answer,
            decision_method=decision_method,
            disagreement_score=score,
            minority_report=minority,
            mission_spec=mission_spec if mission_spec.constraints_summary else None,
            synthesis_grid=synthesis_grid,
            debate_history=debate_history if debate_history else None,
            metadata=metadata,
        )
        return result, loaded_docs

    @staticmethod
    def _build_enriched_question(question: str, spec: MissionSpec) -> str:
        """
        Prepend extracted constraints to the question as a factual Rules of Engagement block.
        No interpretation — just the raw constraint values. Agents draw their own conclusions.
        Returns the original question unchanged if no constraints were found.
        """
        if not spec.constraints_summary:
            return question
        lines = ["=== CONSTRAINTS ==="]
        for c in spec.decision_constraints:
            lines.append(f"\u2022 [{c.type}] {c.value}")
        for c in spec.output_requirements:
            lines.append(f"\u2022 [required output] {c.value}")
        for c in spec.other_constraints:
            lines.append(f"\u2022 {c.value}")
        lines.append("===================\n")
        return "\n".join(lines) + "\nQuestion: " + question

    # ------------------------------------------------------------------
    # Private: response collection strategies
    # ------------------------------------------------------------------

    def _run_independent(self, question: str, search_context: str = "", progress_callback=None) -> list[AgentResponse]:
        """
        Each agent answers independently (vote mode).
        Sequential MVP — swap for asyncio.gather() to parallelize.
        """
        responses = []
        for agent in self.agents:
            if progress_callback:
                progress_callback("agent_start", agent.config.name, agent.config.role)
            response = agent.respond(question, search_context=search_context)
            if progress_callback:
                progress_callback("agent_done", agent.config.name, agent.config.role, response)
            responses.append(response)
        return responses

    def _run_debate(
        self, question: str, search_context: str = "", progress_callback=None
    ) -> tuple[list[AgentResponse], list[list[AgentResponse]]]:
        """Run agents through multiple deliberation rounds. Returns (final_responses, all_rounds)."""
        loop = DebateLoop(self.agents, rounds=self.config.debate.rounds)
        return loop.run(question, search_context=search_context, progress_callback=progress_callback)
