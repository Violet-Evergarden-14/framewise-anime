"""Repository-level configuration helpers (``config/pipeline.yaml``)."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
CONFIG_PATH = REPO_ROOT / "config" / "pipeline.yaml"
PROMPTS_DIR = REPO_ROOT / "prompts"
CHECKLISTS_DIR = REPO_ROOT / "checklists"


@lru_cache(maxsize=1)
def load_pipeline_config() -> dict[str, Any]:
    if not CONFIG_PATH.exists():
        return {}
    data = yaml.safe_load(CONFIG_PATH.read_text(encoding="utf-8"))
    return data or {}
