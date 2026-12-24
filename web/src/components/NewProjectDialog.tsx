import { useState } from "react";
import { api, ApiError } from "../api";
import { KIND_LABEL, TIER_LABEL } from "../pipeline";
import type { ProjectSummary } from "../types";
import { Modal } from "./Modal";
import { Field, Spinner } from "./ui";

interface Props {
  onClose: () => void;
  onDone: (project: ProjectSummary) => void;
}

const RES_PRESETS: { label: string; w: number; h: number; hint?: string }[] = [
  { label: "960 × 540 · 16:9 草稿", w: 960, h: 540 },
  { label: "1280 × 720 · 16:9 HD", w: 1280, h: 720 },
  { label: "1920 × 1080 · 16:9 FHD", w: 1920, h: 1080 },
  { label: "3840 × 2160 · 16:9 4K UHD", w: 3840, h: 2160, hint: "逐帧合成较慢、占磁盘，样片/成片交付档" },
];

export function NewProjectDialog({ onClose, onDone }: Props) {
  const [title, setTitle] = useState("");
  const [projectId, setProjectId] = useState("");
  const [kind, setKind] = useState("original");
  const [logline, setLogline] = useState("");
  const [audience, setAudience] = useState("");
  const [runtime, setRuntime] = useState(12);
  const [fps, setFps] = useState(24);
  const [width, setWidth] = useState(1280);
  const [height, setHeight] = useState(720);
  const [tier, setTier] = useState("limited");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const totalFrames = Math.round((Number(runtime) || 0) * Number(fps));

  const submit = async () => {
    setError("");
    if (!title.trim()) {
      setError("请填写作品标题");
      return;
    }
    setBusy(true);
    try {
      const p = await api.createProject({
        title: title.trim(),
        project_id: projectId.trim() || null,
        kind,
        logline: logline.trim(),
        target_audience: audience.trim(),
        target_runtime_sec: Number(runtime) || 0,
        fps: Number(fps),
        width: Number(width),
        height: Number(height),
        tier,
      });
      onDone(p);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Modal
      title="新建作品"
      sub="在 projects/ 下创建独立项目目录；建好后按工作顺序从「读原作」开始，一步步做到「编辑 · 终审」。"
      onClose={onClose}
      size="lg"
      busy={busy}
      footer={
        <>
          <span className="modal__foot-note mono">
            {totalFrames > 0 ? `目标 ${totalFrames} 帧 = ${runtime}s × ${fps}fps` : ""}
          </span>
          <button className="btn btn--line" onClick={onClose} disabled={busy}>
            取消
          </button>
          <button className="btn btn--primary" onClick={submit} disabled={busy}>
            {busy && <Spinner />}
            创建并打开
          </button>
        </>
      }
    >
      <div className="form-grid">
        <Field label="作品标题" className="span-2">
          <input
            className="input"
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            placeholder="例如：风铃与旧车站"
            maxLength={120}
            autoFocus
          />
        </Field>
        <Field label="项目 ID（可选）" hint="仅字母数字 . _ -；留空由标题生成">
          <input
            className="input mono"
            value={projectId}
            onChange={(e) => setProjectId(e.target.value)}
            placeholder="wind-chime-station"
            maxLength={60}
          />
        </Field>
        <Field label="原作类型">
          <select className="select" value={kind} onChange={(e) => setKind(e.target.value)}>
            {Object.entries(KIND_LABEL).map(([k, v]) => (
              <option key={k} value={k}>
                {v} ({k})
              </option>
            ))}
          </select>
        </Field>

        <Field label="一句话梗概 Logline" className="span-2">
          <textarea
            className="textarea"
            rows={2}
            value={logline}
            onChange={(e) => setLogline(e.target.value)}
            placeholder="用一两句话说明故事…"
            maxLength={400}
          />
        </Field>
        <Field label="目标受众" className="span-2">
          <input
            className="input"
            value={audience}
            onChange={(e) => setAudience(e.target.value)}
            placeholder="例如：全年龄 / 青少年向"
            maxLength={120}
          />
        </Field>

        <Field label="目标时长（秒）" hint="分镜总帧数必须等于 时长 × fps">
          <input
            className="input mono"
            type="number"
            min={1}
            max={3600}
            value={runtime}
            onChange={(e) => setRuntime(Number(e.target.value))}
          />
        </Field>
        <Field label="帧率 fps">
          <select className="select" value={fps} onChange={(e) => setFps(Number(e.target.value))}>
            <option value={24}>24 fps</option>
            <option value={25}>25 fps</option>
            <option value={30}>30 fps</option>
          </select>
        </Field>

        <div className="field span-2">
          <span className="field__label">分辨率</span>
          <div className="res-row">
            {RES_PRESETS.map((p) => (
              <button
                type="button"
                key={p.label}
                className={`res-btn ${width === p.w && height === p.h ? "is-active" : ""}`}
                title={p.hint}
                onClick={() => {
                  setWidth(p.w);
                  setHeight(p.h);
                }}
              >
                {p.label}
              </button>
            ))}
            <span className="res-custom">
              <input
                className="input input--num mono"
                type="number"
                value={width}
                onChange={(e) => setWidth(Number(e.target.value))}
                aria-label="宽"
              />
              <span className="muted">×</span>
              <input
                className="input input--num mono"
                type="number"
                value={height}
                onChange={(e) => setHeight(Number(e.target.value))}
                aria-label="高"
              />
            </span>
          </div>
          {width >= 3840 || height >= 2160 ? (
            <span className="field__hint">
              4K（3840×2160）：真实生成图约 1–3 MB/帧（占位图更小），逐帧合成与编码明显变慢，适合终稿/交付；建议先用 HD 走通流程。
            </span>
          ) : (
            <span className="field__hint">上限 3840 × 2160（4K UHD）；16:9 项目请保持宽高比 16:9。</span>
          )}
        </div>

        <Field label="动画档位" hint={TIER_LABEL[tier]}>
          <select className="select" value={tier} onChange={(e) => setTier(e.target.value)}>
            <option value="limited">有限动画 · limited（一拍三为主）</option>
            <option value="standard">标准 · standard</option>
            <option value="full">作画重视 · full（一拍一为主）</option>
          </select>
        </Field>
        <div className="field">
          <span className="field__label">创建后</span>
          <div className="muted small" style={{ paddingTop: 6 }}>
            1. 在「读原作」页上传原作素材（原创也可以直接跳过）
            <br />
            2. 点「生成原作解读」，审阅通过后按 1 → 6 的顺序往下做
          </div>
        </div>
      </div>
      {error && <div className="form-error">{error}</div>}
    </Modal>
  );
}
