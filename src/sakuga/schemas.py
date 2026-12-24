"""Export canonical pydantic models as JSON Schema files (``schemas/``)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from . import SCHEMA_VERSION
from .models import (
    ArtBible,
    AssetRegistry,
    AutoQAReport,
    BackgroundArtifact,
    CharacterSheet,
    CompositeArtifact,
    DougaArtifact,
    EditList,
    FinishArtifact,
    GengaArtifact,
    IssueBook,
    LayoutArtifact,
    LedgerEntry,
    ProjectSpec,
    ProjectState,
    ReviewRecord,
    SeriesPlan,
    SourceAnalysis,
    SourceIndex,
    StoryBible,
    Storyboard,
    Screenplay,
    Timesheet,
)

SCHEMA_MODELS: dict[str, type] = {
    "project": ProjectSpec,
    "source_index": SourceIndex,
    "source_analysis": SourceAnalysis,
    "story_bible": StoryBible,
    "series_plan": SeriesPlan,
    "screenplay": Screenplay,
    "storyboard": Storyboard,
    "character_sheet": CharacterSheet,
    "art_bible": ArtBible,
    "asset_registry": AssetRegistry,
    "layout": LayoutArtifact,
    "genga": GengaArtifact,
    "timesheet": Timesheet,
    "douga": DougaArtifact,
    "finish": FinishArtifact,
    "background": BackgroundArtifact,
    "composite": CompositeArtifact,
    "edit_list": EditList,
    "auto_qa_report": AutoQAReport,
    "issue_book": IssueBook,
    "review_record": ReviewRecord,
    "ledger_entry": LedgerEntry,
    "project_state": ProjectState,
}


def schema_for(model: type) -> dict[str, Any]:
    schema = model.model_json_schema()
    schema.setdefault("$schema", "https://json-schema.org/draft/2020-12/schema")
    schema["x-sakuga-schema-version"] = SCHEMA_VERSION
    return schema


def schemas_as_text() -> dict[str, str]:
    out: dict[str, str] = {}
    for name, model in SCHEMA_MODELS.items():
        out[name] = json.dumps(schema_for(model), ensure_ascii=False, indent=2) + "\n"
    return out


def export_schemas(out_dir: str | Path) -> list[Path]:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    for name, text in schemas_as_text().items():
        p = out / f"{name}.schema.json"
        p.write_text(text, encoding="utf-8")
        written.append(p)
    return written
