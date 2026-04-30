"""
app/cli.py

MAGI CLI entry point.

Usage:
    python -m app.cli --question "Should we colonize Mars?"
    python -m app.cli --question "..." --config path/to/config/
    python -m app.cli --question "..." --mode judge
    python -m app.cli --question "..." --output-json result.json

Environment:
    Set OPENROUTER_API_KEY in .env (or export in shell).
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from dotenv import load_dotenv

# Load .env before anything else touches env vars
load_dotenv()

from magi.config_loader import load_config
from magi.core.orchestrator import MAGIOrchestrator
from magi.output.reporter import ReportFormatter
from magi.providers.openrouter import OpenRouterProvider
from magi.tools.context_loader import ContextLoader


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="magi",
        description="MAGI — Multi-Agent Reasoning System",
    )
    parser.add_argument(
        "--question", "-q",
        default=None,
        help="The question to put to all agents.",
    )
    parser.add_argument(
        "--config",
        default=None,
        metavar="DIR",
        help="Path to config directory (default: project config/).",
    )
    parser.add_argument(
        "--mode",
        choices=["vote", "judge"],
        default=None,
        help="Override decision_mode from config.",
    )
    parser.add_argument(
        "--output-json",
        metavar="FILE",
        default=None,
        help="Write full JSON result to FILE in addition to terminal output.",
    )
    parser.add_argument(
        "--json-only",
        action="store_true",
        help="Skip terminal output; only emit JSON (to stdout or --output-json FILE).",
    )
    parser.add_argument(
        "--check-models",
        action="store_true",
        help="Validate all configured model IDs against OpenRouter and exit.",
    )
    parser.add_argument(
        "--show-rounds",
        action="store_true",
        help="Print each intermediate debate round before the final answer.",
    )
    return parser


def _check_models(provider: "OpenRouterProvider", config) -> bool:
    """Validate all configured model IDs. Returns True if all are valid."""
    all_models: list[str] = [a.model for a in config.agents]
    if config.judge.enabled:
        all_models.append(config.judge.model)
    if config.mission_extractor.enabled:
        all_models.append(config.mission_extractor.model)

    print("[MAGI] Checking model availability on OpenRouter...")
    invalid = provider.validate_models(all_models)

    if invalid is None:
        print("[MAGI] Could not reach OpenRouter to validate models (check network).")
        return True  # non-blocking — let the run attempt anyway

    if not invalid:
        print(f"[MAGI] All {len(all_models)} configured model(s) are available.")
        return True

    for model, suggestions in invalid.items():
        msg = f"\n  MISSING  '{model}'"
        if suggestions:
            msg += f"\n           Closest match: {suggestions[0]}"
            if len(suggestions) > 1:
                msg += f"  (also: {', '.join(suggestions[1:])})"
        msg += "\n           Update config/agents.yaml or config/default.yaml."
        print(msg, file=sys.stderr)

    print(
        f"\n[MAGI] {len(invalid)} model(s) not found. "
        "Browse available models at: https://openrouter.ai/models",
        file=sys.stderr,
    )
    return False


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if not args.check_models and not args.question:
        parser.error("--question / -q is required (or use --check-models to validate config)")

    # Load and optionally override config
    try:
        config = load_config(args.config)
    except (FileNotFoundError, Exception) as exc:
        print(f"[MAGI] Config error: {exc}", file=sys.stderr)
        return 1

    if args.mode:
        config.decision_mode = args.mode
        if args.mode == "judge":
            config.judge.enabled = True

    # Build provider
    try:
        provider = OpenRouterProvider.from_env()
    except ValueError as exc:
        print(f"[MAGI] Provider error: {exc}", file=sys.stderr)
        return 1

    # Dedicated model-check mode: validate and exit
    if args.check_models:
        ok = _check_models(provider, config)
        provider.close()
        return 0 if ok else 1

    # Passive model check: warn but never block a run
    _check_models(provider, config)

    # Show loaded documents (if any)
    _, doc_names = ContextLoader.load()
    if doc_names:
        print(f"\n[MAGI] Loaded {len(doc_names)} document(s): {', '.join(doc_names)}")
    else:
        print("\n[MAGI] No documents in data/ folder (drop files there to use as context)")

    # Run
    try:
        orchestrator = MAGIOrchestrator(config, provider)
        result, _ = orchestrator.run(args.question)
    except Exception as exc:
        print(f"[MAGI] Run failed: {exc}", file=sys.stderr)
        return 1
    finally:
        provider.close()

    # Output
    formatter = ReportFormatter(result)

    if not args.json_only:
        formatter.to_terminal(show_rounds=args.show_rounds)

    if args.output_json:
        output_path = Path(args.output_json)
        output_path.write_text(formatter.to_json(), encoding="utf-8")
        print(f"\n[MAGI] Result written to {output_path}")

    if args.json_only:
        print(formatter.to_json())

    return 0


if __name__ == "__main__":
    sys.exit(main())
