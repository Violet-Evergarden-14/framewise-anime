"""Provider API settings (「API 接入」): local saved config + env + pipeline.yaml.

Resolution order for the ``openai`` provider (highest first):

1. **local saved settings** — ``config/providers.local.json`` (gitignored), written
   by the web workbench's 「API 接入」 dialog and never returned in clear text;
2. **environment variables** — ``OPENAI_API_KEY`` / ``OPENAI_BASE_URL`` /
   ``SAKUGA_LLM_MODEL`` / ``SAKUGA_VISION_MODEL`` / ``SAKUGA_IMAGE_MODEL``;
   a repo-root ``.env`` file is loaded into the environment (``setdefault``, so
   real process env vars win) for convenience;
3. **``config/pipeline.yaml`` → ``providers.openai``** — defaults (base_url, models,
   ``api_key_env``).

The same file is read by the CLI, the engine and the AI assistant because they
all construct ``OpenAIAstraProvider`` through :func:`resolve_openai`.
"""

from __future__ import annotations

import json
import os
import re
import threading
import time
import urllib.parse
from pathlib import Path
from typing import Any

from ..config import REPO_ROOT, load_pipeline_config
from .base import LLMRequest, ProviderError

SETTINGS_SCHEMA_VERSION = 1
SUPPORTED_PROVIDERS = ("mock", "openai")
_KEY_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
_MODEL_RE = re.compile(r"^[^\s\x00-\x1f\x7f]{1,80}$")
_SECRET_RESIDUE_RE = re.compile(r"sk-[A-Za-z0-9_\-]{8,}")

_lock = threading.Lock()
_dotenv_loaded: set[str] = set()


class ProviderSettingsError(ValueError):
    """Invalid provider setting / unknown provider.  ``status`` is the HTTP status to use."""

    def __init__(self, message: str, status: int = 422):
        super().__init__(message)
        self.status = status


# --------------------------------------------------------------------------- #
# Paths & .env
# --------------------------------------------------------------------------- #


def settings_path() -> Path:
    override = os.environ.get("SAKUGA_PROVIDER_CONFIG", "").strip()
    return Path(override) if override else REPO_ROOT / "config" / "providers.local.json"


def dotenv_path() -> Path:
    override = os.environ.get("SAKUGA_DOTENV_PATH", "").strip()
    return Path(override) if override else REPO_ROOT / ".env"


def display_settings_path() -> str:
    p = settings_path()
    try:
        return p.resolve().relative_to(REPO_ROOT).as_posix()
    except Exception:
        return str(p)


def parse_dotenv(text: str) -> dict[str, str]:
    """Parse a simple ``KEY=VALUE`` .env file (comments, blank lines, ``export`` prefix, quotes)."""
    out: dict[str, str] = {}
    for raw in (text or "").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.lower().startswith("export "):
            line = line[7:].strip()
        if "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        if not _KEY_RE.fullmatch(key):
            continue
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
            value = value[1:-1]
        out[key] = value
    return out


def load_dotenv(*, force: bool = False) -> int:
    """Load the repo-root ``.env`` (if any) into ``os.environ`` without overriding real env vars."""
    path = dotenv_path()
    key = str(path)
    if not force and key in _dotenv_loaded:
        return 0
    _dotenv_loaded.add(key)
    try:
        if not path.exists():
            return 0
        values = parse_dotenv(path.read_text(encoding="utf-8", errors="replace"))
    except Exception:
        return 0
    n = 0
    for k, v in values.items():
        if k not in os.environ:
            os.environ[k] = v
            n += 1
    return n


# --------------------------------------------------------------------------- #
# Local file storage
# --------------------------------------------------------------------------- #


def _empty_local() -> dict[str, Any]:
    return {"schema_version": SETTINGS_SCHEMA_VERSION, "providers": {}}


def _read_local() -> dict[str, Any]:
    path = settings_path()
    if not path.exists():
        return _empty_local()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return _empty_local()
    if not isinstance(data, dict) or not isinstance(data.get("providers"), dict):
        return _empty_local()
    data.setdefault("schema_version", SETTINGS_SCHEMA_VERSION)
    return data


def _write_local(data: dict[str, Any]) -> None:
    path = settings_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    try:
        os.chmod(tmp, 0o600)
    except OSError:  # pragma: no cover - platform dependent (Windows)
        pass
    os.replace(tmp, path)


def _local_openai() -> dict[str, str]:
    entry = _read_local().get("providers", {}).get("openai") or {}
    if not isinstance(entry, dict):
        return {}
    return {k: str(v) for k, v in entry.items() if isinstance(v, str) and v}


# --------------------------------------------------------------------------- #
# Resolution
# --------------------------------------------------------------------------- #


def _defaults() -> dict[str, str]:
    cfg = (load_pipeline_config().get("providers") or {}).get("openai") or {}
    api_key_env = str(cfg.get("api_key_env") or "OPENAI_API_KEY")
    return {
        "base_url": str(cfg.get("base_url") or "https://api.openai.com/v1").rstrip("/"),
        "api_key_env": api_key_env,
        "llm_model": str(cfg.get("llm_model") or "gpt-6.3-astra"),
        "vision_model": str(cfg.get("vision_model") or ""),
        "image_model": str(cfg.get("image_model") or "gpt-image-2.6"),
    }


def resolve_openai() -> dict[str, Any]:
    """Effective OpenAI provider settings (local file > env / .env > pipeline.yaml)."""
    load_dotenv()
    d = _defaults()
    local = _local_openai()

    env_key_name = d["api_key_env"]
    local_key = local.get("api_key", "")
    env_key = os.environ.get(env_key_name, "")
    if local_key:
        api_key, api_key_source = local_key, "local"
    elif env_key:
        api_key, api_key_source = env_key, "env"
    else:
        api_key, api_key_source = "", "none"

    env_base = os.environ.get("OPENAI_BASE_URL", "").strip().rstrip("/")
    if local.get("base_url"):
        base_url, base_url_source = local["base_url"].rstrip("/"), "local"
    elif env_base:
        base_url, base_url_source = env_base, "env"
    else:
        base_url, base_url_source = d["base_url"], "config"

    env_llm = os.environ.get("SAKUGA_LLM_MODEL", "").strip()
    if local.get("llm_model"):
        llm_model, llm_model_source = local["llm_model"], "local"
    elif env_llm:
        llm_model, llm_model_source = env_llm, "env"
    else:
        llm_model, llm_model_source = d["llm_model"], "config"

    env_vision = os.environ.get("SAKUGA_VISION_MODEL", "").strip()
    if local.get("vision_model"):
        vision_model, vision_model_source = local["vision_model"], "local"
    elif env_vision:
        vision_model, vision_model_source = env_vision, "env"
    elif local.get("llm_model") or env_llm:
        # vision defaults to whatever LLM model the user picked (unless set explicitly)
        vision_model, vision_model_source = llm_model, "llm"
    elif d["vision_model"]:
        vision_model, vision_model_source = d["vision_model"], "config"
    else:
        vision_model, vision_model_source = llm_model, "config"

    env_image = os.environ.get("SAKUGA_IMAGE_MODEL", "").strip()
    if local.get("image_model"):
        image_model, image_model_source = local["image_model"], "local"
    elif env_image:
        image_model, image_model_source = env_image, "env"
    else:
        image_model, image_model_source = d["image_model"], "config"

    return {
        "api_key": api_key,
        "api_key_source": api_key_source,
        "api_key_env": env_key_name,
        "base_url": base_url,
        "base_url_source": base_url_source,
        "llm_model": llm_model,
        "llm_model_source": llm_model_source,
        "vision_model": vision_model,
        "vision_model_source": vision_model_source,
        "image_model": image_model,
        "image_model_source": image_model_source,
        "defaults": d,
        "local": {
            "has_key": bool(local_key),
            "base_url": local.get("base_url", ""),
            "llm_model": local.get("llm_model", ""),
            "vision_model": local.get("vision_model", ""),
            "image_model": local.get("image_model", ""),
        },
        "env": {
            "key_present": bool(env_key),
            "base_url": env_base,
            "llm_model": env_llm,
            "vision_model": env_vision,
            "image_model": env_image,
        },
    }


def mask_secret(secret: str) -> str:
    s = (secret or "").strip()
    if not s:
        return ""
    if len(s) <= 8:
        return "••••"
    if len(s) <= 12:
        return f"{s[:2]}…{s[-2:]}"
    return f"{s[:3]}…{s[-4:]}"


def public_provider_info(name: str) -> dict[str, Any]:
    """Provider description that is safe to send to the browser (never the raw key)."""
    name = (name or "").strip().lower()
    if name == "mock":
        return {
            "name": "mock",
            "label": "mock · 离线占位",
            "description": "离线占位 provider：模板化 JSON + Pillow 占位图，不需要 API Key；AI 助手为离线规则助手。",
            "configurable": False,
            "configured": True,
            "api_key_set": False,
            "api_key_masked": "",
            "api_key_source": "none",
            "api_key_env": "",
            "env_key_present": False,
            "local_key_saved": False,
            "base_url": "",
            "base_url_source": "",
            "base_url_default": "",
            "llm_model": "",
            "llm_model_source": "",
            "llm_model_default": "",
            "vision_model": "",
            "vision_model_source": "",
            "vision_model_default": "",
            "image_model": "",
            "image_model_source": "",
            "image_model_default": "",
            "local": {"base_url": "", "llm_model": "", "vision_model": "", "image_model": ""},
        }
    if name != "openai":
        raise ProviderSettingsError(f"未知 provider: {name}", 404)
    rt = resolve_openai()
    d = rt["defaults"]
    local = rt["local"]
    return {
        "name": "openai",
        "label": "openai · 实模",
        "description": "OpenAI Responses API（文本 / 视觉）+ Images API（图像）参考适配器；需要 API Key。",
        "configurable": True,
        "configured": bool(rt["api_key"]),
        "api_key_set": bool(rt["api_key"]),
        "api_key_masked": mask_secret(rt["api_key"]),
        "api_key_source": rt["api_key_source"],
        "api_key_env": rt["api_key_env"],
        "env_key_present": bool(rt["env"]["key_present"]),
        "local_key_saved": bool(local["has_key"]),
        "base_url": rt["base_url"],
        "base_url_source": rt["base_url_source"],
        "base_url_default": d["base_url"],
        "llm_model": rt["llm_model"],
        "llm_model_source": rt["llm_model_source"],
        "llm_model_default": d["llm_model"],
        "vision_model": rt["vision_model"],
        "vision_model_source": rt["vision_model_source"],
        "vision_model_default": d["vision_model"] or d["llm_model"],
        "image_model": rt["image_model"],
        "image_model_source": rt["image_model_source"],
        "image_model_default": d["image_model"],
        "local": {k: local[k] for k in ("base_url", "llm_model", "vision_model", "image_model")},
    }


# --------------------------------------------------------------------------- #
# Validation & updates
# --------------------------------------------------------------------------- #


def _require_str(value: Any, label: str) -> str:
    if not isinstance(value, str):
        raise ProviderSettingsError(f"{label} 必须是字符串")
    return value


def _validate_api_key(value: Any) -> str:
    v = _require_str(value, "API Key").strip()
    if not v:
        return ""
    if len(v) > 400:
        raise ProviderSettingsError("API Key 太长（上限 400 字符）")
    if any(ch.isspace() for ch in v) or any(ord(ch) < 32 or ord(ch) == 127 for ch in v):
        raise ProviderSettingsError("API Key 不能包含空白、换行或控制字符")
    return v


def _validate_base_url(value: Any) -> str:
    v = _require_str(value, "Base URL").strip()
    if not v:
        return ""
    if len(v) > 300:
        raise ProviderSettingsError("Base URL 太长（上限 300 字符）")
    if any(ch.isspace() for ch in v) or any(ord(ch) < 32 or ord(ch) == 127 for ch in v):
        raise ProviderSettingsError("Base URL 不能包含空白、换行或控制字符")
    try:
        parts = urllib.parse.urlsplit(v)
    except ValueError:
        parts = None
    if parts is None or parts.scheme.lower() not in ("http", "https") or not parts.netloc:
        raise ProviderSettingsError("Base URL 必须是 http:// 或 https:// 开头的完整地址（例如 https://api.openai.com/v1）")
    return v.rstrip("/")


def _validate_model(value: Any, label: str) -> str:
    v = _require_str(value, label).strip()
    if not v:
        return ""
    if not _MODEL_RE.fullmatch(v):
        raise ProviderSettingsError(f"{label} 不能包含空白或控制字符，长度上限 80（例如 gpt-6.3-astra）")
    return v


def _check_provider(name: str, *, allow_mock: bool = False) -> str:
    n = (name or "").strip().lower()
    if n == "mock" and allow_mock:
        return n
    if n == "mock":
        raise ProviderSettingsError("mock 是离线占位 provider，不需要 API Key，也不可配置", 422)
    if n not in SUPPORTED_PROVIDERS:
        raise ProviderSettingsError(f"未知 provider: {n}", 404)
    return n


def update_provider(name: str, patch: dict[str, Any]) -> dict[str, Any]:
    """Save (or clear fields of) the local settings for ``openai``.  Returns the public info."""
    n = _check_provider(name)
    if not isinstance(patch, dict):
        raise ProviderSettingsError("请求体必须是对象")
    allowed = {"api_key", "clear_api_key", "base_url", "llm_model", "vision_model", "image_model"}
    extra = sorted(set(patch) - allowed)
    if extra:
        raise ProviderSettingsError("不支持的字段: " + ", ".join(extra))

    # validate everything before touching the file
    new_key: str | None = None
    if patch.get("api_key") not in (None, ""):
        new_key = _validate_api_key(patch["api_key"])
    clear_key = bool(patch.get("clear_api_key", False))
    changes: dict[str, str] = {}
    if "base_url" in patch and patch["base_url"] is not None:
        changes["base_url"] = _validate_base_url(patch["base_url"])
    if "llm_model" in patch and patch["llm_model"] is not None:
        changes["llm_model"] = _validate_model(patch["llm_model"], "LLM 模型")
    if "vision_model" in patch and patch["vision_model"] is not None:
        changes["vision_model"] = _validate_model(patch["vision_model"], "视觉模型")
    if "image_model" in patch and patch["image_model"] is not None:
        changes["image_model"] = _validate_model(patch["image_model"], "图像模型")

    with _lock:
        data = _read_local()
        providers = data.setdefault("providers", {})
        entry = dict(providers.get(n) or {}) if isinstance(providers.get(n), dict) else {}
        if clear_key:
            entry.pop("api_key", None)
        if new_key:
            entry["api_key"] = new_key
        for k, v in changes.items():
            if v:
                entry[k] = v
            else:
                entry.pop(k, None)
        if entry:
            providers[n] = entry
        else:
            providers.pop(n, None)
        data["schema_version"] = SETTINGS_SCHEMA_VERSION
        _write_local(data)
    return public_provider_info(n)


def clear_provider(name: str) -> dict[str, Any]:
    n = _check_provider(name)
    with _lock:
        data = _read_local()
        providers = data.setdefault("providers", {})
        providers.pop(n, None)
        if not providers:
            path = settings_path()
            if path.exists():
                try:
                    path.unlink()
                except OSError:
                    _write_local(data)
        else:
            _write_local(data)
    return public_provider_info(n)


# --------------------------------------------------------------------------- #
# Connectivity test
# --------------------------------------------------------------------------- #


def _redact(text: str, secret: str) -> str:
    out = str(text or "")
    if secret:
        out = out.replace(secret, "***")
    return _SECRET_RESIDUE_RE.sub("sk-***", out)


def ping_provider(name: str, overrides: dict[str, Any] | None = None, timeout: float = 25.0) -> dict[str, Any]:
    """Send one tiny JSON request to check that the provider settings actually work.

    ``overrides`` (api_key / base_url / llm_model) are validated and used for this
    request only — nothing is saved.  Never returns the API key.
    """
    if (name or "").strip().lower() == "mock":
        raise ProviderSettingsError("mock 是离线占位 provider，没有可测试的远程连接")
    n = _check_provider(name)
    ov = overrides if isinstance(overrides, dict) else {}
    if set(ov) - {"api_key", "base_url", "llm_model"}:
        raise ProviderSettingsError("测试连接只接受 api_key / base_url / llm_model 覆盖")
    api_key_ov = _validate_api_key(ov["api_key"]) if ov.get("api_key") not in (None, "") else ""
    base_ov = _validate_base_url(ov["base_url"]) if ov.get("base_url") not in (None, "") else ""
    llm_ov = _validate_model(ov["llm_model"], "LLM 模型") if ov.get("llm_model") not in (None, "") else ""

    rt = resolve_openai()
    api_key = api_key_ov or rt["api_key"]
    if not api_key:
        return {
            "ok": False,
            "error": f"还没有配置 API Key：在「API 接入」里填写并保存，或设置环境变量 {rt['api_key_env']}。",
        }
    base_url = base_ov or rt["base_url"]
    llm_model = llm_ov or rt["llm_model"]

    from . import openai_astra

    req = LLMRequest(
        task="ping",
        payload={"ping": True},
        prompt='This is a connectivity test. Reply with exactly this JSON object and nothing else: {"ok": true}',
        schema_name="ProviderPing",
    )
    t0 = time.monotonic()

    def _ms() -> int:
        return int((time.monotonic() - t0) * 1000)

    try:
        provider = openai_astra.OpenAIAstraProvider(
            api_key=api_key,
            base_url=base_url,
            llm_model=llm_model,
            timeout=max(5, int(timeout)),
        )
        res = provider.llm_json(req)
    except ProviderError as exc:
        return {"ok": False, "error": _redact(str(exc), api_key)[:400], "latency_ms": _ms()}
    except Exception as exc:  # noqa: BLE001 - shown to the user as text
        return {"ok": False, "error": _redact(f"{type(exc).__name__}: {exc}", api_key)[:400], "latency_ms": _ms()}

    data = res.data if isinstance(res.data, dict) else {}
    return {
        "ok": True,
        "model": res.model or llm_model,
        "base_url": base_url,
        "latency_ms": _ms(),
        "reply_ok": data.get("ok") is True,
        "usage": res.usage or {},
    }
