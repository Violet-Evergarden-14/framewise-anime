"""Prompt template loading (``prompts/*.md`` with ``{{var}}`` placeholders)."""

from __future__ import annotations

import re
from functools import lru_cache

from .config import PROMPTS_DIR


@lru_cache(maxsize=64)
def _read(name: str) -> str:
    p = PROMPTS_DIR / f"{name}.md"
    if not p.exists():
        return ""
    return p.read_text(encoding="utf-8")


def load_prompt(template_name: str, **variables: object) -> str:
    text = _read(template_name)
    if not text:
        return ""
    for key, value in variables.items():
        text = text.replace("{{" + key + "}}", str(value))
    # leave unknown placeholders visible? strip them to empty to avoid confusing models
    text = re.sub(r"\{\{[a-zA-Z0-9_]+\}\}", "", text)
    return text
