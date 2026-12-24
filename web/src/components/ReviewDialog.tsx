import { useMemo, useState } from "react";
import { api, ApiError } from "../api";
import {
  GATE_BY_KEY,
  GATE_STATUS_LABEL,
  cutGateStatus,
  episodeGateStatus,
  targetStageOptions,
} from "../pipeline";
import type { Correction, GatesMeta, Overview, ReviewRecord, ReviewTarget } from "../types";
import { IconPlus, IconTrash } from "./Icons";
import { Modal } from "./Modal";
import { Field, Spinner } from "./ui";

export interface Reviewer {
  name: string;
  role: string;
}

interface Props {
  pid: string;
  target: ReviewTarget;
  overview: Overview;
  gatesMeta: GatesMeta | null;
  reviewer: Reviewer;
  onSaveReviewer: (r: Reviewer) => void;
  onClose: () => void;
  onDone: (rec: ReviewRecord) => void;
}

interface CorrRow {
  severity: "red" | "yellow";
  drawing_ref: string;
  instruction: string;
}

export function ReviewDialog({
  pid,
  target,
  overview,
  gatesMeta,
  reviewer,
  onSaveReviewer,
  onClose,
  onDone,
}: Props) {
  const info = GATE_BY_KEY[target.gate];
  const isCut = info?.level === "cut";
  const cutId = isCut ? target.cutId || "" : null;
  const reopenMode = target.mode === "reopen";
  const gateDef = gatesMeta?.gates?.[target.gate];

  const curStatus = isCut
    ? cutGateStatus(overview, cutId, target.gate)
    : episodeGateStatus(overview, target.gate);

  const [name, setName] = useState(reviewer.name || "");
  const [role, setRole] = useState(reviewer.role || (gateDef?.reviewers?.[0] ?? ""));
  const [decision, setDecision] = useState<"approve" | "request_changes">(
    reopenMode ? "request_changes" : target.initialDecision || "approve",
  );
  const [notes, setNotes] = useState("");
  const [targetStage, setTargetStage] = useState("");
  const [corrections, setCorrections] = useState<CorrRow[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const effDecision = reopenMode ? "request_changes" : decision;
  const stageOptions = useMemo(() => targetStageOptions(target.gate), [target.gate]);

  const addCorrection = () =>
    setCorrections((rows) => [...rows, { severity: "red", drawing_ref: "", instruction: "" }]);
  const patchCorrection = (i: number, patch: Partial<CorrRow>) =>
    setCorrections((rows) => rows.map((r, idx) => (idx === i ? { ...r, ...patch } : r)));
  const removeCorrection = (i: number) =>
    setCorrections((rows) => rows.filter((_, idx) => idx !== i));

  const submit = async () => {
    setError("");
    if (!name.trim()) {
      setError("请填写评审人姓名");
      return;
    }
    const cleaned: Correction[] = corrections
      .filter((c) => c.instruction.trim() || c.drawing_ref.trim())
      .map((c) => ({
        severity: c.severity,
        region: "",
        drawing_ref: c.drawing_ref.trim(),
        instruction: c.instruction.trim(),
        target_stage: "",
      }));
    if (effDecision === "request_changes" && !notes.trim() && cleaned.length === 0) {
      setError("打回时请至少填写评审意见或一条修正指示");
      return;
    }
    const badRow = cleaned.find((c) => !c.instruction);
    if (badRow) {
      setError("每条修正指示都需要填写具体内容");
      return;
    }
    setBusy(true);
    try {
      const rec = await api.review(pid, {
        gate: target.gate,
        cut_id: cutId || null,
        decision: effDecision,
        reviewer: name.trim(),
        role: role.trim(),
        notes: notes.trim(),
        target_stage: effDecision === "request_changes" ? targetStage || null : null,
        reopen: reopenMode,
        corrections: effDecision === "request_changes" ? cleaned : [],
      });
      onSaveReviewer({ name: name.trim(), role: role.trim() });
      onDone(rec);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };

  const title = reopenMode
    ? `重新打开 · ${info?.code ?? ""} ${info?.title ?? target.gate}`
    : `评审 · ${info?.code ?? ""} ${info?.title ?? target.gate}`;

  const sub = (
    <span>
      {isCut ? `Cut ${cutId}` : `剧集 ${overview.episode_id}`} · 当前状态：
      {GATE_STATUS_LABEL[curStatus] ?? curStatus}
      {cutId && overview.state.episode.cuts[cutId]
        ? ` · 第 ${Math.max(1, (overview.state.episode.cuts[cutId].attempts?.[info?.stage || ""] ?? 1))} 版`
        : ""}
    </span>
  );

  return (
    <Modal
      title={title}
      sub={sub}
      onClose={onClose}
      size="lg"
      busy={busy}
      footer={
        <>
          <span className="modal__foot-note">
            {effDecision === "approve"
              ? "通过后该关口锁定；如需再改需走打回 / 重新打开。"
              : "打回会作废受影响的下游阶段，等待重新推进。"}
          </span>
          <button className="btn btn--line" onClick={onClose} disabled={busy}>
            取消
          </button>
          <button
            className={`btn ${effDecision === "approve" ? "btn--primary" : "btn--danger"}`}
            onClick={submit}
            disabled={busy}
          >
            {busy && <Spinner />}
            {reopenMode ? "重新打开并打回" : effDecision === "approve" ? "通过并签章" : "打回并签章"}
          </button>
        </>
      }
    >
      {reopenMode && (
        <div className="notice notice--warn">
          该关口此前已通过。重新打开会把打回目标阶段置为返工，并作废其后已通过的下游产物；改完后需要重新推进并再次通过本关口。
        </div>
      )}
      {!reopenMode && curStatus !== "awaiting_review" && (
        <div className="notice notice--warn">
          当前关口状态为「{GATE_STATUS_LABEL[curStatus] ?? curStatus}」，只有待审状态可以直接出具评审。
        </div>
      )}

      <div className="review-grid">
        <div className="review-grid__check">
          <div className="sec-label">检查清单</div>
          {gateDef?.checklist?.length ? (
            <ul className="checklist">
              {gateDef.checklist.map((c, i) => (
                <li key={i}>
                  <span className="checklist__box" />
                  <span>{c}</span>
                </li>
              ))}
            </ul>
          ) : (
            <div className="muted">未加载到清单（checklists/gates.yaml）。</div>
          )}
          {!!gateDef?.red_lines?.length && (
            <>
              <div className="sec-label sec-label--bad">红线 · 必须打回</div>
              <ul className="checklist checklist--red">
                {gateDef.red_lines.map((c, i) => (
                  <li key={i}>
                    <span className="checklist__dash" />
                    <span>{c}</span>
                  </li>
                ))}
              </ul>
            </>
          )}
          {!!gateDef?.yellow_lines?.length && (
            <>
              <div className="sec-label sec-label--warn">黄线 · 可记录放行</div>
              <ul className="checklist checklist--yellow">
                {gateDef.yellow_lines.map((c, i) => (
                  <li key={i}>
                    <span className="checklist__dash" />
                    <span>{c}</span>
                  </li>
                ))}
              </ul>
            </>
          )}
          {!!gateDef?.reviewers?.length && (
            <div className="reviewers-line">
              <span className="muted">建议评审：</span>
              {gateDef.reviewers.join(" / ")}
            </div>
          )}
        </div>

        <div className="review-grid__form">
          <div className="row row--2">
            <Field label="评审人">
              <input
                className="input"
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder="如：林导演"
                maxLength={60}
              />
            </Field>
            <Field label="职位 / 角色">
              <input
                className="input"
                value={role}
                onChange={(e) => setRole(e.target.value)}
                placeholder="导演 / 作画监督 / 演出"
                maxLength={60}
              />
            </Field>
          </div>

          {!reopenMode && (
            <Field label="评审结论">
              <div className="seg seg--full">
                <button
                  type="button"
                  className={`seg__btn ${decision === "approve" ? "is-active" : ""}`}
                  onClick={() => setDecision("approve")}
                >
                  通过 Approve
                </button>
                <button
                  type="button"
                  className={`seg__btn seg__btn--danger ${decision === "request_changes" ? "is-active" : ""}`}
                  onClick={() => setDecision("request_changes")}
                >
                  打回 Request changes
                </button>
              </div>
            </Field>
          )}

          {effDecision === "request_changes" && stageOptions.length > 0 && (
            <Field label="打回目标阶段">
              <select className="select" value={targetStage} onChange={(e) => setTargetStage(e.target.value)}>
                {stageOptions.map((o) => (
                  <option key={o.value} value={o.value}>
                    {o.label}
                  </option>
                ))}
              </select>
            </Field>
          )}

          <Field label={effDecision === "approve" ? "评审备注（可选）" : "打回说明"}>
            <textarea
              className="textarea"
              rows={effDecision === "approve" ? 2 : 3}
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
              placeholder={
                effDecision === "approve"
                  ? "记录放行理由或黄线事项…"
                  : "说明哪里不通过、期望如何修改…"
              }
            />
          </Field>

          {effDecision === "request_changes" && (
            <div className="corr-editor">
              <div className="corr-editor__head">
                <div className="sec-label">作監修正指示 · Corrections</div>
                <button type="button" className="btn btn--ghost btn--sm" onClick={addCorrection}>
                  <IconPlus size={13} /> 添加一条
                </button>
              </div>
              {corrections.length === 0 && (
                <div className="muted small">
                  可选。逐条写明修正（赤 = 必须改，黄 = 建议改），会随打回记录一起存档。
                </div>
              )}
              {corrections.map((c, i) => (
                <div className="corr-row" key={i}>
                  <select
                    className={`select corr-row__sev corr-row__sev--${c.severity}`}
                    value={c.severity}
                    onChange={(e) =>
                      patchCorrection(i, { severity: e.target.value as "red" | "yellow" })
                    }
                  >
                    <option value="red">赤 / 必改</option>
                    <option value="yellow">黄 / 建议</option>
                  </select>
                  <input
                    className="input corr-row__ref"
                    value={c.drawing_ref}
                    onChange={(e) => patchCorrection(i, { drawing_ref: e.target.value })}
                    placeholder="G2 / 全局"
                    maxLength={40}
                  />
                  <input
                    className="input corr-row__text"
                    value={c.instruction}
                    onChange={(e) => patchCorrection(i, { instruction: e.target.value })}
                    placeholder="修正内容，例如：右肩偏高，手臂再放低 5°"
                    maxLength={300}
                  />
                  <button
                    type="button"
                    className="btn btn--ghost btn--icon"
                    onClick={() => removeCorrection(i)}
                    aria-label="删除"
                  >
                    <IconTrash size={14} />
                  </button>
                </div>
              ))}
            </div>
          )}

          {error && <div className="form-error">{error}</div>}
        </div>
      </div>
    </Modal>
  );
}
