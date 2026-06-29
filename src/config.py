from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path
from typing import Any

import yaml

PROJECT_ROOT = Path(__file__).resolve().parent.parent
CONFIG_DIR = PROJECT_ROOT / "config"


def load_yaml_config(name: str, default: dict[str, Any] | None = None) -> dict[str, Any]:
    path = CONFIG_DIR / name
    if not path.exists():
        return default or {}
    with open(path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def load_experiment_config() -> dict[str, Any]:
    return load_yaml_config("experiment.yaml", default={})


def load_provider_configs() -> dict[str, Any]:
    return load_yaml_config("providers.yaml", default={})


def load_pricing_config() -> dict[str, Any]:
    return load_yaml_config("pricing.yaml", default={})


def answer_word_limit() -> int:
    experiment = load_experiment_config()
    return int(experiment.get("answer_word_limit", 150))


def minimum_web_sources() -> int:
    experiment = load_experiment_config()
    return int(experiment.get("minimum_web_sources", 10))


def provider_config(provider: str, retrieval_mode: str = "web_search") -> dict[str, Any]:
    configs = load_provider_configs()
    data = dict(configs.get(provider, {}) or {})
    modes = data.get("retrieval_modes", {}) or {}
    data["retrieval_mode"] = retrieval_mode
    data["retrieval_settings"] = dict(modes.get(retrieval_mode, {}) or {})
    return data


def stable_hash(payload: Any) -> str:
    encoded = json.dumps(payload, sort_keys=True, default=str, ensure_ascii=True).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def provider_config_hash(provider: str, retrieval_mode: str = "web_search") -> str:
    return stable_hash(provider_config(provider, retrieval_mode=retrieval_mode))


def text_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def git_commit() -> str | None:
    try:
        result = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=PROJECT_ROOT,
            check=True,
            capture_output=True,
            text=True,
            timeout=5,
        )
        return result.stdout.strip() or None
    except Exception:
        return None
