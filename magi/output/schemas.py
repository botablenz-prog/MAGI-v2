"""
magi/output/schemas.py

All Pydantic data models for MAGI. Every other module imports from here.
Designed so the final MAGIResult can be serialized directly to JSON for a frontend.
"""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field


# ---------------------------------------------------------------------------
# Mission Spec models — pre-flight constraint extraction
# ---------------------------------------------------------------------------

class Constraint(BaseModel):
    """A single hard constraint extracted from the question."""
    type: str                       # "time_horizon", "budget", "risk", "scope", "output", "other"
    value: str                      # "3 months", "next incremental dollar"
    strictness: str = "hard"        # "hard" | "soft"
    evidence: Optional[str] = None  # exact source phrase from the question


class MissionSpec(BaseModel):
    """
    Structured constraints extracted from the question before agents run.
    Shared contract: agents receive it as Rules of Engagement, judge uses it as Scorecard.
    """
    # Typed convenience fields for the most common constraint types
    time_horizon: Optional[str] = None
    budget_constraint: Optional[str] = None
    risk_constraint: Optional[str] = None
    scope_constraint: Optional[str] = None

    # Split by purpose — reasoning limits vs output format requirements
    decision_constraints: list[Constraint] = []  # "3 months", "US equities only"
    output_requirements: list[Constraint] = []   # "primary recommendation", "minority view"
    other_constraints: list[Constraint] = []

    constraints_summary: str = ""  # human-readable one-liner for display


class MissionExtractorConfig(BaseModel):
    enabled: bool = False
    model: str = "google/gemini-2.0-flash-001"
    temperature: float = 0.0
    max_output_tokens: int = 512


# ---------------------------------------------------------------------------
# Synthesis grid models — judge constraint compliance scoring
# ---------------------------------------------------------------------------

class ConstraintScore(BaseModel):
    """Per-agent, per-constraint audit produced by the judge."""
    constraint_type: str   # matches Constraint.type
    constraint_value: str  # what was required
    score: int             # 0–10 (0=totally ignored, 10=fully satisfied)
    notes: str             # why


class SynthesisGridRow(BaseModel):
    """One row per agent in the judge's synthesis grid."""
    agent_name: str
    recommendation: str
    near_term_catalyst: str
    structural_tailwind: str
    timing_fit: str                           # "Strong" | "Moderate" | "Weak" | "Mismatched"
    narrative_risk: str
    agent_confidence: float                   # self-reported by the agent (0.0–1.0)
    constraint_scores: list[ConstraintScore]  # raw per-constraint audit
    overall_compliance_score: float           # 0.0–1.0 (avg of hard scores /10, soft bonus)
    conviction_weight: float                  # compliance × confidence² × timing_multiplier — judge weighting


# ---------------------------------------------------------------------------
# Config models — loaded from YAML, validated at startup
# ---------------------------------------------------------------------------

class AgentConfig(BaseModel):
    name: str
    role: str
    persona: str
    model: str
    temperature: float = 0.7
    max_output_tokens: int = 1024


class JudgeConfig(BaseModel):
    enabled: bool = False
    model: str = "openai/gpt-4o"
    temperature: float = 0.2
    max_output_tokens: int = 2048
    persona: str = "You are an impartial, analytical judge. Respond only in valid JSON."


class DebateConfig(BaseModel):
    enabled: bool = False
    rounds: int = 2


class ScoringConfig(BaseModel):
    # "string_distance" requires no extra deps (stdlib difflib)
    # "semantic" requires sentence-transformers
    method: str = "string_distance"
    minority_global_threshold: float = 0.25  # global gate: below this disagreement score, no minority report


class WebSearchConfig(BaseModel):
    enabled: bool = False
    provider: str = "duckduckgo"   # "duckduckgo" (no key) | "tavily" (needs TAVILY_API_KEY)
    max_results: int = 3


class MAGIConfig(BaseModel):
    decision_mode: str = "vote"      # "vote" | "judge"
    provider: str = "openrouter"
    agents: list[AgentConfig]
    judge: JudgeConfig = Field(default_factory=JudgeConfig)
    debate: DebateConfig = Field(default_factory=DebateConfig)
    scoring: ScoringConfig = Field(default_factory=ScoringConfig)
    web_search: WebSearchConfig = Field(default_factory=WebSearchConfig)
    mission_extractor: MissionExtractorConfig = Field(default_factory=MissionExtractorConfig)


# ---------------------------------------------------------------------------
# Runtime models — produced during a MAGI run
# ---------------------------------------------------------------------------

class AgentResponse(BaseModel):
    agent_name: str
    model: str
    role: str
    answer: str
    reasoning: Optional[str] = None
    confidence: Optional[float] = None         # 0.0–1.0, agent self-reported
    revised_confidence: Optional[float] = None # conviction-adjusted confidence (post-debate); None if no substantial change
    round_number: Optional[int] = None         # debate round this response came from (1-indexed); None if not debate
    raw_text: str                               # always preserve the raw LLM output
    parse_success: bool = True


class MinorityReport(BaseModel):
    agent_name: str
    answer: str
    reasoning: Optional[str] = None
    dissent_basis: str   # human-readable: divergence score, model, role, why selected


class ExecutionMetadata(BaseModel):
    timestamp: datetime
    decision_mode: str
    debate_rounds: int = 0
    models_used: list[str]
    provider: str
    total_agents: int


class MAGIResult(BaseModel):
    question: str
    agent_responses: list[AgentResponse]
    final_answer: str
    decision_method: str               # e.g. "vote:majority_cluster:2/3" or "judge:openai/gpt-4o"
    disagreement_score: float          # 0.0 to 1.0
    minority_report: Optional[MinorityReport] = None
    mission_spec: Optional[MissionSpec] = None          # populated when MissionExtractor runs
    synthesis_grid: Optional[list[SynthesisGridRow]] = None  # judge mode only
    debate_history: Optional[list[list[AgentResponse]]] = None  # all rounds; None if no debate or 1 round
    metadata: ExecutionMetadata
