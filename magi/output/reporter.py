"""
magi/output/reporter.py

ReportFormatter: render a MAGIResult as terminal output or structured JSON.

Terminal output uses `rich` for color and formatting if available,
falling back to plain text if not installed.

.to_json() returns a plain dict suitable for API responses or file output.
"""

from __future__ import annotations

from typing import Any

from magi.output.schemas import MAGIResult


# Disagreement score thresholds for color / label
def _score_label(score: float) -> str:
    if score < 0.15:
        return "Strong consensus"
    elif score < 0.40:
        return "Moderate agreement"
    elif score < 0.65:
        return "Notable divergence"
    else:
        return "Strong disagreement"


class ReportFormatter:

    def __init__(self, result: MAGIResult) -> None:
        self.result = result

    # ------------------------------------------------------------------
    # Terminal output
    # ------------------------------------------------------------------

    def to_terminal(self, show_rounds: bool = False) -> None:
        """Print a rich formatted report to stdout."""
        try:
            self._to_terminal_rich(show_rounds=show_rounds)
        except ImportError:
            self._to_terminal_plain(show_rounds=show_rounds)

    def _to_terminal_rich(self, show_rounds: bool = False) -> None:
        from rich.console import Console
        from rich.panel import Panel
        from rich.table import Table
        from rich import box

        console = Console(highlight=False, emoji=False)
        r = self.result

        # Header
        console.print()
        console.print(Panel(
            f"[bold cyan]{r.question}[/bold cyan]",
            title="[bold white]MAGI - Question[/bold white]",
            border_style="cyan",
        ))

        # Mission Spec panel (when constraints were extracted)
        if r.mission_spec:
            spec = r.mission_spec
            lines = []
            for c in spec.decision_constraints:
                ev = f'  [dim][evidence: "{c.evidence}"][/dim]' if c.evidence else ""
                lines.append(f"[bold]{c.type}:[/bold] {c.value}{ev}")
            if spec.output_requirements:
                req_vals = " · ".join(c.value for c in spec.output_requirements)
                lines.append(f"[bold]Required sections:[/bold] {req_vals}")
            for c in spec.other_constraints:
                lines.append(f"[bold]Constraint:[/bold] {c.value}")
            if lines:
                console.print(Panel(
                    "\n".join(lines),
                    title="[bold magenta]Mission Spec[/bold magenta]",
                    border_style="magenta",
                ))

        # Intermediate debate rounds (only when --show-rounds is set)
        if show_rounds and r.debate_history and len(r.debate_history) > 1:
            intermediate = r.debate_history[:-1]  # final round already shown below
            total = len(r.debate_history)
            for round_idx, round_resps in enumerate(intermediate, 1):
                lines = []
                for resp in round_resps:
                    status = "[green]✓[/green]" if resp.parse_success else "[red]✗[/red]"
                    excerpt = resp.answer[:300] + "…" if len(resp.answer) > 300 else resp.answer
                    lines.append(f"{status} [bold]{resp.agent_name}[/bold]: {excerpt}")
                    if resp.reasoning:
                        lines.append(f"  [dim]{resp.reasoning[:200]}{'…' if len(resp.reasoning) > 200 else ''}[/dim]")
                console.print(Panel(
                    "\n".join(lines),
                    title=f"[dim]Round {round_idx} of {total}[/dim]",
                    border_style="dim",
                ))

        # Agent panels (final round)
        for resp in r.agent_responses:
            status = "[green]OK[/green]" if resp.parse_success else "[red]FAIL[/red]"
            conf_str = f"  confidence: {resp.confidence:.0%}" if resp.confidence is not None else ""
            content = (
                f"[yellow]{resp.answer}[/yellow]\n\n"
                + (f"[dim]{resp.reasoning}[/dim]\n" if resp.reasoning else "")
                + f"\n[dim]model: {resp.model}{conf_str}[/dim]"
            )
            console.print(Panel(
                content,
                title=f"{status} [bold]{resp.agent_name}[/bold] [dim]({resp.role})[/dim]",
                border_style="blue",
            ))

        # Synthesis grid (judge mode with mission spec)
        if r.synthesis_grid:
            grid_table = Table(
                title="Synthesis Grid",
                box=box.SIMPLE_HEAVY,
                show_header=True,
                header_style="bold",
            )
            grid_table.add_column("Agent", style="bold")
            grid_table.add_column("Recommendation")
            grid_table.add_column("Timing Fit")
            grid_table.add_column("Compliance")
            grid_table.add_column("Conviction")
            grid_table.add_column("Notes", style="dim")

            for row in r.synthesis_grid:
                timing_color = {
                    "Strong": "green", "Moderate": "yellow",
                    "Weak": "red", "Mismatched": "red",
                }.get(row.timing_fit, "white")
                cs_pct = row.overall_compliance_score
                compliance_color = "green" if cs_pct >= 0.75 else ("yellow" if cs_pct >= 0.45 else "red")
                w = row.conviction_weight
                weight_color = "green" if w >= 0.6 else ("yellow" if w >= 0.3 else "red")

                # Summarise constraint scores
                notes = "; ".join(
                    f"{cs.constraint_type}: {cs.score}/10"
                    for cs in row.constraint_scores
                ) if row.constraint_scores else ""

                grid_table.add_row(
                    row.agent_name,
                    row.recommendation[:40] + "…" if len(row.recommendation) > 40 else row.recommendation,
                    f"[{timing_color}]{row.timing_fit}[/{timing_color}]",
                    f"[{compliance_color}]{cs_pct:.0%}[/{compliance_color}]",
                    f"[{weight_color}]{w:.2f}[/{weight_color}]",
                    notes,
                )
            console.print(grid_table)

        # Final answer
        console.print(Panel(
            f"[bold green]{r.final_answer}[/bold green]",
            title=f"[bold white]Final Answer[/bold white]  [dim]({r.decision_method})[/dim]",
            border_style="green",
        ))

        # Disagreement score
        score = max(0.0, r.disagreement_score)
        label = _score_label(score)
        color = "green" if score < 0.40 else ("yellow" if score < 0.65 else "red")
        console.print(
            f"\n  Disagreement score: [{color}]{score:.4f}[/{color}]  "
            f"[dim]({label})[/dim]"
        )

        # Minority report
        if r.minority_report:
            mr = r.minority_report
            console.print(Panel(
                f"[italic]{mr.answer}[/italic]\n\n"
                + (f"[dim]{mr.reasoning}[/dim]\n" if mr.reasoning else "")
                + f"\n[dim]{mr.dissent_basis}[/dim]",
                title=f"[bold yellow]Minority Report[/bold yellow] - {mr.agent_name}",
                border_style="yellow",
            ))
        else:
            console.print("  [dim]Minority report: none (consensus too high)[/dim]")

        # Metadata
        console.print(
            f"\n  [dim]Run at {r.metadata.timestamp.strftime('%Y-%m-%d %H:%M:%S UTC')} | "
            f"Provider: {r.metadata.provider} | "
            f"Models: {', '.join(r.metadata.models_used)}[/dim]"
        )
        console.print("  [dim italic]Open-source project by Botable — truth through dissent[/dim italic]\n")

    def _to_terminal_plain(self, show_rounds: bool = False) -> None:
        r = self.result
        sep = "=" * 60

        print(f"\n{sep}")
        print(f"QUESTION: {r.question}")
        print(sep)

        if r.mission_spec:
            spec = r.mission_spec
            print(f"\nMISSION SPEC: {spec.constraints_summary}")
            for c in spec.decision_constraints:
                ev = f' [evidence: "{c.evidence}"]' if c.evidence else ""
                print(f"  {c.type}: {c.value}{ev}")
            if spec.output_requirements:
                print(f"  Required: {', '.join(c.value for c in spec.output_requirements)}")

        if show_rounds and r.debate_history and len(r.debate_history) > 1:
            intermediate = r.debate_history[:-1]
            total = len(r.debate_history)
            for round_idx, round_resps in enumerate(intermediate, 1):
                print(f"\n--- Round {round_idx} of {total} ---")
                for resp in round_resps:
                    ok = "OK" if resp.parse_success else "FAIL"
                    excerpt = resp.answer[:300] + "…" if len(resp.answer) > 300 else resp.answer
                    print(f"  [{resp.agent_name} / {ok}] {excerpt}")
                    if resp.reasoning:
                        snippet = resp.reasoning[:200] + ("…" if len(resp.reasoning) > 200 else "")
                        print(f"    Reasoning: {snippet}")

        for resp in r.agent_responses:
            ok = "OK" if resp.parse_success else "FAILED"
            print(f"\n[{resp.agent_name} / {resp.role}] ({ok})")
            print(f"  Answer: {resp.answer}")
            if resp.reasoning:
                print(f"  Reasoning: {resp.reasoning}")
            if resp.confidence is not None:
                print(f"  Confidence: {resp.confidence:.0%}")
            print(f"  Model: {resp.model}")

        if r.synthesis_grid:
            print(f"\nSYNTHESIS GRID:")
            for row in r.synthesis_grid:
                print(f"  {row.agent_name}: {row.recommendation[:60]}")
                print(f"    Timing: {row.timing_fit} | Compliance: {row.overall_compliance_score:.0%} | Conviction: {row.conviction_weight:.2f}")
                for cs in row.constraint_scores:
                    print(f"    [{cs.constraint_type}] {cs.score}/10: {cs.notes}")

        print(f"\n{sep}")
        print(f"FINAL ANSWER ({r.decision_method}):")
        print(f"  {r.final_answer}")

        score = max(0.0, r.disagreement_score)
        print(f"\nDisagreement score: {score:.4f} ({_score_label(score)})")

        if r.minority_report:
            mr = r.minority_report
            print(f"\nMINORITY REPORT — {mr.agent_name}:")
            print(f"  {mr.answer}")
            if mr.reasoning:
                print(f"  Reasoning: {mr.reasoning}")
            print(f"  [{mr.dissent_basis}]")
        else:
            print("\nMinority report: none (consensus too high)")

        print(
            f"\nRun at {r.metadata.timestamp.strftime('%Y-%m-%d %H:%M:%S UTC')} | "
            f"Provider: {r.metadata.provider}"
        )
        print(sep)
        print("\nOpen-source project by Botable — truth through dissent\n")

    # ------------------------------------------------------------------
    # JSON output (for API / file / frontend)
    # ------------------------------------------------------------------

    def to_json(self, indent: int = 2) -> str:
        """Return the full MAGIResult as a JSON string."""
        return self.result.model_dump_json(indent=indent)

    def to_dict(self) -> dict[str, Any]:
        """Return the full MAGIResult as a plain dict."""
        return self.result.model_dump()
