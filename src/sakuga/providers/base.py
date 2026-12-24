"""Provider abstractions: swap mock / real LLM, image and vision backends."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


class ProviderError(RuntimeError):
    pass


@dataclass
class LLMRequest:
    task: str  # e.g. "source_analysis", "storyboard", "genga"
    payload: dict[str, Any] = field(default_factory=dict)
    prompt: str = ""
    schema_name: str = ""


@dataclass
class LLMResult:
    data: dict[str, Any] = field(default_factory=dict)
    text: str = ""
    provider: str = ""
    model: str = ""
    usage: dict[str, float] = field(default_factory=dict)
    cost_usd: float = 0.0


@dataclass
class ImageRequest:
    kind: str  # layout / genga / douga / finish / background / character_sheet / art_board
    label: str  # e.g. "C001 layout v1", "C001 G1"
    prompt: str = ""
    out_path: Path = Path("out.png")
    width: int = 1280
    height: int = 720
    refs: list[str] = field(default_factory=list)
    seed: int = 0
    meta: dict[str, Any] = field(default_factory=dict)
    # base directory for resolving project-relative ``refs`` inside real adapters
    project_root: str = ""


@dataclass
class ImageResult:
    files: list[Path] = field(default_factory=list)
    provider: str = ""
    model: str = ""
    usage: dict[str, float] = field(default_factory=dict)
    cost_usd: float = 0.0
    note: str = ""


@dataclass
class VisionRequest:
    target: str  # e.g. "layout:C001"
    question: str = ""
    images: list[str] = field(default_factory=list)  # images to judge (absolute paths)
    reference_images: list[str] = field(default_factory=list)  # layout / model sheet / art board to compare against
    payload: dict[str, Any] = field(default_factory=dict)


@dataclass
class VisionResult:
    data: dict[str, Any] = field(default_factory=dict)
    provider: str = ""
    model: str = ""
    usage: dict[str, float] = field(default_factory=dict)
    cost_usd: float = 0.0


class Provider(ABC):
    """One object bundles the three model-backed capabilities of the pipeline."""

    name: str = "base"

    @abstractmethod
    def llm_json(self, req: LLMRequest) -> LLMResult:
        """Return structured JSON for a planning/writing task."""

    @abstractmethod
    def generate_image(self, req: ImageRequest) -> ImageResult:
        """Generate one image file at ``req.out_path``."""

    @abstractmethod
    def inspect(self, req: VisionRequest) -> VisionResult:
        """Answer a structured visual QA question about one or more images."""
