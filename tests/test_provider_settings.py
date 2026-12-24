"""Provider API settings (「API 接入」): local file > env / .env > pipeline.yaml + web endpoints."""

from __future__ import annotations

import io
import json
import os
import urllib.error
import urllib.request

import pytest
from fastapi.testclient import TestClient

from sakuga import providers
from sakuga.providers import settings as psettings
from sakuga.providers.base import ProviderError
from sakuga.web.app import create_app


@pytest.fixture
def env(tmp_path, monkeypatch):
    cfg = tmp_path / "providers.local.json"
    dotenv = tmp_path / "no.env"
    monkeypatch.setenv("SAKUGA_PROVIDER_CONFIG", str(cfg))
    monkeypatch.setenv("SAKUGA_DOTENV_PATH", str(dotenv))
    for k in (
        "OPENAI_API_KEY",
        "OPENAI_BASE_URL",
        "SAKUGA_LLM_MODEL",
        "SAKUGA_VISION_MODEL",
        "SAKUGA_IMAGE_MODEL",
    ):
        monkeypatch.delenv(k, raising=False)
    root = tmp_path / "ws"
    root.mkdir()
    app = create_app(project_roots=[root / "examples"], projects_root=root / "projects")
    client = TestClient(app)
    return client, cfg, dotenv


def _openai(client: TestClient) -> dict:
    r = client.get("/api/providers")
    assert r.status_code == 200, r.text
    return {p["name"]: p for p in r.json()["providers"]}["openai"]


# --------------------------------------------------------------------------- #
# Overview, saving, masking, provider construction
# --------------------------------------------------------------------------- #


def test_providers_overview_save_mask_and_no_secret_leak(env):
    client, cfg, _ = env
    r = client.get("/api/providers")
    assert r.status_code == 200
    data = r.json()
    assert data["settings_file"]
    by = {p["name"]: p for p in data["providers"]}
    assert set(by) == {"mock", "openai"}
    assert by["mock"]["configured"] is True and by["mock"]["configurable"] is False
    op = by["openai"]
    assert op["configured"] is False and op["api_key_set"] is False and op["api_key_masked"] == ""
    assert op["api_key_source"] == "none" and op["api_key_env"] == "OPENAI_API_KEY"
    assert op["env_key_present"] is False and op["local_key_saved"] is False
    assert op["base_url"] == "https://api.openai.com/v1" and op["base_url_source"] == "config"
    assert op["llm_model_default"] == "gpt-6.3-astra" and op["image_model_default"] == "gpt-image-2.6"
    assert op["local"] == {"base_url": "", "llm_model": "", "vision_model": "", "image_model": ""}
    assert not cfg.exists()  # nothing is written until something is saved

    # constructing the provider without a key fails with actionable guidance
    with pytest.raises(ProviderError) as exc:
        providers.get_provider("openai")
    assert "OPENAI_API_KEY is not set" in str(exc.value) and "API 接入" in str(exc.value)

    secret = "sk-test-secret-1234567890"
    r = client.put(
        "/api/providers/openai",
        json={"api_key": secret, "base_url": "https://proxy.example.com/v1/", "llm_model": "my-llm"},
    )
    assert r.status_code == 200, r.text
    assert secret not in r.text
    op = r.json()["provider"]
    assert op["configured"] is True and op["api_key_source"] == "local"
    assert op["api_key_masked"] == "sk-…7890"
    assert op["local_key_saved"] is True and op["env_key_present"] is False
    assert op["base_url"] == "https://proxy.example.com/v1" and op["base_url_source"] == "local"
    assert op["llm_model"] == "my-llm" and op["llm_model_source"] == "local"
    # vision follows the chosen LLM model unless set explicitly
    assert op["vision_model"] == "my-llm" and op["vision_model_source"] == "llm"
    assert op["image_model"] == "gpt-image-2.6" and op["image_model_source"] == "config"
    assert secret not in json.dumps(op)

    # saved to the local (gitignored) file
    saved = json.loads(cfg.read_text(encoding="utf-8"))
    assert saved["providers"]["openai"]["api_key"] == secret
    if os.name == "posix":
        assert (cfg.stat().st_mode & 0o077) == 0

    # subsequent GET never returns the raw key either
    r = client.get("/api/providers")
    assert secret not in r.text
    op2 = {p["name"]: p for p in r.json()["providers"]}["openai"]
    assert op2["configured"] is True and op2["api_key_masked"] == "sk-…7890"

    # CLI / engine / assistant construct the provider from the same saved settings
    p = providers.get_provider("openai")
    assert p.api_key == secret and p.base_url == "https://proxy.example.com/v1"
    assert p.llm_model == "my-llm" and p.vision_model == "my-llm"
    assert p.image_model == "gpt-image-2.6"


# --------------------------------------------------------------------------- #
# Precedence: local file > env > pipeline.yaml, clearing & fallback
# --------------------------------------------------------------------------- #


def test_env_fallback_and_local_precedence(env, monkeypatch):
    client, cfg, _ = env
    monkeypatch.setenv("OPENAI_API_KEY", "sk-env-aaaa1111")
    monkeypatch.setenv("OPENAI_BASE_URL", "https://env.example.com/v1/")
    monkeypatch.setenv("SAKUGA_LLM_MODEL", "env-llm")
    monkeypatch.setenv("SAKUGA_IMAGE_MODEL", "env-img")
    op = _openai(client)
    assert op["configured"] is True and op["api_key_source"] == "env" and op["api_key_masked"] == "sk-…1111"
    assert op["env_key_present"] is True and op["local_key_saved"] is False
    assert op["base_url"] == "https://env.example.com/v1" and op["base_url_source"] == "env"
    assert op["llm_model"] == "env-llm" and op["llm_model_source"] == "env"
    assert op["vision_model"] == "env-llm" and op["vision_model_source"] == "llm"
    assert op["image_model"] == "env-img" and op["image_model_source"] == "env"

    # local saved key wins over env; clearing it falls back to env
    r = client.put("/api/providers/openai", json={"api_key": "sk-local-bbbb2222"})
    op = r.json()["provider"]
    assert op["api_key_source"] == "local" and op["api_key_masked"] == "sk-…2222" and op["env_key_present"] is True
    # empty api_key means "keep the saved one"
    r = client.put("/api/providers/openai", json={"api_key": ""})
    assert r.json()["provider"]["api_key_source"] == "local"
    # clear_api_key → back to the env key
    r = client.put("/api/providers/openai", json={"clear_api_key": True})
    op = r.json()["provider"]
    assert op["api_key_source"] == "env" and op["api_key_masked"] == "sk-…1111" and op["local_key_saved"] is False
    assert providers.get_provider("openai").api_key == "sk-env-aaaa1111"

    # a new key + clear flag in the same request: the new key wins
    r = client.put("/api/providers/openai", json={"api_key": "sk-local-cccc3333", "clear_api_key": True})
    assert r.json()["provider"]["api_key_source"] == "local"

    # local base_url / model overrides win over env; sending "" clears the override → env again
    r = client.put(
        "/api/providers/openai",
        json={
            "base_url": "https://local.example.com/v1",
            "llm_model": "local-llm",
            "vision_model": "local-vis",
            "image_model": "local-img",
        },
    )
    op = r.json()["provider"]
    assert op["base_url"] == "https://local.example.com/v1" and op["base_url_source"] == "local"
    assert op["llm_model"] == "local-llm" and op["vision_model"] == "local-vis" and op["vision_model_source"] == "local"
    assert op["image_model"] == "local-img" and op["image_model_source"] == "local"
    # omitted fields are kept
    r = client.put("/api/providers/openai", json={"llm_model": "local-llm-2"})
    op = r.json()["provider"]
    assert op["base_url"] == "https://local.example.com/v1" and op["llm_model"] == "local-llm-2"
    # clearing the explicit vision override → follows the LLM override
    r = client.put("/api/providers/openai", json={"vision_model": ""})
    op = r.json()["provider"]
    assert op["vision_model"] == "local-llm-2" and op["vision_model_source"] == "llm"
    # clearing base_url falls back to env
    r = client.put("/api/providers/openai", json={"base_url": ""})
    op = r.json()["provider"]
    assert op["base_url"] == "https://env.example.com/v1" and op["base_url_source"] == "env"
    # env removed → pipeline.yaml defaults
    monkeypatch.delenv("OPENAI_BASE_URL")
    op = _openai(client)
    assert op["base_url"] == "https://api.openai.com/v1" and op["base_url_source"] == "config"

    # DELETE removes all local settings at once
    r = client.delete("/api/providers/openai")
    assert r.status_code == 200
    op = r.json()["provider"]
    assert op["api_key_source"] == "env" and op["llm_model"] == "env-llm" and op["image_model"] == "env-img"
    assert op["local"] == {"base_url": "", "llm_model": "", "vision_model": "", "image_model": ""}
    assert not cfg.exists()


# --------------------------------------------------------------------------- #
# Validation & unknown providers
# --------------------------------------------------------------------------- #


def test_provider_validation_and_unknown(env):
    client, cfg, _ = env
    bad_bodies = [
        {"base_url": "ftp://example.com"},
        {"base_url": "javascript:alert(1)"},
        {"base_url": "not a url"},
        {"base_url": "https://exa mple.com/v1"},
        {"base_url": "https://example.com/" + "a" * 400},
        {"llm_model": "has space"},
        {"llm_model": "x" * 81},
        {"vision_model": "bad\nmodel"},
        {"image_model": 123},
        {"api_key": "sk-has space"},
        {"api_key": "sk-line\nbreak"},
        {"api_key": "k" * 401},
        {"foo": "bar"},
    ]
    for body in bad_bodies:
        r = client.put("/api/providers/openai", json=body)
        assert r.status_code == 422, (body, r.status_code, r.text)
    assert not cfg.exists()  # nothing was written

    assert client.put("/api/providers/unknown", json={"api_key": "sk-xxxxxxxxxxxx"}).status_code == 404
    assert client.put("/api/providers/mock", json={"api_key": "sk-xxxxxxxxxxxx"}).status_code == 422
    assert client.delete("/api/providers/mock").status_code == 422
    assert client.delete("/api/providers/unknown").status_code == 404
    assert client.post("/api/providers/mock/test", json={}).status_code == 422
    assert client.post("/api/providers/unknown/test", json={}).status_code == 404

    # a valid save, then a bad update must leave the saved settings untouched
    r = client.put("/api/providers/openai", json={"api_key": "sk-good-key-12345678", "llm_model": "good-llm"})
    assert r.status_code == 200
    before = cfg.read_text(encoding="utf-8")
    r = client.put("/api/providers/openai", json={"base_url": "ftp://bad", "llm_model": "changed"})
    assert r.status_code == 422
    assert cfg.read_text(encoding="utf-8") == before
    assert _openai(client)["llm_model"] == "good-llm"


# --------------------------------------------------------------------------- #
# Test-connection endpoint
# --------------------------------------------------------------------------- #


class _FakeResp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def test_provider_test_endpoint_uses_form_overrides_and_redacts(env, monkeypatch):
    client, cfg, _ = env
    calls: list[dict] = []

    def fake_urlopen(req, timeout=0):
        calls.append(
            {
                "url": req.full_url,
                "auth": req.headers.get("Authorization"),
                "body": json.loads(req.data.decode("utf-8")),
                "timeout": timeout,
            }
        )
        payload = {"output_text": '{"ok": true}', "usage": {"input_tokens": 4, "output_tokens": 2}}
        return _FakeResp(json.dumps(payload).encode("utf-8"))

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    r = client.put(
        "/api/providers/openai",
        json={"api_key": "sk-saved-key-12345678", "base_url": "https://saved.example.com/v1", "llm_model": "saved-llm"},
    )
    assert r.status_code == 200

    # uses the saved settings
    r = client.post("/api/providers/openai/test", json={})
    assert r.status_code == 200, r.text
    res = r.json()
    assert res["ok"] is True and res["model"] == "saved-llm" and res["reply_ok"] is True
    assert isinstance(res["latency_ms"], int)
    assert "sk-saved-key-12345678" not in r.text
    call = calls[-1]
    assert call["url"] == "https://saved.example.com/v1/responses"
    assert call["auth"] == "Bearer sk-saved-key-12345678"
    assert call["body"]["model"] == "saved-llm"

    # form overrides are used for this probe only (nothing saved)
    before = cfg.read_text(encoding="utf-8")
    r = client.post(
        "/api/providers/openai/test",
        json={"api_key": "sk-form-key-99990000", "base_url": "https://form.example.com/v1/", "llm_model": "form-llm"},
    )
    res = r.json()
    assert res["ok"] is True and res["model"] == "form-llm"
    call = calls[-1]
    assert call["url"] == "https://form.example.com/v1/responses"
    assert call["auth"] == "Bearer sk-form-key-99990000"
    assert call["body"]["model"] == "form-llm"
    assert cfg.read_text(encoding="utf-8") == before
    info = _openai(client)
    assert info["llm_model"] == "saved-llm" and info["base_url"] == "https://saved.example.com/v1"

    # HTTP error → ok False with the error text, never the key
    def fail_urlopen(req, timeout=0):
        raise urllib.error.HTTPError(
            req.full_url, 401, "Unauthorized", {}, io.BytesIO(b'{"error": {"message": "Incorrect API key"}}')
        )

    monkeypatch.setattr(urllib.request, "urlopen", fail_urlopen)
    r = client.post("/api/providers/openai/test", json={})
    assert r.status_code == 200
    res = r.json()
    assert res["ok"] is False and "401" in res["error"] and "Incorrect API key" in res["error"]
    assert "sk-saved-key-12345678" not in r.text

    # invalid overrides → 422; extra body fields → 422
    assert client.post("/api/providers/openai/test", json={"base_url": "ftp://bad"}).status_code == 422
    assert client.post("/api/providers/openai/test", json={"nope": 1}).status_code == 422

    # without any key: friendly answer, no network call
    client.delete("/api/providers/openai")
    calls.clear()
    r = client.post("/api/providers/openai/test")
    assert r.status_code == 200
    res = r.json()
    assert res["ok"] is False and "API Key" in res["error"] and calls == []


# --------------------------------------------------------------------------- #
# .env convenience + helper functions
# --------------------------------------------------------------------------- #


def test_dotenv_is_loaded_without_overriding_real_env(env, monkeypatch):
    client, _cfg, dotenv = env
    dotenv.write_text(
        '# comment\nOPENAI_API_KEY="sk-dotenv-zzzz9999"\nexport SAKUGA_TEST_DOTENV=from_file\n'
        "SAKUGA_TEST_KEEP=from_file\nbad line without equals\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("SAKUGA_TEST_KEEP", "from_shell")
    try:
        op = _openai(client)
        assert op["configured"] is True and op["api_key_source"] == "env" and op["api_key_masked"] == "sk-…9999"
        assert os.environ.get("SAKUGA_TEST_DOTENV") == "from_file"
        assert os.environ.get("SAKUGA_TEST_KEEP") == "from_shell"  # real env wins over .env
        assert providers.get_provider("openai").api_key == "sk-dotenv-zzzz9999"
        # a locally saved key still beats the .env-provided key
        r = client.put("/api/providers/openai", json={"api_key": "sk-local-yyyy8888"})
        assert r.json()["provider"]["api_key_source"] == "local"
        assert r.json()["provider"]["env_key_present"] is True
    finally:
        os.environ.pop("OPENAI_API_KEY", None)
        os.environ.pop("SAKUGA_TEST_DOTENV", None)


def test_parse_dotenv_and_mask_helpers():
    parsed = psettings.parse_dotenv("A=1\n# c\n\nexport B='two words'\nC=\"x=y\"\nnot a line\n1BAD=z\n")
    assert parsed == {"A": "1", "B": "two words", "C": "x=y"}
    assert psettings.mask_secret("") == ""
    assert psettings.mask_secret("short") == "••••"
    for s in ("sk-test-secret-1234567890", "sk-local-yyyy8888"):
        masked = psettings.mask_secret(s)
        assert s not in masked and masked.startswith("sk-") and "…" in masked
    assert psettings.mask_secret("sk-test-secret-1234567890") == "sk-…7890"
