import type { ReactNode } from "react";

export function Spinner({ size = 14 }: { size?: number }) {
  return <span className="spinner" style={{ width: size, height: size }} aria-hidden="true" />;
}

export function Tag({
  tone = "muted",
  children,
  title,
}: {
  tone?: "muted" | "ok" | "warn" | "bad" | "blue" | "accent";
  children: ReactNode;
  title?: string;
}) {
  return (
    <span className={`tag tag--${tone}`} title={title}>
      {children}
    </span>
  );
}

export function Empty({ children }: { children: ReactNode }) {
  return <div className="empty">{children}</div>;
}

export function Field({
  label,
  hint,
  children,
  className = "",
}: {
  label: ReactNode;
  hint?: ReactNode;
  children: ReactNode;
  className?: string;
}) {
  return (
    <label className={`field ${className}`}>
      <span className="field__label">{label}</span>
      {children}
      {hint && <span className="field__hint">{hint}</span>}
    </label>
  );
}

export function StatusDot({ status }: { status: string }) {
  const label =
    status === "done" || status === "approved"
      ? "已完成"
      : status === "awaiting_review"
        ? "待审"
        : status === "changes_requested"
          ? "已打回"
          : status === "rework"
            ? "返工"
            : status === "running"
              ? "运行中"
              : "未开始";
  return <span className={`sdot sdot--${status}`} title={label} aria-label={label} />;
}

const QA_META: Record<string, { title: string; hint: string }> = {
  layout_follows_storyboard_camera_and_composition: { title: "构图 / 机位符合分镜", hint: "景别、机位角度、运镜与分镜一致" },
  perspective_and_horizon_consistent: { title: "透视与视平线一致", hint: "消失点、地面透视、视平线高度合理" },
  character_scale_and_placement_reasonable: { title: "人物比例与站位合理", hint: "与背景的比例、站位和遮挡关系正确" },
  key_drawing_count: { title: "关键原画数量", hint: "至少 2 张关键姿态" },
  drawing_files_exist: { title: "原画文件存在", hint: "每张原画文件可读取" },
  timesheet_expands_to_duration: { title: "律表展开覆盖时长", hint: "逐帧展开后等于 cut 时长" },
  key_frames_sorted_and_in_range: { title: "关键帧有序且在范围内", hint: "关键帧升序，位于 [0, duration)" },
  follows_approved_layout: { title: "遵循已通过 Layout", hint: "机位、构图、人物站位与 Layout 一致" },
  character_on_model: { title: "角色在型", hint: "与角色设定 anchors 一致" },
  clean_lineart_ready_for_inbetweening: { title: "线稿干净、可中割", hint: "线条闭合、无多余草线" },
  layers_present: { title: "背景层齐全", hint: "far / mid / fg 三层" },
  all_layer_files_exist: { title: "背景文件存在", hint: "" },
  background_matches_art_bible: { title: "背景符合美术设定", hint: "调色板、时间、风格一致" },
  layer_separation_clean: { title: "分层干净", hint: "远近景分离，便于视差" },
  finish_covers_all_douga_drawings: { title: "上色覆盖全部动画", hint: "" },
  all_finish_files_readable: { title: "上色文件可读", hint: "" },
  palette_design_present: { title: "色指定存在", hint: "" },
  frames_rendered: { title: "全部帧已渲染", hint: "" },
  frame_files_written: { title: "帧文件已落盘", hint: "" },
  cut_video_encoded: { title: "cut 视频已编码", hint: "" },
  cut_video_exists: { title: "cut 视频文件存在", hint: "" },
};

export function qaLabel(name: string): { title: string; hint: string } {
  if (QA_META[name]) return QA_META[name];
  const pretty = name.replace(/_/g, " ");
  return { title: pretty, hint: "" };
}

export function QaBlock({ qa }: { qa: any }) {
  if (!qa || !Array.isArray(qa.checks)) return null;
  const seen = new Set<string>();
  const checks = qa.checks.filter((c: any) => {
    const key = `${c.name}|${c.detail}`;
    if (seen.has(key)) return false;
    seen.add(key);
    return true;
  });
  return (
    <div className="qa">
      <div className="qa__head">
        <span className={`qa__verdict ${qa.passed ? "is-ok" : "is-bad"}`}>
          {qa.passed ? "QA 通过" : "QA 未通过"}
        </span>
        <span className="qa__meta mono">{qa.provenance?.generator || ""}</span>
      </div>
      <ul className="qa__list">
        {checks.map((c: any, i: number) => {
          const meta = qaLabel(c.name);
          return (
            <li key={i} className={`qa__item ${c.passed ? "is-ok" : "is-bad"}`}>
              <span className="qa__mark">{c.passed ? "✓" : "✕"}</span>
              <span className="qa__name" title={c.name}>
                {meta.title}
                {meta.hint && <span className="qa__hint">{meta.hint}</span>}
              </span>
              {c.detail && <span className="qa__detail mono">{c.detail}</span>}
            </li>
          );
        })}
      </ul>
    </div>
  );
}
