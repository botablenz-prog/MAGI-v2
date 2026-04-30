"""
magi/agents/base.py

BaseAgent abstract class. All agent implementations extend this.
Agents never import from providers directly — they receive a provider instance.
"""

from __future__ import annotations

from abc import ABC, abstractmethod

from magi.output.schemas import AgentConfig, AgentResponse


class BaseAgent(ABC):

    def __init__(self, config: AgentConfig, provider) -> None:
        self.config = config
        self.provider = provider

    @abstractmethod
    def respond(
        self,
        question: str,
        context: list[AgentResponse] | None = None,
    ) -> AgentResponse:
        """
        Generate a response to the question.

        Args:
            question: The question to answer.
            context: Prior-round responses (debate mode only). None in vote mode.

        Returns:
            An AgentResponse. Never raises — errors are captured in the response.
        """
        ...

    @property
    def name(self) -> str:
        return self.config.name
