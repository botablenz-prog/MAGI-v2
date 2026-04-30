# MAGI v2

A multi-agent reasoning system inspired by Evangelion's MAGI supercomputers.

Three AI agents — **Melchior** (scientific analyst), **Balthasar** (strategic advisor), and **Caspar** (creative synthesizer) — each analyze the same question using different models and perspectives. They debate across multiple rounds, then a dedicated judge synthesizes a final answer.

Output includes:
- **Final answer** — synthesized by a judge model with constraint-aware scoring
- **Disagreement score** — how much the agents diverged (0.0–1.0)
- **Minority report** — the best substantive dissenting view

---

## Prerequisites

- Python 3.11+
- An [OpenRouter](https://openrouter.ai/keys) API key (required — routes all agent and judge calls)
- A [Tavily](https://tavily.com) API key (optional — for live web search; DuckDuckGo works without a key)

---

## Installation

**Option A — pip (recommended)**

```bash
git clone https://github.com/botablenz-prog/magi-v2.git
cd magi-v2
pip install -r requirements.txt
```

**Option B — editable install (for development)**

```bash
pip install -e ".[semantic]"
```

**Windows — one-click setup**

Double-click `setup.bat`. It creates a virtual environment and installs all dependencies.

---

## Configuration

```bash
# 1. Copy the environment template and fill in your keys
cp .env.example .env
```

Edit `.env`:

```
OPENROUTER_API_KEY=sk-or-v1-your-key-here

# Optional — only needed if web_search.provider = "tavily"
TAVILY_API_KEY=tvly-your-key-here
```

Key config files (no code changes needed):

| File | Controls |
|---|---|
| `config/default.yaml` | Decision mode, debate rounds, web search, judge model |
| `config/agents.yaml` | Agent names, models, personas, temperatures |

---

## Running

**CLI**

```bash
python -m app.cli --question "Your question here"
```

**Windows interactive menu**

Double-click `MAGI.bat` for a guided menu.

**Web UI (Chainlit)**

```bash
chainlit run app/ui.py --port 7860
```

Then open `http://localhost:7860` in your browser.

> On Windows, `MAGI.bat` → option 3 does this automatically.
> Omit `--port 7860` to use Chainlit's default port (8000).

---

## CLI options

```
python -m app.cli --question "..." [options]

Options:
  --question, -q TEXT    The question to ask (required)
  --config DIR           Path to config directory (default: config/)
  --mode {vote,judge}    Override decision mode from config
  --output-json FILE     Write full JSON result to file
  --json-only            Skip terminal output; emit JSON only
```

### Examples

```bash
# Default (judge mode, 3 debate rounds)
python -m app.cli -q "Should we colonize Mars?"

# Override to vote mode
python -m app.cli -q "Is remote work more productive?" --mode vote

# Save full result to file
python -m app.cli -q "Will AI replace software engineers?" --output-json result.json

# JSON output only (for piping or API use)
python -m app.cli -q "Is nuclear energy safe?" --json-only
```

---

## Decision modes

| Mode | How it works | Best for |
|---|---|---|
| `judge` | A dedicated model scores each agent against extracted constraints and selects the best answer | Open-ended, analytical, nuanced questions |
| `vote` | Agents answer independently; majority cluster wins | Factual, binary, classification questions |

Default is `judge`. Change in `config/default.yaml` or pass `--mode vote`.

---

## Debate

By default, agents answer independently in Round 1, then see each other's responses in Rounds 2 and 3 and may revise. Each agent only sees *other* agents' prior responses — not their own. Debate is enabled with 3 rounds by default.

Change in `config/default.yaml`:

```yaml
debate:
  enabled: true
  rounds: 3   # set to 1 to disable multi-round debate
```

---

## Web search

Live web search is enabled by default using Tavily. Agents receive the same search results as grounding before they answer.

```yaml
# config/default.yaml
web_search:
  enabled: true
  provider: "tavily"     # or "duckduckgo" (no API key required)
  max_results: 3
```

To use DuckDuckGo instead (no API key), set `provider: "duckduckgo"`.
To disable web search entirely, set `enabled: false`.

---

## Adding documents

Drop `.txt`, `.md`, `.csv`, or `.pdf` files into the `data/` folder. All agents read them as shared grounding material before debating. Files are capped at 8,000 characters each. PDF support requires `pip install pypdf`.

---

## Agents

| Agent | Model | Role | Temp |
|---|---|---|---|
| Melchior | deepseek/deepseek-chat-v3 | scientific_analyst | 0.4 |
| Balthasar | openai/gpt-4o-mini | strategic_advisor | 0.6 |
| Caspar | google/gemini-2.0-flash-001 | creative_synthesizer | 0.8 |
| Judge | openai/gpt-4o | — | 0.2 |

All models are configurable in `config/agents.yaml`. Use any model string from [openrouter.ai/models](https://openrouter.ai/models).

---

## Disagreement score

| Range | Meaning |
|---|---|
| 0.00–0.15 | Strong consensus |
| 0.16–0.40 | Moderate agreement |
| 0.41–0.65 | Notable divergence |
| 0.66–1.00 | Strong disagreement |

When the score is high, the minority report is most valuable.

---

## Output structure (JSON)

```json
{
  "question": "...",
  "mission_spec": {
    "constraints_summary": "3-month horizon, max $10k budget",
    "decision_constraints": [...],
    "output_requirements": [...]
  },
  "agent_responses": [
    {
      "agent_name": "Melchior",
      "model": "deepseek/deepseek-chat-v3",
      "role": "scientific_analyst",
      "answer": "...",
      "reasoning": "...",
      "confidence": 0.85,
      "parse_success": true
    }
  ],
  "synthesis_grid": [
    {
      "agent_name": "Melchior",
      "recommendation": "...",
      "timing_fit": "Strong",
      "overall_compliance_score": 0.9,
      "conviction_weight": 0.65
    }
  ],
  "final_answer": "...",
  "decision_method": "judge:openai/gpt-4o",
  "disagreement_score": 0.42,
  "minority_report": {
    "agent_name": "Caspar",
    "answer": "...",
    "reasoning": "...",
    "dissent_basis": "..."
  },
  "metadata": {
    "timestamp": "2025-01-01T12:00:00Z",
    "decision_mode": "judge",
    "debate_rounds": 3,
    "models_used": ["deepseek/deepseek-chat-v3", "openai/gpt-4o-mini", "google/gemini-2.0-flash-001"],
    "provider": "openrouter",
    "total_agents": 3
  }
}
```

---

## Project structure

```
config/          Runtime configuration (YAML) — no hardcoded settings
app/             CLI, Chainlit web UI, FastAPI server stub
magi/
  agents/        Agent abstraction and persona building
  core/          Orchestrator, voting, judge, debate, scoring, minority report
  providers/     OpenRouter HTTP client (add new providers here)
  output/        Pydantic schemas, JSON parser, report formatter
  tools/         Context loader (data/ folder), web search
data/            Drop documents here — all agents read them as grounding
tests/           Unit tests (no API key required)
```

---

## Adding a new provider

Create `magi/providers/yourprovider.py` implementing `BaseProvider`:

```python
from magi.providers.base import BaseProvider, CompletionRequest, CompletionResponse

class YourProvider(BaseProvider):
    def complete(self, request: CompletionRequest) -> CompletionResponse:
        ...
    def is_available(self) -> bool:
        ...
```

No other files need to change.

---

## Running tests

```bash
pytest tests/
```

Tests cover: JSON parser, disagreement scorer, voting engine. No API key required — all offline.

---

## Uninstall

**Windows**

Double-click `uninstall.bat`. It removes the virtual environment and prompts whether to delete your `.env` file. Then delete the project folder manually.

**Mac / Linux**

```bash
rm -rf .venv/
rm .env          # contains your API keys — delete when no longer needed
cd ..
rm -rf "MAGI v2"
```

---

## Security

See [SECURITY.md](SECURITY.md) for known limitations, prompt injection surface, and responsible use guidelines.

MAGI is designed for local, single-user use. Do not expose the web UI to the public internet without adding authentication.

---

## License

Apache 2.0 — see [LICENSE](LICENSE).

---

Open-source project by Botable — truth through dissent
