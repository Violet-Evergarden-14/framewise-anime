import { useCallback, useEffect, useState } from "react";
import { api, ApiError } from "../api";
import type { ProviderInfo, ProviderTestResult, ProviderUpdate } from "../types";
import { IconKey } from "./Icons";
import { Modal } from "./Modal";
import { Field, Spinner, Tag } from "./ui";

interface Props {
  /** openai provider info (if already loaded by App) */
  info: ProviderInfo | null;
  settingsFile: string;
  currentProvider: string;
  onClose: () => void;
  onSaved: (info: ProviderInfo, activate: boolean, settingsFile?: string) => void;
  onToast: (msg: string, kind?: "ok" | "err" | "info") => void;
}

const SOURCE_LABEL: Record<string, string> = {
  local: "网页保存",
  env: "环境变量",
  config: "config/pipeline.yaml 默认",
  llm: "跟随 LLM 模型",
  none: "未设置",
};

function srcLabel(s?: string): string {
  return SOURCE_LABEL[s || ""] || s || "—";
}

/**
 * 「API 接入」dialog: shows where the openai provider's key / base URL / models come
 * from, lets the user save them locally (config/providers.local.json, gitignored) and
 * test the connection.  The backend only ever returns a masked key.
 */
export function ProviderDialog({ info: initialInfo, settingsFile, currentProvider, onClose, onSaved, onToast }: Props) {
  const [info, setInfo] = useState<ProviderInfo | null>(initialInfo);
  const [file, setFile] = useState(settingsFile || "config/providers.local.json");
  const [loading, setLoading] = useState(!initialInfo);
  const [apiKey, setApiKey] = useState("");
  const [clearKey, setClearKey] = useState(false);
  const [baseUrl, setBaseUrl] = useState(initialInfo?.local?.base_url || "");
  const [llmModel, setLlmModel] = useState(initialInfo?.local?.llm_model || "");
  const [visionModel, setVisionModel] = useState(initialInfo?.local?.vision_model || "");
  const [imageModel, setImageModel] = useState(initialInfo?.local?.image_model || "");
  const [activate, setActivate] = useState(currentProvider !== "openai");
  const [busy, setBusy] = useState<"" | "save" | "test" | "clear">("");
  const [error, setError] = useState("");
  const [test, setTest] = useState<ProviderTestResult | null>(null);

  const applyInfo = useCallback((next: ProviderInfo, fileNext?: string) => {
    setInfo(next);
    if (fileNext) setFile(fileNext);
    setBaseUrl(next.local?.base_url || "");
    setLlmModel(next.local?.llm_model || "");
    setVisionModel(next.local?.vision_model || "");
    setImageModel(next.local?.image_model || "");
    setApiKey("");
    setClearKey(false);
  }, []);

  useEffect(() => {
    if (initialInfo) return;
    let alive = true;
    api
      .providers()
      .then((r) => {
        if (!alive) return;
        const op = r.providers.find((p) => p.name === "openai") || null;
        if (op) applyInfo(op, r.settings_file);
        if (r.settings_file) setFile(r.settings_file);
      })
      .catch((e) => {
        if (alive) setError(e instanceof ApiError ? e.message : String(e));
      })
      .finally(() => {
        if (alive) setLoading(false);
      });
    return () => {
      alive = false;
    };
  }, [initialInfo, applyInfo]);

  const testOverrides = () => {
    const ov: Record<string, unknown> = {};
    if (apiKey.trim() && !clearKey) ov.api_key = apiKey.trim();
    if (baseUrl.trim()) ov.base_url = baseUrl.trim();
    if (llmModel.trim()) ov.llm_model = llmModel.trim();
    return ov;
  };

  const runTest = async () => {
    setBusy("test");
    setError("");
    setTest(null);
    try {
      setTest(await api.testProvider("openai", testOverrides()));
    } catch (e) {
      setError(e instanceof ApiError ? e.message : String(e));
    } finally {
      setBusy("");
    }
  };

  const save = async () => {
    setBusy("save");
    setError("");
    try {
      const body: ProviderUpdate = {
        clear_api_key: clearKey || undefined,
        // "" clears a saved override → falls back to env / config/pipeline.yaml
        base_url: baseUrl.trim(),
        llm_model: llmModel.trim(),
        vision_model: visionModel.trim(),
        image_model: imageModel.trim(),
      };
      if (apiKey.trim() && !clearKey) body.api_key = apiKey.trim();
      const res = await api.saveProvider("openai", body);
      onSaved(res.provider, activate && res.provider.configured, res.settings_file);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : String(e));
    } finally {
      setBusy("");
    }
  };

  const clearAll = async () => {
    if (!window.confirm("清除网页里保存的全部 openai 设置（API Key / Base URL / 模型名）？环境变量不受影响。")) return;
    setBusy("clear");
    setError("");
    setTest(null);
    try {
      const res = await api.clearProvider("openai");
      applyInfo(res.provider, res.settings_file);
      onToast("已清除网页保存的 API 设置", "ok");
    } catch (e) {
      setError(e instanceof ApiError ? e.message : String(e));
    } finally {
      setBusy("");
    }
  };

  const hasLocal = !!(
    info?.local_key_saved ||
    info?.local?.base_url ||
    info?.local?.llm_model ||
    info?.local?.vision_model ||
    info?.local?.image_model
  );
  const configured = !!info?.configured;
  const locked = busy !== "";
  const envName = info?.api_key_env || "OPENAI_API_KEY";

  return (
    <Modal
      title="API 接入 · 模型 Provider 设置"
      sub="在这里填写真实模型（openai）的 API Key / Base URL / 模型名；保存后立即生效，不用重启。"
      onClose={onClose}
      size="lg"
      busy={locked}
      footer={
        <>
          <span className="modal__foot-note mono" title="本机文件，已加入 .gitignore；接口只回显 Key 掩码">
            保存位置：{file}
          </span>
          {hasLocal && (
            <button
              className="btn btn--ghost"
              disabled={locked}
              onClick={clearAll}
              title="清除网页保存的全部 openai 设置（不影响环境变量）"
            >
              清除本地设置
            </button>
          )}
          <button className="btn btn--line" disabled={locked || loading} onClick={runTest}>
            {busy === "test" ? <Spinner /> : null} 测试连接
          </button>
          <button className="btn btn--line" disabled={locked} onClick={onClose}>
            取消
          </button>
          <button className="btn btn--primary" disabled={locked || loading || !info} onClick={save}>
            {busy === "save" ? <Spinner /> : null} 保存
          </button>
        </>
      }
    >
      {loading ? (
        <div className="pre__loading">
          <Spinner size={18} /> 读取 Provider 状态…
        </div>
      ) : (
        <>
          <div className="prov-status">
            <span className="prov-status__icon">
              <IconKey size={16} />
            </span>
            <span className="prov-status__name mono">openai</span>
            <Tag tone={configured ? "ok" : "bad"}>
              {configured
                ? `已配置 · ${info?.api_key_masked || ""}（来源：${srcLabel(info?.api_key_source)}${
                    info?.api_key_source === "env" ? ` ${envName}` : ""
                  }）`
                : "未配置 —— 需要 API Key"}
            </Tag>
            {info?.env_key_present && info?.api_key_source === "local" && (
              <span className="prov-note">环境变量 {envName} 也已设置，网页保存的值优先。</span>
            )}
          </div>

          <div className="prov-help">
            <div className="prov-help__col">
              <div className="sec-label">这两个 Provider 是什么</div>
              <p className="prov-note">
                顶栏的 <b>Provider</b> 下拉决定「生成」与「AI 助手」用哪个后端：
                <b> mock</b> 是离线占位（免配置，模板 JSON + Pillow 占位图，助手为离线规则）；
                <b> openai</b> 是真实模型——参考适配器，走 OpenAI <span className="mono">/responses</span>（文本 / 视觉）+
                <span className="mono"> /images/generations</span>（出图），需要 API Key。
              </p>
            </div>
            <div className="prov-help__col">
              <div className="sec-label">Key 的读取顺序（高 → 低）</div>
              <ol className="prov-steps">
                <li>
                  这里保存的值 → <span className="mono">{file}</span>（仅本机，已 gitignore）
                </li>
                <li>
                  环境变量 <span className="mono">{envName}</span> / <span className="mono">OPENAI_BASE_URL</span> /{" "}
                  <span className="mono">SAKUGA_LLM_MODEL</span> 等（仓库根目录 <span className="mono">.env</span> 也会自动读取）
                </li>
                <li>
                  <span className="mono">config/pipeline.yaml</span> → <span className="mono">providers.openai</span> 默认值
                </li>
              </ol>
            </div>
          </div>

          <div className="form-grid prov-form">
            <Field
              label="API Key"
              className="span-2"
              hint={
                clearKey
                  ? "保存后会清除网页保存的 Key，回退到环境变量 / 未配置。"
                  : info?.local_key_saved
                    ? "已保存一个 Key（留空 = 保持不修改）；接口只回显掩码，不会把明文发回浏览器。"
                    : info?.env_key_present
                      ? `环境变量 ${envName} 已提供 Key，这里留空即可直接使用。`
                      : "还没有配置 Key：粘贴后点「测试连接」或「保存」。"
              }
            >
              <div className="prov-keyrow">
                <input
                  className="input mono"
                  type="password"
                  autoComplete="new-password"
                  spellCheck={false}
                  value={apiKey}
                  disabled={clearKey || locked}
                  onChange={(e) => setApiKey(e.target.value)}
                  placeholder={
                    clearKey
                      ? "保存后将清除网页保存的 Key"
                      : info?.api_key_masked
                        ? `已保存：${info.api_key_masked}（留空不修改）`
                        : "粘贴 API Key，例如 sk-..."
                  }
                  maxLength={400}
                />
                {info?.local_key_saved && !clearKey && (
                  <button
                    type="button"
                    className="btn btn--line btn--sm"
                    disabled={locked}
                    onClick={() => {
                      setClearKey(true);
                      setApiKey("");
                      setTest(null);
                    }}
                  >
                    清除已保存的 Key
                  </button>
                )}
                {clearKey && (
                  <button
                    type="button"
                    className="btn btn--line btn--sm"
                    disabled={locked}
                    onClick={() => setClearKey(false)}
                  >
                    撤销清除
                  </button>
                )}
              </div>
            </Field>
            <Field
              label="Base URL"
              hint={`当前生效：${info?.base_url || "—"}（${srcLabel(info?.base_url_source)}；默认 ${info?.base_url_default || "—"}）`}
            >
              <input
                className="input mono"
                value={baseUrl}
                disabled={locked}
                onChange={(e) => setBaseUrl(e.target.value)}
                placeholder={info?.base_url || "https://api.openai.com/v1"}
                maxLength={300}
                spellCheck={false}
              />
            </Field>
            <Field
              label="LLM 模型（文本 / 视觉预检 / AI 助手）"
              hint={`当前生效：${info?.llm_model || "—"}（${srcLabel(info?.llm_model_source)}）`}
            >
              <input
                className="input mono"
                value={llmModel}
                disabled={locked}
                onChange={(e) => setLlmModel(e.target.value)}
                placeholder={info?.llm_model || ""}
                maxLength={80}
                spellCheck={false}
              />
            </Field>
            <Field
              label="视觉模型 · 可选"
              hint={`留空 = 跟随 LLM 模型；当前生效：${info?.vision_model || "—"}（${srcLabel(info?.vision_model_source)}）`}
            >
              <input
                className="input mono"
                value={visionModel}
                disabled={locked}
                onChange={(e) => setVisionModel(e.target.value)}
                placeholder={info?.vision_model || ""}
                maxLength={80}
                spellCheck={false}
              />
            </Field>
            <Field
              label="图像模型"
              hint={`当前生效：${info?.image_model || "—"}（${srcLabel(info?.image_model_source)}）`}
            >
              <input
                className="input mono"
                value={imageModel}
                disabled={locked}
                onChange={(e) => setImageModel(e.target.value)}
                placeholder={info?.image_model || ""}
                maxLength={80}
                spellCheck={false}
              />
            </Field>
            <div className="span-2 prov-footrow">
              <label className="check-inline" title="保存后把顶栏的 Provider 切到 openai">
                <input
                  type="checkbox"
                  checked={activate}
                  disabled={currentProvider === "openai" || locked}
                  onChange={(e) => setActivate(e.target.checked)}
                />
                保存后启用 openai（把顶栏 Provider 切到实模）
              </label>
              <span className="prov-note">留空的 Base URL / 模型 = 不写覆盖值，沿用环境变量或默认值。保存后立即生效。</span>
            </div>
          </div>

          {error && <div className="form-error">{error}</div>}
          {test && (
            <div className={`prov-test ${test.ok ? "is-ok" : "is-bad"}`}>
              {test.ok ? (
                <>
                  <b>连接成功</b> · 模型 <span className="mono">{test.model}</span> · {test.latency_ms ?? "?"} ms
                  {test.reply_ok === false &&
                    "（API 可访问，但返回内容不是预期的 {\"ok\": true}——端点可用即可，不一定是问题）"}
                </>
              ) : (
                <>
                  <b>连接失败</b> · {test.error || "未知错误"}
                </>
              )}
            </div>
          )}
          {info && !configured && !apiKey.trim() && !clearKey && (
            <div className="notice notice--quiet small" style={{ marginTop: 10 }}>
              提示：保存后仍需填写 API Key（或设置环境变量 <span className="mono">{envName}</span>），openai 才能真正调用。
            </div>
          )}
        </>
      )}
    </Modal>
  );
}
