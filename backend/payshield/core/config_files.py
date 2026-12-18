"""Read the YAML files in backend/config/.

Numbers a business person might want to change (costs, merchant scenarios,
training settings, feature sets) live in YAML, not in Python code.
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import yaml

CONFIG_DIR = Path(__file__).resolve().parents[2] / "config"


@lru_cache
def load(name: str) -> dict:
    """load("training") reads backend/config/training.yaml."""
    path = CONFIG_DIR / f"{name}.yaml"
    if not path.is_file():
        raise FileNotFoundError(f"Missing config file: {path}")
    return yaml.safe_load(path.read_text()) or {}


def feature_set(model: str, name: str) -> tuple[list[str], list[str]]:
    """(numeric, categorical) column lists for e.g. model='fraud', name='synthetic_full'."""
    sets = load("feature_sets")[model]
    if name not in sets:
        raise KeyError(f"Unknown {model} feature set '{name}'. Options: {', '.join(sets)}")
    return list(sets[name]["numeric"]), list(sets[name].get("categorical", []))
