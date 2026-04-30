"""
app/ui.py

MAGI v2 — Chainlit "War Room" UI
"""

from __future__ import annotations

import asyncio
import copy
import os
import queue
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from dotenv import load_dotenv

import chainlit as cl
from chainlit.input_widget import Select, Slider, Switch

from magi.config_loader import load_config
from magi.core.orchestrator import MAGIOrchestrator
from magi.output.schemas import AgentResponse
from magi.providers.openrouter import OpenRouterProvider
from magi.tools.context_loader import ContextLoader

load_dotenv()

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

MODEL_LIST = [
    "openai/gpt-4o",
    "anthropic/claude-sonnet-4-6",
    "openai/gpt-4o-mini",
    "anthropic/claude-haiku-4-5-20251001",
    "deepseek/deepseek-chat",
    "google/gemini-2.0-flash-001",
]

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _score_label(score: float) -> str:
    if score < 0.15:
        return "Strong consensus"
    elif score < 0.40:
        return "Moderate agreement"
    elif score < 0.65:
        return "Notable divergence"
    else:
        return "Strong disagreement"


def _score_gauge(score: float) -> str:
    label = _score_label(score)
    icon = "🟢" if score < 0.40 else ("🟡" if score < 0.65 else "🔴")
    return f"{icon} **{score:.4f}** — {label}"


def _decode_decision(method: str) -> str:
    """Return a human-readable explanation of how the final answer was selected."""
    if method.startswith("vote:majority_cluster"):
        parts = method.split(":")[-1].split("/")
        n, total = parts[0], parts[1]
        if n == total:
            return f"No consensus — all {total} agents disagreed. Winner selected by highest confidence."
        return f"Majority vote — {n} of {total} agents agreed."
    if method.startswith("vote:top_confidence"):
        return "No consensus — tied clusters. Winner selected by highest agent confidence."
    if method.startswith("vote:solo"):
        return "Single valid response."
    if method.startswith("vote:fallback"):
        return "All agents failed to parse — fallback to first response."
    if method.startswith("judge:"):
        model = method.split(":", 1)[1]
        return f"Judge ({model}) synthesized all perspectives using Conviction Tax."
    return method


# ---------------------------------------------------------------------------
# Settings panel builder
# ---------------------------------------------------------------------------

async def _build_settings_panel(advanced: bool, current: dict) -> None:
    """Send (or rebuild) the ChatSettings panel. Preserves current values."""
    def _s(key, default):
        return current.get(key, default)

    basic_widgets = [
        Select(
            id="mode", label="Decision Mode",
            values=["judge", "vote"],
            initial_value=_s("mode", "judge"),
        ),
        Select(
            id="judge_model", label="Judge Model",
            values=MODEL_LIST,
            initial_value=_s("judge_model", "openai/gpt-4o"),
        ),
        Slider(
            id="debate_rounds", label="Debate Rounds",
            initial=int(_s("debate_rounds", 3)), min=1, max=5, step=1,
        ),
        Switch(
            id="web_search", label="Web Search",
            initial=bool(_s("web_search", True)),
        ),
        Switch(
            id="advanced_mode", label="Advanced Settings",
            initial=advanced,
        ),
    ]

    if not advanced:
        await cl.ChatSettings(basic_widgets).send()
        return

    advanced_widgets = [
        # Mission Extractor
        Switch(
            id="mission_extractor_enabled", label="Mission Extractor",
            initial=bool(_s("mission_extractor_enabled", True)),
        ),
        Select(
            id="mission_extractor_model", label="Extractor Model",
            values=MODEL_LIST,
            initial_value=_s("mission_extractor_model", "google/gemini-2.0-flash-001"),
        ),
        # Melchior
        Select(
            id="melchior_model", label="Melchior Model",
            values=MODEL_LIST,
            initial_value=_s("melchior_model", "deepseek/deepseek-chat"),
        ),
        Slider(
            id="melchior_temp", label="Melchior Temperature (x0.1)",
            initial=int(_s("melchior_temp", 4)), min=0, max=10, step=1,
        ),
        Slider(
            id="melchior_tokens", label="Melchior Max Tokens",
            initial=int(_s("melchior_tokens", 2048)), min=512, max=8192, step=256,
        ),
        # Balthasar
        Select(
            id="balthasar_model", label="Balthasar Model",
            values=MODEL_LIST,
            initial_value=_s("balthasar_model", "openai/gpt-4o-mini"),
        ),
        Slider(
            id="balthasar_temp", label="Balthasar Temperature (x0.1)",
            initial=int(_s("balthasar_temp", 6)), min=0, max=10, step=1,
        ),
        Slider(
            id="balthasar_tokens", label="Balthasar Max Tokens",
            initial=int(_s("balthasar_tokens", 2048)), min=512, max=8192, step=256,
        ),
        # Caspar
        Select(
            id="caspar_model", label="Caspar Model",
            values=MODEL_LIST,
            initial_value=_s("caspar_model", "google/gemini-2.0-flash-001"),
        ),
        Slider(
            id="caspar_temp", label="Caspar Temperature (x0.1)",
            initial=int(_s("caspar_temp", 8)), min=0, max=10, step=1,
        ),
        Slider(
            id="caspar_tokens", label="Caspar Max Tokens",
            initial=int(_s("caspar_tokens", 2048)), min=512, max=8192, step=256,
        ),
    ]

    await cl.ChatSettings(basic_widgets + advanced_widgets).send()


# ---------------------------------------------------------------------------
# Chat lifecycle — thin error-handling shells
# ---------------------------------------------------------------------------

@cl.on_chat_start
async def start() -> None:
    try:
        await _run_start()
    except Exception as exc:
        await cl.Message(
            content=f"⚠️ **Settings panel failed:** `{exc}`\n\nUsing YAML defaults."
        ).send()


@cl.on_settings_update
async def on_settings_update(settings: dict) -> None:
    prev_advanced = bool(cl.user_session.get("advanced_mode", False))
    curr_advanced = bool(settings.get("advanced_mode", False))
    cl.user_session.set("ui_settings", settings)
    if curr_advanced != prev_advanced:
        cl.user_session.set("advanced_mode", curr_advanced)
        await _build_settings_panel(curr_advanced, settings)


@cl.on_message
async def main(message: cl.Message) -> None:
    question = message.content.strip()
    if not question:
        return
    try:
        await _run_main(question)
    except Exception as exc:  # noqa: BLE001
        import traceback
        traceback.print_exc()  # Log full details to server stderr
        await cl.Message(
            content="⛔ **War Room error.** Check server logs for details."
        ).send()


# ---------------------------------------------------------------------------
# Implementation functions
# ---------------------------------------------------------------------------

async def _run_start() -> None:
    await _build_settings_panel(False, {})
    cl.user_session.set("advanced_mode", False)

    _, doc_names = ContextLoader.load()
    docs_str = ", ".join(f"`{n}`" for n in doc_names) if doc_names else "*none*"

    await cl.Message(
        content=(
            "## MAGI v2 — War Room\n\n"
            "Agents: **Melchior** (science) · **Balthasar** (strategy) · **Caspar** (creative)\n\n"
            f"Data files loaded: {docs_str}\n\n"
            "Adjust settings above, then type your question. "
            "Enable **Advanced Settings** to configure per-agent models and parameters."
        )
    ).send()


async def _run_main(question: str) -> None:
    # Acknowledge immediately
    await cl.Message(
        content=(
            f"**MAGI War Room activated.**\n\n"
            f"> {question[:120]}{'…' if len(question) > 120 else ''}"
        )
    ).send()

    raw = cl.user_session.get("ui_settings")
    settings: dict = raw if isinstance(raw, dict) else {}
    advanced = bool(cl.user_session.get("advanced_mode", False))

    # Build config with UI overrides
    config = load_config()
    config.decision_mode = settings.get("mode", config.decision_mode)
    config.judge.model = settings.get("judge_model", config.judge.model)
    config.judge.enabled = config.decision_mode == "judge"
    config.debate.rounds = int(settings.get("debate_rounds", config.debate.rounds))
    config.web_search.enabled = bool(settings.get("web_search", config.web_search.enabled))

    # Advanced overrides — only applied when Advanced Settings is ON
    if advanced:
        config.mission_extractor.enabled = bool(
            settings.get("mission_extractor_enabled", config.mission_extractor.enabled)
        )
        config.mission_extractor.model = settings.get(
            "mission_extractor_model", config.mission_extractor.model
        )
        name_map = {a.name.lower(): a for a in config.agents}
        for aname in ["melchior", "balthasar", "caspar"]:
            cfg = name_map.get(aname)
            if cfg:
                cfg.model = settings.get(f"{aname}_model", cfg.model)
                temp_raw = settings.get(f"{aname}_temp", int(cfg.temperature * 10))
                cfg.temperature = float(temp_raw) / 10.0
                cfg.max_output_tokens = int(settings.get(f"{aname}_tokens", cfg.max_output_tokens))

    api_key = os.environ.get("OPENROUTER_API_KEY", "")
    provider = OpenRouterProvider(api_key=api_key)
    orchestrator = MAGIOrchestrator(copy.deepcopy(config), provider)

    event_q: queue.Queue = queue.Queue()

    def progress_callback(event: str, name: str, role: str | None, data=None) -> None:
        event_q.put((event, name, role, data))

    # Build TaskList
    task_list = cl.TaskList()
    task_list.status = "Starting..."
    await task_list.send()

    agent_tasks: dict[str, cl.Task] = {}

    if config.mission_extractor.enabled:
        t = cl.Task(title="Mission Extractor", status=cl.TaskStatus.READY)
        await task_list.add_task(t)
        agent_tasks["__mission__"] = t

    if config.web_search.enabled:
        t = cl.Task(title="Web Search", status=cl.TaskStatus.READY)
        await task_list.add_task(t)
        agent_tasks["__search__"] = t

    for agent_cfg in config.agents:
        t = cl.Task(
            title=f"{agent_cfg.name} ({agent_cfg.role})",
            status=cl.TaskStatus.READY,
        )
        await task_list.add_task(t)
        agent_tasks[agent_cfg.name] = t
    await task_list.send()

    # Run orchestrator in thread
    run_task: asyncio.Task = asyncio.create_task(
        asyncio.to_thread(orchestrator.run, question, progress_callback)
    )

    failed_agents: list[str] = []

    while not run_task.done():
        drained = False
        while True:
            try:
                event, name, role, data = event_q.get_nowait()
                drained = True
            except queue.Empty:
                break

            if event == "mission_start":
                t = agent_tasks.get("__mission__")
                if t:
                    t.status = cl.TaskStatus.RUNNING
                    task_list.status = "Extracting constraints..."
                    await task_list.send()

            elif event == "mission_done":
                t = agent_tasks.get("__mission__")
                if t:
                    t.status = cl.TaskStatus.DONE
                    await task_list.send()

            elif event == "search_start":
                t = agent_tasks.get("__search__")
                if t:
                    t.status = cl.TaskStatus.RUNNING
                    task_list.status = "Searching the web..."
                    await task_list.send()

            elif event == "search_done":
                t = agent_tasks.get("__search__")
                if t:
                    t.status = cl.TaskStatus.DONE
                    await task_list.send()

            elif event == "round_start":
                current_round = int(name)
                task_list.status = f"⚔️ Round {current_round} / {config.debate.rounds} — Agents deliberating..."
                for t in agent_tasks.values():
                    if t.status != cl.TaskStatus.DONE:
                        t.status = cl.TaskStatus.READY
                await task_list.send()

            elif event == "agent_start":
                t = agent_tasks.get(name)
                if t:
                    t.status = cl.TaskStatus.RUNNING
                    await task_list.send()

            elif event == "agent_done":
                resp: AgentResponse = data
                t = agent_tasks.get(name)
                if t:
                    t.status = cl.TaskStatus.DONE if resp.parse_success else cl.TaskStatus.FAILED
                    if not resp.parse_success:
                        failed_agents.append(name)
                    await task_list.send()

            elif event == "judge_start":
                jt = cl.Task(title=f"Judge: {name}", status=cl.TaskStatus.RUNNING)
                await task_list.add_task(jt)
                agent_tasks["__judge__"] = jt
                task_list.status = "⚖️ Judge synthesizing verdict..."
                await task_list.send()

            elif event == "judge_done":
                jt = agent_tasks.get("__judge__")
                if jt:
                    jt.status = cl.TaskStatus.DONE
                    await task_list.send()

        if not drained:
            await asyncio.sleep(0.05)

    # Drain remaining events
    while not event_q.empty():
        try:
            event, name, role, data = event_q.get_nowait()
            if event == "agent_done":
                resp: AgentResponse = data
                t = agent_tasks.get(name)
                if t:
                    t.status = cl.TaskStatus.DONE if resp.parse_success else cl.TaskStatus.FAILED
                    if not resp.parse_success:
                        failed_agents.append(name)
                    await task_list.send()
            elif event == "judge_done":
                jt = agent_tasks.get("__judge__")
                if jt:
                    jt.status = cl.TaskStatus.DONE
                    await task_list.send()
        except queue.Empty:
            break

    try:
        result, loaded_docs = await run_task
    except Exception as exc:
        task_list.status = "Failed"
        await task_list.send()
        await cl.Message(content=f"⛔ **MAGI run failed:** {exc}").send()
        provider.close()
        return
    finally:
        provider.close()

    task_list.status = "Complete"
    await task_list.send()

    # Parse failures
    for agent_name in failed_agents:
        await cl.Message(
            content=f"⚠️ **{agent_name}** failed to parse its response. "
                    "Raw output was preserved but the answer may be incomplete.",
        ).send()

    # Mission Spec callout
    if result.mission_spec:
        spec = result.mission_spec
        lines = ["### 🎯 Mission Constraints Extracted", "", f"*{spec.constraints_summary}*", ""]
        for c in spec.decision_constraints:
            ev = f' *(from: "{c.evidence}")*' if c.evidence else ""
            lines.append(f"- **[{c.type}]** {c.value}{ev}")
        for c in spec.output_requirements:
            ev = f' *(from: "{c.evidence}")*' if c.evidence else ""
            lines.append(f"- **[required output]** {c.value}{ev}")
        for c in spec.other_constraints:
            lines.append(f"- {c.value}")
        await cl.Message(content="\n".join(lines)).send()

    # Build synthesis grid lookup for compliance display
    grid_lookup = (
        {row.agent_name: row for row in result.synthesis_grid}
        if result.synthesis_grid else {}
    )

    # Debate Timeline — show all rounds before agent panels (only when >1 round ran)
    if result.debate_history:
        timeline_lines = ["### Debate Timeline", ""]
        for round_idx, round_resps in enumerate(result.debate_history, 1):
            is_final = round_idx == len(result.debate_history)
            round_label = f"**Round {round_idx}**" + (" *(final)*" if is_final else "")
            timeline_lines.append(round_label)
            for resp in round_resps:
                excerpt = (resp.answer[:200] + "…") if len(resp.answer) > 200 else resp.answer
                timeline_lines.append(f"- **{resp.agent_name}:** {excerpt}")
            timeline_lines.append("")
        await cl.Message(content="\n".join(timeline_lines)).send()

    # Agent response panels (final round)
    for resp in result.agent_responses:
        status_icon = "✅" if resp.parse_success else "⚠️"
        if resp.revised_confidence is not None:
            conf_str = (
                f" · confidence: {resp.confidence:.0%} → {resp.revised_confidence:.0%}"
                " *(conviction adjusted)*"
            )
        elif resp.confidence is not None:
            conf_str = f" · confidence: {resp.confidence:.0%}"
        else:
            conf_str = ""
        grid_row = grid_lookup.get(resp.agent_name)
        compliance_str = f" · **{grid_row.overall_compliance_score:.0%}**" if grid_row else ""
        lines = [
            f"{status_icon} **{resp.agent_name}** ({resp.role}){conf_str}{compliance_str}",
            "",
            resp.answer,
        ]
        if resp.reasoning:
            lines += ["", f"*{resp.reasoning}*"]
        lines += ["", f"*model: {resp.model}*"]
        await cl.Message(content="\n".join(lines)).send()

    # Synthesis Grid
    if result.synthesis_grid:
        rows = [
            "| Agent | Recommendation | Timing | Compliance | Conviction |",
            "|-------|---------------|--------|------------|------------|",
        ]
        for row in result.synthesis_grid:
            rec = (row.recommendation[:40] + "…") if len(row.recommendation) > 40 else row.recommendation
            rows.append(
                f"| **{row.agent_name}** | {rec} | {row.timing_fit} "
                f"| {row.overall_compliance_score:.0%} | {row.conviction_weight:.2f} |"
            )
        await cl.Message(content="### Synthesis Grid\n\n" + "\n".join(rows)).send()

    # Disagreement gauge
    score = max(0.0, result.disagreement_score)
    gauge = _score_gauge(score)
    decision_explanation = _decode_decision(result.decision_method)

    # Final verdict
    await cl.Message(
        content=(
            f"## Final Verdict\n\n"
            f"{result.final_answer}\n\n"
            f"---\n"
            f"**Disagreement Score:** {gauge}  \n"
            f"*{decision_explanation}*"
        )
    ).send()

    # Minority report
    if result.minority_report:
        mr = result.minority_report
        lines = [f"### ⚠️ Dissenting Opinion — {mr.agent_name}", "", mr.answer]
        if mr.reasoning:
            lines += ["", f"*{mr.reasoning}*"]
        lines += ["", f"_{mr.dissent_basis}_"]
        await cl.Message(content="\n".join(lines)).send()
    else:
        await cl.Message(
            content="*Minority report: none — consensus too high for meaningful dissent.*"
        ).send()

    # Full Report — copyable summary of all key results
    report_parts = [
        f"# MAGI Report",
        f"**Question:** {result.question}",
    ]
    if result.mission_spec:
        report_parts.append(f"**Constraints:** {result.mission_spec.constraints_summary}")
    report_parts.append("")
    for resp in result.agent_responses:
        conf = f" ({resp.confidence:.0%})" if resp.confidence is not None else ""
        grid_row = grid_lookup.get(resp.agent_name)
        comp = f" · {grid_row.overall_compliance_score:.0%}" if grid_row else ""
        answer_preview = (resp.answer[:300] + "…") if len(resp.answer) > 300 else resp.answer
        report_parts.append(f"**{resp.agent_name}{conf}{comp}:** {answer_preview}")
    report_parts.append("")
    verdict_preview = (result.final_answer[:400] + "…") if len(result.final_answer) > 400 else result.final_answer
    report_parts.append(f"**Final Verdict:** {verdict_preview}")
    report_parts.append(f"*{decision_explanation}*")
    if result.minority_report:
        mr = result.minority_report
        dissent_preview = (mr.answer[:200] + "…") if len(mr.answer) > 200 else mr.answer
        report_parts.append(f"\n**Dissent ({mr.agent_name}):** {dissent_preview}")

    await cl.Message(content="---\n📋 **Full Report**\n\n" + "\n\n".join(report_parts)).send()

    await cl.Message(
        content="*Open-source project by Botable — truth through dissent*",
    ).send()
