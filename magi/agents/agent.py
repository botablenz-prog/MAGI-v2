"""
magi/agents/agent.py

MagiAgent: concrete agent implementation.

Calls the provider, parses the response with JSONCleaner, and returns
a typed AgentResponse. Errors are captured — never raised to the orchestrator.
"""

from __future__ import annotations

from magi.agents.base import BaseAgent
from magi.agents.persona import PersonaBuilder
from magi.output.parser import JSONCleaner
from magi.output.schemas import AgentConfig, AgentResponse
from magi.providers.base import CompletionRequest, ProviderError, ProviderTimeoutError


class MagiAgent(BaseAgent):

    def respond(
        self,
        question: str,
        context: list[AgentResponse] | None = None,
        search_context: str = "",
    ) -> AgentResponse:
        """
        Generate a response. Errors are caught and returned as a failed AgentResponse.
        """
        try:
            return self._respond(question, context, search_context)
        except (ProviderError, ProviderTimeoutError) as exc:
            return self._error_response(str(exc))
        except Exception as exc:
            return self._error_response(f"Unexpected error: {exc}")

    # ------------------------------------------------------------------
    # Private
    # ------------------------------------------------------------------

    def _respond(
        self,
        question: str,
        context: list[AgentResponse] | None,
        search_context: str,
    ) -> AgentResponse:
        system_prompt = PersonaBuilder.build(
            self.config, context_responses=context, search_context=search_context
        )
        user_message = self._build_user_message(question)

        request = CompletionRequest(
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_message},
            ],
            model=self.config.model,
            temperature=self.config.temperature,
            max_tokens=self.config.max_output_tokens,
        )

        completion = self.provider.complete(request)
        parsed = JSONCleaner.extract(completion.content)

        return self._build_response(parsed, raw_text=completion.content, model=completion.model)

    @staticmethod
    def _build_user_message(question: str) -> str:
        return f"Question: {question}"

    def _build_response(
        self, parsed: dict, raw_text: str, model: str
    ) -> AgentResponse:
        parse_success = not JSONCleaner.is_error(parsed)
        raw_answer = parsed.get("answer")
        answer = raw_answer if isinstance(raw_answer, str) and raw_answer else raw_text.strip()
        return AgentResponse(
            agent_name=self.config.name,
            model=model,
            role=self.config.role,
            answer=answer,
            reasoning=parsed.get("reasoning"),
            confidence=parsed.get("confidence"),
            raw_text=raw_text,
            parse_success=parse_success,
        )

    def _error_response(self, error_msg: str) -> AgentResponse:
        return AgentResponse(
            agent_name=self.config.name,
            model=self.config.model,
            role=self.config.role,
            answer=f"[Agent failed: {error_msg}]",
            reasoning=None,
            confidence=None,
            raw_text=error_msg,
            parse_success=False,
        )
