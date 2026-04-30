"""
magi/agents/persona.py

PersonaBuilder: compose the system prompt for an agent from its config.

The persona field in agents.yaml can use {name} and {role} template variables.
A universal output-format instruction is appended to every system prompt.
"""

from __future__ import annotations

from magi.output.schemas import AgentConfig


# Appended to every agent's system prompt to enforce JSON output format
_OUTPUT_FORMAT_INSTRUCTION = (
    "\n\nReasoning requirements — your reasoning field MUST include:\n"
    "1. The specific mechanism or component that fails or becomes constrained "
    "(e.g. 'HBM3 memory allocation', 'data center power interconnect contracts') — "
    "not just the category (e.g. 'compute' or 'energy'). Name what specifically breaks.\n"
    "2. Why this constraint manifests within the stated time horizon rather than later. "
    "Distinguish near-term events from slow-moving structural trends. "
    "If you cannot name the specific mechanism, lower your confidence accordingly.\n\n"
    "You must respond ONLY with valid JSON in exactly this format "
    "(no text before or after):\n"
    '{"answer": "your answer here", "reasoning": "your step-by-step reasoning", '
    '"confidence": 0.75}\n'
    "The confidence value must be a float between 0.0 and 1.0."
)

_DEBATE_CONTEXT_TEMPLATE = (
    "\n\nYou are in a deliberation round. The prior responses from other agents were:\n"
    "{prior_responses}\n\n"
    "You may revise your position if you find their reasoning compelling, "
    "or defend your original answer if you believe it is correct."
)


class PersonaBuilder:

    @staticmethod
    def build(config: AgentConfig, context_responses=None, search_context: str = "") -> str:
        """
        Build the complete system prompt for an agent.

        Args:
            config: The agent's configuration.
            context_responses: Optional list of AgentResponse from the prior debate round.
            search_context: Optional formatted web search results string.

        Returns:
            A complete system prompt string.
        """
        # Expand {name} and {role} template variables in the persona
        base = config.persona.format(name=config.name, role=config.role)

        # Inject live web search results if provided
        if search_context:
            base += search_context

        # Append debate context if provided (exclude this agent's own prior response)
        if context_responses:
            others = [r for r in context_responses if r.agent_name != config.name]
            if others:
                prior = "\n".join(
                    f"- {r.agent_name} ({r.role}): {r.answer}" for r in others
                )
                base += _DEBATE_CONTEXT_TEMPLATE.format(prior_responses=prior)

        base += _OUTPUT_FORMAT_INSTRUCTION
        return base
