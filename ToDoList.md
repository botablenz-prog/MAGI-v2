# MAGI v2 — Future Ideas

## Confidence Discount Based on Debate Revisions

**Idea:** Discount agent self-reported confidence based on how much the agent revised its answer across debate rounds.

**Rationale:** An agent that flips its recommendation between Round 1 and Round 2 (or changes position multiple times) is exhibiting uncertainty, regardless of what confidence score it self-reports. If an agent reports 90% confidence but changed its answer twice during debate, that 90% is suspect. An agent that held a consistent position throughout debate deserves more credit for its stated confidence.

**Proposed formula:**
```
revision_penalty = 0.1 × count(significant_changes_across_rounds)
adjusted_confidence = max(0.0, self_reported_confidence - revision_penalty)
```
Where "significant change" = answer similarity < 0.7 between consecutive rounds (reuse the VotingEngine similarity function).

**Impact:** `conviction_weight = overall_compliance_score × adjusted_confidence²`

**Implementation notes:**
- Track per-agent answers per round in `DebateLoop` (already has round structure)
- Pass revision count or adjusted confidence into `AgentResponse` (new optional field)
- `JudgeEngine` and `VotingEngine` would both benefit

**Effort:** Medium — needs `DebateLoop` to capture intermediate answers and pass to `AgentResponse`.
