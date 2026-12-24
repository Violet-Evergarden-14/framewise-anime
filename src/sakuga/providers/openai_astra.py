"""Reference adapter for OpenAI models (Astra as orchestrator + GPT Image).

⚠️ REFERENCE IMPLEMENTATION — not exercised by the offline test suite.

* Reads ``OPENAI_API_KEY`` / ``OPENAI_BASE_URL`` and model names from
  ``config/pipeline.yaml`` (overridable with ``SAKUGA_LLM_MODEL`` /
  ``SAKUGA_IMAGE_MODEL``).
* Uses the Responses API for text + vision and the Images API for image
  generation.  Response parsing is defensive (handles both the convenience
  ``output_text`` field and the raw ``output`` item list).
* If your account/API version differs (parameter names, structured-output
  format, image sizes), adjust ``_build_*`` methods here — the rest of the
  pipeline only sees the ``Provider`` interface.
"""

from __future__ import annotations

import base64
import json
import re
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

from PIL import Image

from .base import (
    ImageRequest,
    ImageResult,
    LLMRequest,
    LLMResult,
    Provider,
    ProviderError,
    VisionRequest,
    VisionResult,
)
from ..config import load_pipeline_config


def _extract_json(text: str) -> dict[str, Any]:
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```[a-zA-Z]*\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        m = re.search(r"\{.*\}", text, re.S)
        if m:
            return json.loads(m.group(0))
        raise ProviderError(f"model did not return JSON: {text[:200]!r}")


class OpenAIAstraProvider(Provider):
    name = "openai"

    def __init__(
        self,
        *,
        api_key: str | None = None,
        base_url: str | None = None,
        llm_model: str | None = None,
        image_model: str | None = None,
        vision_model: str | None = None,
        timeout: int = 300,
    ):
        from .settings import resolve_openai

        # local saved settings (web 「API 接入」) > env / .env > config/pipeline.yaml
        rt = resolve_openai()
        self.api_key = api_key or rt["api_key"]
        if not self.api_key:
            env_name = rt["api_key_env"]
            raise ProviderError(
                f"{env_name} is not set. 在网页右上角「API 接入」里填写并保存，或设置环境变量 {env_name}，或改用 provider 'mock'。"
            )
        self.base_url = (base_url or rt["base_url"]).rstrip("/")
        self.llm_model = llm_model or rt["llm_model"]
        self.image_model = image_model or rt["image_model"]
        self.vision_model = vision_model or rt["vision_model"]
        self.timeout = timeout
        self.quality = load_pipeline_config().get("image_quality", "high")
        self.pricing = load_pipeline_config().get("pricing", {})

    # ------------------------------------------------------------------ #
    # HTTP
    # ------------------------------------------------------------------ #

    def _post(self, path: str, body: dict[str, Any]) -> dict[str, Any]:
        url = f"{self.base_url}{path}"
        data = json.dumps(body).encode("utf-8")
        req = urllib.request.Request(
            url,
            data=data,
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:  # pragma: no cover - network path
            detail = e.read().decode("utf-8", errors="replace")[:500]
            raise ProviderError(f"HTTP {e.code} from {url}: {detail}") from e
        except urllib.error.URLError as e:  # pragma: no cover - network path
            raise ProviderError(f"network error calling {url}: {e}") from e

    @staticmethod
    def _response_text(resp: dict[str, Any]) -> str:
        if isinstance(resp.get("output_text"), str) and resp["output_text"]:
            return resp["output_text"]
        parts: list[str] = []
        for item in resp.get("output", []) or []:
            for content in item.get("content", []) or []:
                if content.get("type") in ("output_text", "text"):
                    parts.append(content.get("text", ""))
        return "\n".join(parts)

    # ------------------------------------------------------------------ #
    # LLM
    # ------------------------------------------------------------------ #

    def llm_json(self, req: LLMRequest) -> LLMResult:
        bundled = json.dumps(req.payload or {}, ensure_ascii=False, indent=2)
        prompt = (
            f"{req.prompt}\n\n"
            "## 输入数据（JSON）\n```json\n" + bundled + "\n```\n\n"
            "只返回一个符合要求的 JSON 对象，不要输出 Markdown 代码块或多余解释。"
        )
        body = {
            "model": self.llm_model,
            "input": [
                {
                    "role": "user",
                    "content": [{"type": "input_text", "text": prompt}],
                }
            ],
        }
        resp = self._post("/responses", body)
        text = self._response_text(resp)
        data = _extract_json(text)
        usage_raw = resp.get("usage") or {}
        usage = {
            "input_tokens": float(usage_raw.get("input_tokens", 0)),
            "output_tokens": float(usage_raw.get("output_tokens", 0)),
        }
        return LLMResult(
            data=data,
            text=text,
            provider=self.name,
            model=self.llm_model,
            usage=usage,
            cost_usd=self._llm_cost(usage),
        )

    def _llm_cost(self, usage: dict[str, float], model: str | None = None) -> float:
        p = self.pricing.get(model or self.llm_model) or {}
        if not p:
            return 0.0
        return (
            usage.get("input_tokens", 0) * float(p.get("input_per_mtok", 0)) / 1e6
            + usage.get("output_tokens", 0) * float(p.get("output_per_mtok", 0)) / 1e6
        )

    # ------------------------------------------------------------------ #
    # Images
    # ------------------------------------------------------------------ #

    @staticmethod
    def _api_size(w: int, h: int) -> str:
        # Adjust to the sizes your image model accepts.
        if abs(w - h) < 0.05 * max(w, h):
            return "1024x1024"
        return "1536x1024" if w > h else "1024x1536"

    @staticmethod
    def _image_part(path: Path) -> dict[str, Any] | None:
        if not path.exists():
            return None
        mime = "image/png" if path.suffix.lower() == ".png" else "image/jpeg"
        b64 = base64.b64encode(path.read_bytes()).decode("ascii")
        return {"type": "input_image", "image_url": f"data:{mime};base64,{b64}"}

    def _generate_with_refs(self, req: ImageRequest, ref_paths: list[Path]) -> ImageResult:
        """Use the Responses API `image_generation` tool with the reference images as input."""
        prompt = req.prompt
        if req.meta:
            prompt = f"{prompt}\n\n[reference metadata] {json.dumps(req.meta, ensure_ascii=False)[:800]}"
        content: list[dict[str, Any]] = [{"type": "input_text", "text": prompt}]
        n_refs = 0
        for p in ref_paths[:4]:
            part = self._image_part(p)
            if part is not None:
                content.append(part)
                n_refs += 1
        if n_refs == 0:
            raise ProviderError("no readable reference images")
        body = {
            "model": self.llm_model,
            "input": [{"role": "user", "content": content}],
            "tools": [
                {
                    "type": "image_generation",
                    "size": self._api_size(req.width, req.height),
                    "quality": self.quality,
                }
            ],
        }
        resp = self._post("/responses", body)
        b64 = ""
        for item in resp.get("output", []) or []:
            if item.get("type") == "image_generation_call" and item.get("result"):
                b64 = item["result"]
                break
        if not b64:
            raise ProviderError("responses image_generation returned no image")
        out = Path(req.out_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        tmp = out.with_suffix(out.suffix + ".raw.png")
        tmp.write_bytes(base64.b64decode(b64))
        with Image.open(tmp) as im:
            im.load()
            conv = im.convert("RGBA") if req.kind in ("finish", "background") else im.convert("RGB")
            conv = conv.resize((req.width, req.height), Image.LANCZOS)
            conv.save(out)
        tmp.unlink(missing_ok=True)
        usage_raw = resp.get("usage") or {}
        usage = {k: float(v) for k, v in usage_raw.items() if isinstance(v, (int, float))}
        usage.setdefault("images", 1.0)
        return ImageResult(
            files=[out],
            provider=self.name,
            model=self.llm_model,
            usage=usage,
            cost_usd=self._image_cost(usage),
            note=f"conditioned on {n_refs} reference image(s)",
        )

    def generate_image(self, req: ImageRequest) -> ImageResult:
        prompt = req.prompt
        base = Path(req.project_root) if req.project_root else Path.cwd()
        ref_paths = []
        for r in req.refs or []:
            rp = Path(r)
            if not rp.is_absolute():
                rp = base / rp
            if rp.exists():
                ref_paths.append(rp)
        if ref_paths:
            # Reference images (layout / model sheets / line art) are sent as real image input
            # through the Responses image_generation tool; unsupported APIs fall back below.
            try:
                return self._generate_with_refs(req, ref_paths)
            except ProviderError as exc:
                msg = str(exc)
                if not any(code in msg for code in ("HTTP 400", "HTTP 404", "HTTP 422", "returned no image")):
                    raise
        if req.meta or req.refs:
            meta = dict(req.meta or {})
            if req.refs:
                meta["reference_files"] = [Path(r).name for r in req.refs]
            prompt = f"{prompt}\n\n[reference metadata] {json.dumps(meta, ensure_ascii=False)[:1200]}"
        body = {
            "model": self.image_model,
            "prompt": prompt,
            "size": self._api_size(req.width, req.height),
            "n": 1,
            "quality": self.quality,
        }
        resp = self._post("/images/generations", body)
        items = resp.get("data") or []
        if not items:
            raise ProviderError("image API returned no data")
        item = items[0]
        out = Path(req.out_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        if item.get("b64_json"):
            raw = base64.b64decode(item["b64_json"])
            tmp = out.with_suffix(out.suffix + ".raw.png")
            tmp.write_bytes(raw)
        elif item.get("url"):
            with urllib.request.urlopen(item["url"], timeout=self.timeout) as r:
                tmp = out.with_suffix(out.suffix + ".raw.png")
                tmp.write_bytes(r.read())
        else:
            raise ProviderError("image API item has neither b64_json nor url")
        # Normalise to the exact pipeline resolution.
        with Image.open(tmp) as im:
            im = im.convert("RGBA") if req.kind in ("finish", "background") else im.convert("RGB")
            im = im.resize((req.width, req.height), Image.LANCZOS)
            im.save(out)
        tmp.unlink(missing_ok=True)

        usage_raw = resp.get("usage") or {}
        usage = {k: float(v) for k, v in usage_raw.items() if isinstance(v, (int, float))}
        usage.setdefault("images", 1.0)
        return ImageResult(
            files=[out],
            provider=self.name,
            model=self.image_model,
            usage=usage,
            cost_usd=self._image_cost(usage),
        )

    def _image_cost(self, usage: dict[str, float]) -> float:
        p = self.pricing.get(self.image_model) or {}
        if not p:
            return 0.0
        cost = 0.0
        if "output_tokens" in usage:
            cost += usage["output_tokens"] * float(p.get("image_output_per_mtok", 0)) / 1e6
        if "input_tokens" in usage:
            cost += usage["input_tokens"] * float(p.get("text_input_per_mtok", 0)) / 1e6
        return cost

    # ------------------------------------------------------------------ #
    # Vision
    # ------------------------------------------------------------------ #

    def inspect(self, req: VisionRequest) -> VisionResult:
        content: list[dict[str, Any]] = [
            {
                "type": "input_text",
                "text": (
                    f"{req.question}\n\n"
                    f"Image order: first {len(req.images)} image(s) are the candidate artifact(s) to judge; "
                    f"next {len(req.reference_images)} image(s) are reference images to compare against "
                    f"(layout / character sheet / art board).\n"
                    f"Context: {json.dumps(req.payload or {}, ensure_ascii=False)[:1500]}\n"
                    "Return a single JSON object. Do not wrap it in Markdown."
                ),
            }
        ]
        for rel in list(req.images) + list(req.reference_images):
            p = Path(rel)
            if not p.is_absolute():
                # Callers should pass absolute paths; resolve relative paths from cwd is unreliable.
                continue
            mime = "image/png" if p.suffix.lower() == ".png" else "image/jpeg"
            b64 = base64.b64encode(p.read_bytes()).decode("ascii")
            content.append(
                {"type": "input_image", "image_url": f"data:{mime};base64,{b64}"}
            )
        body = {
            "model": self.vision_model,
            "input": [{"role": "user", "content": content}],
        }
        resp = self._post("/responses", body)
        text = self._response_text(resp)
        data = _extract_json(text)
        usage_raw = resp.get("usage") or {}
        usage = {
            "input_tokens": float(usage_raw.get("input_tokens", 0)),
            "output_tokens": float(usage_raw.get("output_tokens", 0)),
        }
        return VisionResult(
            data=data,
            provider=self.name,
            model=self.vision_model,
            usage=usage,
            cost_usd=self._llm_cost(usage, self.vision_model),
        )
