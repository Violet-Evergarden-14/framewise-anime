import { useEffect, useMemo, useState } from "react";
import { api, ApiError } from "../api";
import { ANGLE_LABEL, SHOT_SIZE_LABEL } from "../pipeline";
import type { BgmCue, CutCharacter, CutDialogue, CutSpec, SfxCue } from "../types";
import { IconPlus, IconTrash } from "./Icons";
import { Modal } from "./Modal";
import { Field, Spinner } from "./ui";

interface Props {
  pid: string;
  cut: CutSpec;
  allCuts: { cut_id: string; duration_frames: number }[];
  targetFrames: number;
  onClose: () => void;
  onSaved: (cut: CutSpec, storyboard: any) => void;
}

const SHOT_SIZES = Object.keys(SHOT_SIZE_LABEL);
const ANGLES = Object.keys(ANGLE_LABEL);
const TRANSITIONS: [string, string][] = [
  ["cut", "cut · 硬切"],
  ["dissolve", "dissolve · 叠化"],
  ["wipe", "wipe · 划像"],
  ["fade_in", "fade_in · 淡入"],
  ["fade_out", "fade_out · 淡出"],
  ["match_cut", "match_cut · 匹配剪辑"],
  ["iris", "iris · 圈入/圈出"],
];
const DIALOGUE_KINDS: [CutDialogue["kind"], string][] = [
  ["dialogue", "台词"],
  ["monologue", "心声"],
  ["narration", "旁白"],
  ["sfx", "人声效果"],
];

interface Draft {
  duration_frames: number;
  shot_size: string;
  camera_angle: string;
  camera_move: string;
  camera_notes: string;
  action: string;
  atmosphere: string;
  time_of_day: string;
  transition_in: string;
  transition_out: string;
  layout_notes: string;
  performance_notes: string;
  notes: string;
  propsText: string;
  characters: CutCharacter[];
  dialogue: CutDialogue[];
  sfx_cues: SfxCue[];
  bgm_cues: BgmCue[];
}

function toDraft(c: CutSpec): Draft {
  return {
    duration_frames: c.duration_frames,
    shot_size: c.shot_size,
    camera_angle: c.camera_angle,
    camera_move: c.camera_move,
    camera_notes: c.camera_notes,
    action: c.action,
    atmosphere: c.atmosphere,
    time_of_day: c.time_of_day,
    transition_in: c.transition_in,
    transition_out: c.transition_out,
    layout_notes: c.layout_notes,
    performance_notes: c.performance_notes,
    notes: c.notes,
    propsText: (c.props || []).join("、"),
    characters: (c.characters || []).map((x) => ({ ...x })),
    dialogue: (c.dialogue || []).map((x) => ({ ...x })),
    sfx_cues: (c.sfx_cues || []).map((x) => ({ ...x })),
    bgm_cues: (c.bgm_cues || []).map((x) => ({ ...x })),
  };
}

export function CutEditDialog({ pid, cut, allCuts, targetFrames, onClose, onSaved }: Props) {
  const orig = useMemo(() => toDraft(cut), [cut]);
  const [d, setD] = useState<Draft>(orig);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const set = <K extends keyof Draft>(k: K, v: Draft[K]) => setD((prev) => ({ ...prev, [k]: v }));

  const others = useMemo(() => allCuts.filter((c) => c.cut_id !== cut.cut_id), [allCuts, cut.cut_id]);
  const othersTotal = others.reduce((a, c) => a + c.duration_frames, 0);
  const durNew = Math.trunc(Number(d.duration_frames) || 0);
  const totalNew = othersTotal + durNew;
  const totalOk = totalNew === targetFrames;
  // 本 cut 缩短了多少帧（负数 = 变长）；差值要由另一个 cut 吸收，总帧数才能保持不变
  const delta = orig.duration_frames - durNew;
  const [compCutId, setCompCutId] = useState("");
  const compCut = others.find((c) => c.cut_id === compCutId) || null;
  const compNew = compCut ? compCut.duration_frames + delta : 0;
  const compOk = !!compCut && compNew >= 1;
  const compensated = delta !== 0 && compOk && !totalOk;

  useEffect(() => {
    if (delta === 0) {
      setCompCutId("");
      return;
    }
    if (others.length === 1 && others[0].duration_frames + delta >= 1) {
      setCompCutId((prev) => (prev === "" ? others[0].cut_id : prev));
    } else {
      setCompCutId((prev) => (prev && others.some((c) => c.cut_id === prev) ? prev : ""));
    }
  }, [delta, others]);

  // -- characters ---------------------------------------------------------
  const addChar = () =>
    set("characters", [
      ...d.characters,
      { character_id: "", expression: "", action: "", note: "" },
    ]);
  const patchChar = (i: number, p: Partial<CutCharacter>) =>
    set("characters", d.characters.map((x, idx) => (idx === i ? { ...x, ...p } : x)));
  const delChar = (i: number) => set("characters", d.characters.filter((_, idx) => idx !== i));

  // -- dialogue -----------------------------------------------------------
  const addDialogue = () =>
    set("dialogue", [
      ...d.dialogue,
      { character_id: "", line: "", emotion: "", timing_hint: "", kind: "dialogue", on_screen: true },
    ]);
  const patchDialogue = (i: number, p: Partial<CutDialogue>) =>
    set("dialogue", d.dialogue.map((x, idx) => (idx === i ? { ...x, ...p } : x)));
  const delDialogue = (i: number) => set("dialogue", d.dialogue.filter((_, idx) => idx !== i));

  // -- sfx cues -----------------------------------------------------------
  const addSfx = () =>
    set("sfx_cues", [
      ...d.sfx_cues,
      { name: "", start_frame: 0, end_frame: Math.max(1, Number(d.duration_frames) || 1), note: "" },
    ]);
  const patchSfx = (i: number, p: Partial<SfxCue>) =>
    set("sfx_cues", d.sfx_cues.map((x, idx) => (idx === i ? { ...x, ...p } : x)));
  const delSfx = (i: number) => set("sfx_cues", d.sfx_cues.filter((_, idx) => idx !== i));

  // -- bgm cues -----------------------------------------------------------
  const addBgm = () =>
    set("bgm_cues", [
      ...d.bgm_cues,
      {
        cue_id: "M-01",
        name: "",
        mood: "",
        start_frame: 0,
        end_frame: Math.max(1, Number(d.duration_frames) || 1),
        intensity: "",
        note: "",
      },
    ]);
  const patchBgm = (i: number, p: Partial<BgmCue>) =>
    set("bgm_cues", d.bgm_cues.map((x, idx) => (idx === i ? { ...x, ...p } : x)));
  const delBgm = (i: number) => set("bgm_cues", d.bgm_cues.filter((_, idx) => idx !== i));

  const buildPatch = (): { patch: Record<string, unknown>; err: string } => {
    const patch: Record<string, unknown> = {};
    const dur = Math.trunc(Number(d.duration_frames) || 0);
    if (dur <= 0) return { patch, err: "时长必须大于 0 帧" };
    const diff = <K extends keyof Draft>(k: K, norm?: (v: Draft[K]) => unknown) => {
      const a = norm ? norm(orig[k]) : orig[k];
      const b = norm ? norm(d[k]) : d[k];
      if (JSON.stringify(a) !== JSON.stringify(b)) patch[k] = b;
    };
    diff("duration_frames", (v) => Math.trunc(Number(v) || 0));
    diff("shot_size");
    diff("camera_angle");
    diff("camera_move");
    diff("camera_notes");
    diff("action");
    diff("atmosphere");
    diff("time_of_day");
    diff("transition_in");
    diff("transition_out");
    diff("layout_notes");
    diff("performance_notes");
    diff("notes");
    diff("propsText", (v) =>
      String(v)
        .split(/[、,，\n]/)
        .map((s) => s.trim())
        .filter(Boolean),
    );
    diff("characters", (v) =>
      v
        .filter((x) => x.character_id.trim() || x.expression.trim() || x.action.trim() || x.note.trim())
        .map((x) => ({
          character_id: x.character_id.trim(),
          expression: x.expression.trim(),
          action: x.action.trim(),
          note: x.note.trim(),
        })),
    );
    diff("dialogue", (v) =>
      v
        .filter((x) => x.line.trim() || x.character_id.trim() || x.emotion.trim() || x.timing_hint.trim())
        .map((x) => ({
          character_id: x.character_id.trim(),
          line: x.line.trim(),
          emotion: x.emotion.trim(),
          timing_hint: x.timing_hint.trim(),
          kind: x.kind,
          on_screen: x.kind === "dialogue" ? x.on_screen : false,
        })),
    );
    const sfx = d.sfx_cues
      .filter((x) => x.name.trim() || x.note.trim())
      .map((x) => ({
        name: x.name.trim(),
        start_frame: Math.trunc(Number(x.start_frame) || 0),
        end_frame: Math.trunc(Number(x.end_frame) || 0),
        note: x.note.trim(),
      }));
    for (const c of sfx) {
      if (!c.name) return { patch, err: "SE 行需要填写声音名称" };
      if (c.start_frame < 0) return { patch, err: `SE「${c.name}」起始帧不能为负` };
      if (c.end_frame <= c.start_frame)
        return { patch, err: `SE「${c.name}」结束帧必须大于起始帧` };
      if (c.end_frame > dur)
        return { patch, err: `SE「${c.name}」结束帧 ${c.end_frame} 超出本 cut 时长 ${dur} 帧` };
    }
    const bgm = d.bgm_cues
      .filter((x) => x.cue_id.trim() || x.name.trim() || x.mood.trim() || x.note.trim())
      .map((x) => ({
        cue_id: x.cue_id.trim() || "M-01",
        name: x.name.trim(),
        mood: x.mood.trim(),
        start_frame: Math.trunc(Number(x.start_frame) || 0),
        end_frame: Math.trunc(Number(x.end_frame) || 0),
        intensity: x.intensity.trim(),
        note: x.note.trim(),
      }));
    for (const c of bgm) {
      if (c.start_frame < 0) return { patch, err: `BGM「${c.name || c.cue_id}」起始帧不能为负` };
      if (c.end_frame <= c.start_frame)
        return { patch, err: `BGM「${c.name || c.cue_id}」结束帧必须大于起始帧` };
      if (c.end_frame > dur)
        return { patch, err: `BGM「${c.name || c.cue_id}」结束帧 ${c.end_frame} 超出本 cut 时长 ${dur} 帧` };
    }
    diff("sfx_cues", () => sfx);
    diff("bgm_cues", () => bgm);
    if (Object.keys(patch).length === 0) return { patch, err: "没有修改任何内容" };
    return { patch, err: "" };
  };

  const save = async () => {
    setError("");
    const { patch, err } = buildPatch();
    if (err) {
      setError(err);
      return;
    }
    if (!totalOk && !compensated) {
      if (delta !== 0 && others.length > 0) {
        setError(
          compCut
            ? `补偿后 ${compCut.cut_id} 的时长为 ${compNew} 帧，必须大于 0 帧；请换一个 cut 或调整时长。`
            : `分镜总帧数为 ${totalNew}，必须等于目标 ${targetFrames}（${targetFrames - totalNew > 0 ? "还差" : "超出"} ${Math.abs(targetFrames - totalNew)} 帧）。请在上方「总帧数补偿」里选一个 cut 吸收差值，让总帧数保持不变。`,
        );
      } else {
        setError(
          `分镜总帧数为 ${totalNew}，必须等于目标 ${targetFrames}（${targetFrames - totalNew > 0 ? "还差" : "超出"} ${Math.abs(targetFrames - totalNew)} 帧）。可调整本 cut 时长，或分别修改其他 cut 的时长。`,
        );
      }
      return;
    }
    setBusy(true);
    try {
      if (compensated && compCut) {
        // one atomic proposal: this cut's patch + the compensating duration on another cut
        const res = await api.patchCuts(pid, {
          [cut.cut_id]: patch,
          [compCut.cut_id]: { duration_frames: compNew },
        });
        onSaved(res.cuts[cut.cut_id], res.storyboard);
      } else {
        const res = await api.patchCut(pid, cut.cut_id, patch);
        onSaved(res.cut, res.storyboard);
      }
    } catch (e) {
      setError(e instanceof ApiError ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Modal
      title={`在线编辑分镜 · ${cut.cut_id}`}
      sub={
        <span>
          Cut #{cut.order} · {cut.scene_id || "—"} · 仅修改分镜字段（cut 主键与顺序不变）。保存后，
          后续阶段将按新分镜重新生成。
        </span>
      }
      onClose={onClose}
      size="xl"
      busy={busy}
      footer={
        <>
          <span className={`modal__foot-note mono ${totalOk || compensated ? "is-ok" : "is-bad"}`}>
            {compensated && compCut ? (
              <>
                本 cut {durNew}f · {compCut.cut_id} {compCut.duration_frames}f → {compNew}f · 总计 {totalNew + delta}f / 目标{" "}
                {targetFrames}f ✓
              </>
            ) : (
              <>
                其他 cut {othersTotal}f + 本 cut {durNew}f = 总计 {totalNew}f / 目标 {targetFrames}f{" "}
                {totalOk ? "✓" : `（${totalNew > targetFrames ? "+" : ""}${totalNew - targetFrames}）`}
              </>
            )}
          </span>
          <button className="btn btn--line" onClick={onClose} disabled={busy}>
            取消
          </button>
          <button className="btn btn--primary" onClick={save} disabled={busy}>
            {busy && <Spinner />}
            保存修改
          </button>
        </>
      }
    >
      <div className="edit-section">
        <div className="sec-label">镜头参数</div>
        <div className="edit-meta">
          <Field label="时长（帧）">
            <input
              className="input mono"
              type="number"
              min={1}
              value={d.duration_frames}
              onChange={(e) => set("duration_frames", Number(e.target.value))}
            />
          </Field>
          {delta !== 0 && others.length > 0 && (
            <Field label="总帧数补偿" hint="分镜总帧数必须等于目标；选一个 cut 吸收差值，保存时一起生效" className="span-2">
              <select className="select" value={compCutId} onChange={(e) => setCompCutId(e.target.value)}>
                <option value="">不补偿（手动调整其它 cut）</option>
                {others.map((c) => {
                  const nv = c.duration_frames + delta;
                  return (
                    <option key={c.cut_id} value={c.cut_id} disabled={nv < 1}>
                      {c.cut_id}：{c.duration_frames}f → {nv < 1 ? `无效（${nv}f）` : `${nv}f`}
                    </option>
                  );
                })}
              </select>
            </Field>
          )}
          <Field label="景别">
            <select
              className="select"
              value={d.shot_size}
              onChange={(e) => set("shot_size", e.target.value)}
            >
              {SHOT_SIZES.map((s) => (
                <option key={s} value={s}>
                  {s} · {SHOT_SIZE_LABEL[s]}
                </option>
              ))}
            </select>
          </Field>
          <Field label="机位角度">
            <select
              className="select"
              value={d.camera_angle}
              onChange={(e) => set("camera_angle", e.target.value)}
            >
              {ANGLES.map((s) => (
                <option key={s} value={s}>
                  {s} · {ANGLE_LABEL[s]}
                </option>
              ))}
            </select>
          </Field>
          <Field label="运镜">
            <input
              className="input mono"
              value={d.camera_move}
              onChange={(e) => set("camera_move", e.target.value)}
              placeholder="LOCKED / TU / PAN …"
              maxLength={30}
            />
          </Field>
          <Field label="时间">
            <input
              className="input"
              value={d.time_of_day}
              onChange={(e) => set("time_of_day", e.target.value)}
              placeholder="afternoon"
              maxLength={40}
            />
          </Field>
          <Field label="入转场">
            <select
              className="select"
              value={d.transition_in}
              onChange={(e) => set("transition_in", e.target.value)}
            >
              {TRANSITIONS.map(([v, l]) => (
                <option key={v} value={v}>
                  {l}
                </option>
              ))}
            </select>
          </Field>
          <Field label="出转场">
            <select
              className="select"
              value={d.transition_out}
              onChange={(e) => set("transition_out", e.target.value)}
            >
              {TRANSITIONS.map(([v, l]) => (
                <option key={v} value={v}>
                  {l}
                </option>
              ))}
            </select>
          </Field>
        </div>
      </div>

      <div className="edit-section">
        <div className="sec-label">内容与氛围</div>
        <div className="form-grid">
          <Field label="动作 / 内容（动作描写）" className="span-2">
            <textarea
              className="textarea"
              rows={2}
              value={d.action}
              onChange={(e) => set("action", e.target.value)}
            />
          </Field>
          <Field label="氛围 · Atmosphere" hint="注入构图 / 原画 / 背景 / 上色的提示词与元数据" className="span-2">
            <input
              className="input"
              value={d.atmosphere}
              onChange={(e) => set("atmosphere", e.target.value)}
              placeholder="如：夏日午后 · 安静 · 怀旧"
            />
          </Field>
          <Field label="运镜说明">
            <textarea
              className="textarea"
              rows={2}
              value={d.camera_notes}
              onChange={(e) => set("camera_notes", e.target.value)}
            />
          </Field>
          <Field label="Layout 指示">
            <textarea
              className="textarea"
              rows={2}
              value={d.layout_notes}
              onChange={(e) => set("layout_notes", e.target.value)}
            />
          </Field>
          <Field label="表演指示">
            <textarea
              className="textarea"
              rows={2}
              value={d.performance_notes}
              onChange={(e) => set("performance_notes", e.target.value)}
            />
          </Field>
          <div className="form-grid__pair">
            <Field label="道具（、分隔）">
              <input
                className="input"
                value={d.propsText}
                onChange={(e) => set("propsText", e.target.value)}
                placeholder="旧站牌、风铃"
              />
            </Field>
            <Field label="备注">
              <input
                className="input"
                value={d.notes}
                onChange={(e) => set("notes", e.target.value)}
              />
            </Field>
          </div>
        </div>
      </div>

      <div className="edit-section">
        <div className="edit-rows__head">
          <div className="sec-label">出场角色</div>
          <button type="button" className="btn btn--ghost btn--sm" onClick={addChar}>
            <IconPlus size={13} /> 添加角色
          </button>
        </div>
        {d.characters.length === 0 && <div className="muted small">无角色。</div>}
        {d.characters.map((c, i) => (
          <div className="edit-row edit-row--char" key={i}>
            <input
              className="input mono"
              value={c.character_id}
              onChange={(e) => patchChar(i, { character_id: e.target.value })}
              placeholder="CH-001"
              aria-label="角色 ID"
            />
            <input
              className="input"
              value={c.expression}
              onChange={(e) => patchChar(i, { expression: e.target.value })}
              placeholder="表情"
              aria-label="表情"
            />
            <input
              className="input"
              value={c.action}
              onChange={(e) => patchChar(i, { action: e.target.value })}
              placeholder="动作"
              aria-label="动作"
            />
            <input
              className="input"
              value={c.note}
              onChange={(e) => patchChar(i, { note: e.target.value })}
              placeholder="备注"
              aria-label="备注"
            />
            <button
              type="button"
              className="btn btn--ghost btn--icon"
              onClick={() => delChar(i)}
              aria-label="删除角色"
            >
              <IconTrash size={14} />
            </button>
          </div>
        ))}
      </div>

      <div className="edit-section">
        <div className="edit-rows__head">
          <div className="sec-label">台词 / 心声 / 旁白</div>
          <button type="button" className="btn btn--ghost btn--sm" onClick={addDialogue}>
            <IconPlus size={13} /> 添加台词
          </button>
        </div>
        {d.dialogue.length === 0 && <div className="muted small">本 cut 无台词。</div>}
        {d.dialogue.map((x, i) => (
          <div className="edit-row edit-row--dialogue" key={i}>
            <div className="edit-row__line1">
              <select
                className="select"
                value={x.kind}
                onChange={(e) =>
                  patchDialogue(i, {
                    kind: e.target.value as CutDialogue["kind"],
                    on_screen: e.target.value === "dialogue" ? x.on_screen : false,
                  })
                }
                aria-label="台词类型"
              >
                {DIALOGUE_KINDS.map(([v, l]) => (
                  <option key={v} value={v}>
                    {l}
                  </option>
                ))}
              </select>
              <input
                className="input mono"
                value={x.character_id}
                onChange={(e) => patchDialogue(i, { character_id: e.target.value })}
                placeholder="角色 ID"
                aria-label="角色 ID"
              />
              <input
                className="input"
                value={x.emotion}
                onChange={(e) => patchDialogue(i, { emotion: e.target.value })}
                placeholder="情绪（轻声、怀念）"
                aria-label="情绪"
              />
              <input
                className="input"
                value={x.timing_hint}
                onChange={(e) => patchDialogue(i, { timing_hint: e.target.value })}
                placeholder="时机提示"
                aria-label="时机提示"
              />
              <label className="check-inline" title="是否在画面内说话（关闭 = OFF-screen）">
                <input
                  type="checkbox"
                  checked={x.on_screen}
                  disabled={x.kind !== "dialogue"}
                  onChange={(e) => patchDialogue(i, { on_screen: e.target.checked })}
                />
                画内
              </label>
              <button
                type="button"
                className="btn btn--ghost btn--icon"
                onClick={() => delDialogue(i)}
                aria-label="删除台词"
              >
                <IconTrash size={14} />
              </button>
            </div>
            <input
              className="input"
              value={x.line}
              onChange={(e) => patchDialogue(i, { line: e.target.value })}
              placeholder="台词文本…"
              aria-label="台词文本"
            />
          </div>
        ))}
      </div>

      <div className="edit-section edit-section--sound">
        <div className="edit-sound-grid">
          <div>
            <div className="edit-rows__head">
              <div className="sec-label">SE · 效果音（帧区间）</div>
              <button type="button" className="btn btn--ghost btn--sm" onClick={addSfx}>
                <IconPlus size={13} /> 添加
              </button>
            </div>
            {d.sfx_cues.length === 0 && <div className="muted small">无 SE。</div>}
            {d.sfx_cues.map((x, i) => (
              <div className="edit-row edit-row--cue" key={i}>
                <input
                  className="input"
                  value={x.name}
                  onChange={(e) => patchSfx(i, { name: e.target.value })}
                  placeholder="蝉鸣 / 风铃"
                  aria-label="SE 名称"
                />
                <input
                  className="input input--num mono"
                  type="number"
                  min={0}
                  value={x.start_frame}
                  onChange={(e) => patchSfx(i, { start_frame: Number(e.target.value) })}
                  aria-label="起始帧"
                  title="起始帧"
                />
                <span className="muted">–</span>
                <input
                  className="input input--num mono"
                  type="number"
                  min={1}
                  value={x.end_frame}
                  onChange={(e) => patchSfx(i, { end_frame: Number(e.target.value) })}
                  aria-label="结束帧"
                  title="结束帧"
                />
                <input
                  className="input"
                  value={x.note}
                  onChange={(e) => patchSfx(i, { note: e.target.value })}
                  placeholder="备注"
                  aria-label="SE 备注"
                />
                <button
                  type="button"
                  className="btn btn--ghost btn--icon"
                  onClick={() => delSfx(i)}
                  aria-label="删除 SE"
                >
                  <IconTrash size={14} />
                </button>
              </div>
            ))}
          </div>
          <div>
            <div className="edit-rows__head">
              <div className="sec-label">BGM · 音乐（cue_id 相同 = 跨 cut 连续）</div>
              <button type="button" className="btn btn--ghost btn--sm" onClick={addBgm}>
                <IconPlus size={13} /> 添加
              </button>
            </div>
            {d.bgm_cues.length === 0 && <div className="muted small">无 BGM。</div>}
            {d.bgm_cues.map((x, i) => (
              <div className="edit-row edit-row--bgm" key={i}>
                <div className="edit-row__line1">
                  <input
                    className="input input--cue mono"
                    value={x.cue_id}
                    onChange={(e) => patchBgm(i, { cue_id: e.target.value })}
                    placeholder="M-01"
                    aria-label="cue_id"
                    title="cue_id：相同 ID 表示同一段连续音乐"
                  />
                  <input
                    className="input"
                    value={x.name}
                    onChange={(e) => patchBgm(i, { name: e.target.value })}
                    placeholder="曲名"
                    aria-label="曲名"
                  />
                  <input
                    className="input input--num mono"
                    type="number"
                    min={0}
                    value={x.start_frame}
                    onChange={(e) => patchBgm(i, { start_frame: Number(e.target.value) })}
                    aria-label="起始帧"
                    title="起始帧"
                  />
                  <span className="muted">–</span>
                  <input
                    className="input input--num mono"
                    type="number"
                    min={1}
                    value={x.end_frame}
                    onChange={(e) => patchBgm(i, { end_frame: Number(e.target.value) })}
                    aria-label="结束帧"
                    title="结束帧"
                  />
                  <select
                    className="select input--cue"
                    value={x.intensity}
                    onChange={(e) => patchBgm(i, { intensity: e.target.value })}
                    aria-label="强度"
                  >
                    <option value="">强度</option>
                    <option value="low">low 弱</option>
                    <option value="medium">medium 中</option>
                    <option value="high">high 强</option>
                  </select>
                  <button
                    type="button"
                    className="btn btn--ghost btn--icon"
                    onClick={() => delBgm(i)}
                    aria-label="删除 BGM"
                  >
                    <IconTrash size={14} />
                  </button>
                </div>
                <div className="edit-row__line1">
                  <input
                    className="input"
                    value={x.mood}
                    onChange={(e) => patchBgm(i, { mood: e.target.value })}
                    placeholder="氛围 / 情绪（安静、怀旧、轻柔）"
                    aria-label="氛围"
                  />
                  <input
                    className="input"
                    value={x.note}
                    onChange={(e) => patchBgm(i, { note: e.target.value })}
                    placeholder="备注"
                    aria-label="BGM 备注"
                  />
                </div>
              </div>
            ))}
          </div>
        </div>
      </div>

      {error && <div className="form-error">{error}</div>}
    </Modal>
  );
}
