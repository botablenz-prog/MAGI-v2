# MAGI v2 — Claude Code Guide

## What this project is

Multi-agent reasoning system. Three AI agents (Melchior, Balthasar, Caspar) each answer the same question with different models and personas, then debate across multiple rounds. The system produces a final answer, disagreement score, and minority report.

Agents are like lawyers: they read the same case files (from `data/`), optionally do live research (web search), then debate across rounds before a verdict is reached.

## How to run

```bash
python -m app.cli --question "Your question here"
python -m app.cli --question "..." --mode judge
python -m app.cli --question "..." --output-json result.json
```

Or double-click `MAGI.bat` for the interactive menu.

Requires `.env` with `OPENROUTER_API_KEY` set. See `.env.example`.

## Architecture — module responsibilities

```
magi/output/schemas.py       All Pydantic models. Every other module imports from here.
magi/output/parser.py        JSONCleaner — robust 4-layer JSON extraction from LLM output.
magi/output/reporter.py      ReportFormatter — terminal (rich) and JSON output.
magi/providers/base.py       BaseProvider interface + CompletionRequest/Response dataclasses.
magi/providers/openrouter.py OpenRouter HTTP client (httpx sync). Add new providers here.
magi/agents/base.py          BaseAgent abstract class.
magi/agents/agent.py         MagiAgent — calls provider, parses response, isolates errors.
magi/agents/persona.py       PersonaBuilder — builds system prompt: persona + doc context + debate context + output format.
magi/core/orchestrator.py    MAGIOrchestrator.run() — top-level coordinator. Returns (MAGIResult, loaded_docs).
magi/core/mission.py         MissionExtractor — pre-flight LLM call that extracts hard constraints from the question.
magi/core/voting.py          VotingEngine — greedy cluster majority selection.
magi/core/judge.py           JudgeEngine — constraint-aware judge with Conviction Tax and synthesis grid.
magi/core/debate.py          DebateLoop — multi-round deliberation with context passing.
magi/core/scoring.py         DisagreementScorer — semantic cosine distance (sentence-transformers).
magi/core/minority.py        MinorityReportBuilder — composite dissent score (semantic divergence × quality).
magi/core/embeddings.py      Shared sentence-transformers model cache — loaded once per process.
magi/tools/context_loader.py ContextLoader — scans data/ folder, loads files as agent grounding context.
magi/tools/websearch.py      WebSearchTool — fetches live web results (DuckDuckGo or Tavily).
magi/config_loader.py        Loads default.yaml + agents.yaml → validates to MAGIConfig.
app/cli.py                   CLI entry point. Wires config → provider → orchestrator → reporter.
app/server.py                FastAPI stub (commented out, not wired).
```

## Configuration

All runtime settings live in `config/`. Nothing is hardcoded in logic.

- `config/default.yaml` — decision mode, debate rounds, scoring method, web search, judge model
- `config/agents.yaml` — agent names, roles, personas, models, temperatures
- `config/prompts.yaml` — output format instructions per mode (reference only; agents use PersonaBuilder)

To switch modes: edit `default.yaml` or pass `--mode judge` on the CLI.
To change agents/models: edit `agents.yaml`. No code changes needed.

### Current defaults

```yaml
decision_mode: "judge"
debate:
  enabled: true
  rounds: 3
scoring:
  method: "semantic"
web_search:
  enabled: true
  provider: "tavily"   # TAVILY_API_KEY must be set in .env
  max_results: 3
mission_extractor:
  enabled: true
  model: "google/gemini-2.0-flash-001"
  temperature: 0.0
  max_output_tokens: 512
```

### Current agents

| Agent | Model | Role | Temp |
|-------|-------|------|------|
| Melchior | deepseek/deepseek-chat | scientific_analyst | 0.4 |
| Balthasar | openai/gpt-4o-mini | strategic_advisor | 0.6 |
| Caspar | google/gemini-2.0-flash-001 | creative_synthesizer | 0.8 |
| Judge | openai/gpt-4o | — | 0.2 |
| Mission Extractor | google/gemini-2.0-flash-001 | — | 0.0 |

## Document context (data/ folder)

Drop files into `data/` and all agents will read them as grounding material before debating.

Supported: `.txt`, `.md`, `.csv`, `.pdf` (PDF requires `pip install pypdf`)

- Files are loaded once and shared across all agents — same case files, different analytical lenses
- Large files truncated at 8,000 characters per file
- README.txt in data/ is automatically skipped
- Web search results are appended after document context (live data supplements static documents)

## Web search

Toggle in `config/default.yaml`:
```yaml
web_search:
  enabled: true       # flip this
  provider: "tavily"  # or "duckduckgo" (no API key needed)
  max_results: 3
```

Tavily API key goes in `.env` as `TAVILY_API_KEY`. Already configured.

## Key design decisions

- **Debate by default** — agents answer independently in Round 1, then see other agents' answers in Round 2+ and may revise. Each agent only sees *other* agents' prior responses (not their own).
- **Mission Spec pre-flight** — before agents run, a fast model (Gemini Flash) extracts all hard constraints from the question as a `MissionSpec` (time horizon, budget, scope, required output sections). Each constraint includes an evidence phrase from the question to catch hallucinations. Agents receive the raw constraints as a `=== CONSTRAINTS ===` block; the judge receives them as a SCORECARD. Results are cached in-memory by question hash for iterative runs.
- **Conviction Tax** — the judge scores each agent's recommendation against every extracted constraint (`Pass/Partial/Fail`), then computes `conviction_weight = compliance_score × (confidence²)`. This prevents "hallucinated compliance" where an agent follows the rules but guesses. The agent with the highest conviction weight wins.
- **Synthesis grid** — the judge outputs a structured per-agent table (timing fit, constraint compliance, conviction weight) before the final verdict. Displayed in terminal between agent panels and final answer; always present in `--output-json`.
- **Factual enrichment only** — the `=== CONSTRAINTS ===` block injected into agent prompts contains only raw extracted values (`[time_horizon] 3 months`), not interpretive instructions. Agents draw their own conclusions; debate diversity is preserved.
- **Sync-first orchestration** — `_run_independent()` is sequential. Upgrade to `asyncio.gather()` by changing only that one method.
- **Provider abstraction** — agents call `provider.complete()` only. Adding a new provider = one new file in `magi/providers/`.
- **JSON parsing never raises** — `JSONCleaner.extract()` always returns a dict. Check `JSONCleaner.is_error(result)` to detect failure.
- **Minority report = best dissent** — semantic composite score: `divergence × (1 + 0.3*has_reasoning + 0.2*high_confidence)`. Not just the most differently-worded answer.
- **Parse failures are isolated** — a failed agent returns `AgentResponse(parse_success=False)`. Other agents still complete normally.
- **Shared embedding model** — `magi/core/embeddings.py` caches `all-MiniLM-L6-v2` so scoring and minority report share one loaded instance.
- **Grounding order in system prompt**: persona → document context → web search → debate context → output format instruction.

## Adding a new provider

1. Create `magi/providers/yourprovider.py`
2. Extend `BaseProvider`, implement `complete()` and `is_available()`
3. Update `app/cli.py` to construct your provider (or add a `--provider` flag)

## Switching web search provider

Tavily and DuckDuckGo are both wired. Set `web_search.provider` in `config/default.yaml`.
Tavily requires `TAVILY_API_KEY` in `.env`. DuckDuckGo needs no key.

## Dependency notes

- `rich` — terminal output formatting. Falls back to plain text if missing.
- `sentence-transformers` + `scikit-learn` — required for `scoring.method: semantic` (default).
- `duckduckgo-search` — web search via DuckDuckGo (no API key).
- `tavily-python` — web search via Tavily (needs `TAVILY_API_KEY`).
- `pypdf` — optional, only needed for `.pdf` files in `data/`. Install with `pip install pypdf`.
- `json-repair` — optional layer 4 of JSONCleaner. Uncomment in `requirements.txt`.
- No dependency on `openai` SDK — OpenRouter is called via raw `httpx`.

## Tests

```bash
pytest tests/
```

Tests cover: JSONCleaner (parser), DisagreementScorer (scoring), VotingEngine (voting).
No API key required for tests — all offline / no LLM calls.

## Common tasks

**Change which models the agents use:**
Edit `config/agents.yaml`. Use any model string from openrouter.ai/models.

**Switch to vote mode:**
In `config/default.yaml`, set `decision_mode: vote`. Judge mode is the default.

**Disable Mission Spec extraction:**
In `config/default.yaml`, set `mission_extractor.enabled: false`. Pipeline reverts to original behavior with no constraint extraction.

**Change Mission Extractor model:**
In `config/default.yaml`, set `mission_extractor.model` to any OpenRouter model string. Defaults to `google/gemini-2.0-flash-001` (fast, cheap).

**Add documents for agents to debate:**
Drop `.txt`, `.md`, `.pdf`, or `.csv` files into `data/`. They are loaded automatically.

**Toggle live web search:**
In `config/default.yaml`, set `web_search.enabled: true/false`. Uses Tavily by default (enabled).

**Change number of debate rounds:**
In `config/default.yaml`, set `debate.rounds: 3` (or any integer ≥ 1).

**Save output as JSON:**
`python -m app.cli -q "..." --output-json result.json`
The JSON output includes `mission_spec` (with evidence phrases) and `synthesis_grid` (with per-constraint scores and conviction weights) when judge mode is active.

**Activate the FastAPI server:**
Uncomment `app/server.py` and run `uvicorn app.server:app --reload`.
Add `fastapi` and `uvicorn` to requirements first.
