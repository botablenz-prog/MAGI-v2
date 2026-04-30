You are a senior AI systems engineer and product-minded Python architect.

I want to build a brand new project from scratch called MAGI.

Important constraints:
- This is a clean reimplementation inspired by earlier experimentation, not a modification of any GPL codebase.
- Do not assume any code from previous open-source repos should be copied.
- Design fresh code and structure from first principles.
- Prioritize clean architecture, configurability, and future productization.

Project concept:
MAGI is a multi-agent reasoning system inspired by Evangelion’s MAGI.
It should allow multiple AI agents to analyze the same question from different angles, debate or independently respond, and then produce:
- a final answer
- reasoning summary
- disagreement score
- minority report

Core product goals:
1. Multiple agents can use different models
2. Multiple agents can use different personas
3. Final decision mode should be configurable:
   - vote
   - judge
   - optional future hybrid modes
4. System should be easy to later attach to a cool UI
5. System should be cost-aware and configuration-driven

Tech goals:
- Python project
- modular architecture
- no hardcoded model names, token caps, or personas in core logic
- all runtime settings should come from config files
- support OpenRouter first
- use .env for API keys
- clean error handling
- clean JSON parsing and structured outputs
- designed so a frontend can later display each agent panel, final answer, disagreement score, and minority report

Please design and scaffold the project with these modules:

1. config/
   - runtime config for models, personas, token caps, debate mode, round count

2. magi/agents/
   - base agent abstraction
   - model client wrapper
   - persona handling

3. magi/core/
   - orchestration engine
   - debate loop
   - voting logic
   - judge logic
   - disagreement scoring
   - minority report generation

4. magi/providers/
   - OpenRouter client first
   - structured so other providers can be added later

5. magi/output/
   - output schemas
   - JSON cleaning/parsing
   - report generation

6. app/
   - CLI entry point first
   - easy to later connect to UI

Functional requirements:
- Support 3 agents initially
- Each agent can have:
  - name
  - role
  - persona
  - model
  - temperature
  - max_output_tokens
- A question is submitted once
- Agents either:
  - answer independently, then vote
  - or debate over multiple rounds, then judge/vote
- Final output should include:
  - question
  - each agent answer
  - final answer
  - final decision method
  - disagreement score
  - minority report
  - execution metadata (models used, round count, token settings if available)

Decision system requirements:
- voting mode:
  - agents produce structured answer objects
  - final answer selected by majority or answer clustering
- judge mode:
  - dedicated judge agent or judge model evaluates agent outputs
- keep these modes configurable from config, not hardcoded

Disagreement score:
- propose a practical first version
- start simple and robust
- for example semantic disagreement or answer divergence scoring
- explain tradeoffs

Minority report:
- preserve strongest dissenting answer or reasoning
- do not discard disagreement
- make it explicit in the final output

Output reliability:
- assume models may return invalid JSON
- include robust parsing/repair strategy
- use structured schemas where possible
- never use eval

Developer experience:
- make file structure clean
- write readable code with comments
- include type hints
- keep functions reasonably small
- avoid overengineering, but design for extensibility
- include a sample config and sample .env.example
- include a README with run instructions

Implementation approach:
1. First propose the architecture and file tree
2. Then generate the initial scaffold files
3. Then implement the core CLI workflow
4. Then implement vote mode
5. Then implement judge mode
6. Then add disagreement score and minority report
7. Then suggest next steps for UI

Important design philosophy:
- Architecture over hacks
- Config over hardcoding
- Reimplementation over copied legacy patterns
- Product-ready direction over demo-only code

Before writing code, the plan should include:
1. the proposed architecture
2. the main design choices
3. tradeoffs between vote-only vs judge mode
4. a recommended MVP scope