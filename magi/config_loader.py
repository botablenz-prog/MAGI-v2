"""
magi/config_loader.py

Loads and merges MAGI configuration from YAML files.
Validates the merged config against MAGIConfig (Pydantic), failing fast
with readable errors on misconfiguration.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import yaml

from magi.output.schemas import MAGIConfig


_DEFAULT_CONFIG_DIR = Path(__file__).parent.parent / "config"


def _load_yaml(path: Path) -> dict[str, Any]:
    """Load a YAML file and return its contents as a dict."""
    with open(path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def load_config(config_dir: str | Path | None = None) -> MAGIConfig:
    """
    Load configuration from default.yaml and agents.yaml in config_dir.

    Args:
        config_dir: Path to directory containing default.yaml and agents.yaml.
                    Defaults to the project-level config/ directory.

    Returns:
        A validated MAGIConfig instance.

    Raises:
        FileNotFoundError: If required config files are missing.
        pydantic.ValidationError: If config values fail validation.
    """
    config_dir = Path(config_dir) if config_dir else _DEFAULT_CONFIG_DIR

    default_path = config_dir / "default.yaml"
    agents_path = config_dir / "agents.yaml"

    if not default_path.exists():
        raise FileNotFoundError(f"Config file not found: {default_path}")
    if not agents_path.exists():
        raise FileNotFoundError(f"Config file not found: {agents_path}")

    default_cfg = _load_yaml(default_path)
    agents_cfg = _load_yaml(agents_path)

    # Merge: agents.yaml provides the agents list; default.yaml provides everything else
    merged: dict[str, Any] = {**default_cfg}
    merged["agents"] = agents_cfg.get("agents", [])

    return MAGIConfig.model_validate(merged)
