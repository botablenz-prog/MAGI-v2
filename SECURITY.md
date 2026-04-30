# Security

## Reporting a vulnerability

If you discover a security vulnerability, please open a GitHub issue marked **[SECURITY]** or contact the maintainer directly. Do not disclose critical issues publicly until a fix is available.

---

## Known limitations and design boundaries

MAGI v2 is a **local CLI tool and personal web UI**. It is not designed or hardened for multi-tenant deployments, public-facing APIs, or untrusted user input at scale. The following limitations are known and intentional for the current scope:

### Prompt injection surface

All three agents, the judge, and the mission extractor receive user-controlled input (the question) as part of their LLM prompts. While questions are sanitized (format-string metacharacters stripped, length capped, delimited with `[USER QUESTION]` markers), prompt injection in LLM systems cannot be fully eliminated. A sufficiently crafted question may still influence agent behavior.

**Mitigations in place:**
- Question delimited and stripped before interpolation in `mission.py` and `judge.py`
- Web search results sanitized (newlines stripped, fields truncated) before injection into system prompts

**Not mitigated (out of scope for CLI use):**
- Cross-agent debate injection: agent answers fed into subsequent debate rounds are not re-sanitized. A compromised or manipulated agent response could influence peers.

### Self-hosted use only

This tool is intended for self-hosted, single-user use. It does not include:
- Authentication or authorization
- Rate limiting on API calls
- Multi-tenant session isolation
- Input validation beyond length limits

Do not expose `app/ui.py` (Chainlit) or `app/server.py` (FastAPI stub) to the public internet without adding authentication and rate limiting.

### API key handling

- API keys (`OPENROUTER_API_KEY`, `TAVILY_API_KEY`) are loaded from `.env` at runtime.
- `.env` is gitignored. **Never commit your `.env` file.**
- If keys are accidentally committed, rotate them immediately — git history retains secrets even after removal.

### File loading (`data/` folder)

- Only `.txt`, `.md`, `.csv`, and `.pdf` files are loaded. No code is executed.
- Files over 50 MB are skipped.
- Files are read from the `data/` folder relative to the working directory. Do not symlink untrusted paths into `data/`.

### Dependency security

Run `pip-audit -r requirements.txt` periodically to check for known CVEs in dependencies. Run `pip-licenses` to verify no copyleft-licensed packages have been introduced.

---

## What this tool does with your data

- Questions and document content are sent to third-party LLM providers (OpenRouter-routed models).
- Web search queries are sent to Tavily or DuckDuckGo.
- No data is stored or logged by this tool beyond what your terminal shows.
- Refer to the terms of service of each provider for their data handling policies.
