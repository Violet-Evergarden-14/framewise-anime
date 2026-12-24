import { useEffect, useRef, useState } from "react";
import { api, ApiError, fileUrl } from "../api";
import { fmtBytes, fmtFrames, fmtTime, SHOT_SIZE_LABEL } from "../pipeline";
import type { CutSpec, Overview } from "../types";
import { CutEditDialog } from "./CutEditDialog";
import { IconEdit, IconPlus, IconStamp, IconUpload } from "./Icons";
import { Empty, QaBlock, Spinner, Tag } from "./ui";

interface Props {
  pid: string;
  overview: Overview;
  tab: string;
  onTab: (tab: string) => void;
  busy: boolean;
  onRun: () => void;
  onRefresh: () => void;
  onToast: (msg: string, kind?: "ok" | "err" | "info") => void;
}

const SOURCE_KINDS: [string, string][] = [
  ["novel", "小说 · novel"],
  ["manga", "漫画 · manga"],
  ["script", "剧本 · script"],
  ["notes", "设定 / 笔记 · notes"],
  ["reference", "参考资料 · reference"],
  ["other", "其他 · other"],
];

function list<T = any>(v: any): T[] {
  return Array.isArray(v) ? (v as T[]) : [];
}

function Swatches({ palette }: { palette: any[] }) {
  const p = list(palette);
  if (!p.length) return null;
  return (
    <div className="swatches">
      {p.map((c, i) => (
        <div className="swatch" key={i} title={`${c.name || c.slot} ${c.hex}${c.usage ? " · " + c.usage : ""}`}>
          <i style={{ background: c.hex || "#888" }} />
          <span className="swatch__name">{c.name || c.slot}</span>
          <span className="swatch__hex mono">{c.hex}</span>
        </div>
      ))}
    </div>
  );
}

function ChipList({ items, tone = "muted", prefix }: { items: any; tone?: "muted" | "ok" | "warn" | "bad" | "blue" | "accent"; prefix?: string }) {
  const arr = list(items);
  if (!arr.length) return null;
  return (
    <div className="chiplist">
      {arr.map((t, i) => (
        <Tag key={i} tone={tone}>
          {prefix}
          {typeof t === "string" ? t : t.name || t.title || JSON.stringify(t)}
        </Tag>
      ))}
    </div>
  );
}

function MissingDoc({ what, busy, onRun, canRun }: { what: string; busy: boolean; onRun: () => void; canRun: boolean }) {
  return (
    <Empty>
      <div>{what}尚未生成。</div>
      {canRun && (
        <button className="btn btn--primary btn--sm" disabled={busy} onClick={onRun} style={{ marginTop: 10 }}>
          {busy && <Spinner />} 生成这一步
        </button>
      )}
    </Empty>
  );
}

function Fig({ pid, src, caption, sub }: { pid: string; src: string; caption?: string; sub?: string }) {
  const [err, setErr] = useState(false);
  if (!src) return null;
  return (
    <figure className="art-fig">
      {err ? <div className="art-fig__err">图片加载失败</div> : <img src={fileUrl(pid, src)} alt={caption || ""} loading="lazy" onError={() => setErr(true)} />}
      {(caption || sub) && (
        <figcaption>
          {caption && <span className="mono">{caption}</span>}
          {sub && <span className="art-fig__sub">{sub}</span>}
        </figcaption>
      )}
    </figure>
  );
}

/* ------------------------------------------------------------------ */
/* 原作 · Sources                                                      */
/* ------------------------------------------------------------------ */

function SourceTab({
  pid,
  overview,
  data,
  busy,
  onRun,
  onRefresh,
  onToast,
  reload,
}: {
  pid: string;
  overview: Overview;
  data: any;
  busy: boolean;
  onRun: () => void;
  onRefresh: () => void;
  onToast: (m: string, k?: "ok" | "err" | "info") => void;
  reload: () => void;
}) {
  const [file, setFile] = useState<File | null>(null);
  const [kind, setKind] = useState("");
  const [notes, setNotes] = useState("");
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState("");
  const inputRef = useRef<HTMLInputElement>(null);
  const [drag, setDrag] = useState(false);

  const upload = async () => {
    if (!file) {
      setError("请选择要上传的原作素材文件");
      return;
    }
    setError("");
    setUploading(true);
    try {
      const entry = await api.uploadSource(pid, file, kind, notes);
      onToast(`已登记原作素材 ${entry.source_id} · ${entry.filename}`, "ok");
      setFile(null);
      setKind("");
      setNotes("");
      if (inputRef.current) inputRef.current.value = "";
      reload();
      onRefresh();
    } catch (e) {
      setError(e instanceof ApiError ? e.message : String(e));
    } finally {
      setUploading(false);
    }
  };

  const sources: any[] = data?.sources || [];
  const preview: string = data?.preview || "";

  return (
    <div className="pre-grid pre-grid--source">
      <div className="doc">
        <div className="doc__head">
          <div>
            <div className="sec-label">已登记素材 · {sources.length}</div>
            <h3 className="doc__h">原作素材 / 原作文本</h3>
          </div>
        </div>
        {sources.length === 0 ? (
          <div className="notice notice--quiet">
            尚未登记原作素材。原创作品可以直接开始；改编作品建议先上传原作（小说 / 剧本 / 漫画说明），这样每条解读都能回到原文引用。
          </div>
        ) : (
          <>
            <table className="tbl tbl--compact">
              <thead>
                <tr>
                  <th>ID</th>
                  <th>类型</th>
                  <th>文件</th>
                  <th>大小</th>
                  <th>登记时间</th>
                  <th>备注</th>
                </tr>
              </thead>
              <tbody>
                {sources.map((s) => (
                  <tr key={s.source_id}>
                    <td className="mono">{s.source_id}</td>
                    <td>{s.kind}</td>
                    <td className="mono small">{s.filename}</td>
                    <td className="mono small">{fmtBytes(s.bytes)}</td>
                    <td className="mono small">{fmtTime(s.added_at)}</td>
                    <td className="small">{s.notes || "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            {preview && (
              <>
                <div className="sec-label" style={{ marginTop: 18 }}>
                  文本预览（前 5000 字）
                </div>
                <pre className="source-preview fangsong">{preview}</pre>
              </>
            )}
          </>
        )}
      </div>

      <div className="doc">
        <div className="sec-label">登记新素材</div>
        <h3 className="doc__h">上传原作 / 参考资料</h3>
        <div
          className={`dropzone ${drag ? "is-drag" : ""}`}
          onDragOver={(e) => {
            e.preventDefault();
            setDrag(true);
          }}
          onDragLeave={() => setDrag(false)}
          onDrop={(e) => {
            e.preventDefault();
            setDrag(false);
            const f = e.dataTransfer.files?.[0];
            if (f) setFile(f);
          }}
          onClick={() => inputRef.current?.click()}
        >
          <input
            ref={inputRef}
            type="file"
            accept=".txt,.md,.docx,.pdf,.png,.jpg,.jpeg,.webp"
            className="visually-hidden"
            onChange={(e) => setFile(e.target.files?.[0] || null)}
          />
          <IconUpload size={22} />
          {file ? (
            <div className="dropzone__file">
              <b>{file.name}</b>
              <span className="mono">{fmtBytes(file.size)}</span>
            </div>
          ) : (
            <div>
              <b>点击选择文件</b>，或把文件拖到这里
              <div className="muted small" style={{ marginTop: 4 }}>
                txt / md / docx（可离线提取文本）· pdf / png / jpg / webp（登记为漫画 / 参考素材）· 上限 40 MB
              </div>
            </div>
          )}
        </div>

        <div className="form-grid" style={{ marginTop: 14 }}>
          <label className="field">
            <span className="field__label">素材类型</span>
            <select className="select" value={kind} onChange={(e) => setKind(e.target.value)}>
              <option value="">自动判断（按扩展名）</option>
              {SOURCE_KINDS.map(([v, l]) => (
                <option key={v} value={v}>
                  {l}
                </option>
              ))}
            </select>
          </label>
          <label className="field">
            <span className="field__label">备注（可选）</span>
            <input
              className="input"
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
              placeholder="例如：原作第 1 章 / 作者授权节选"
              maxLength={200}
            />
          </label>
        </div>

        <div className="doc__actions">
          <button className="btn btn--primary btn--sm" disabled={uploading || !file} onClick={upload}>
            {uploading ? <Spinner /> : <IconPlus size={13} />} 登记素材
          </button>
          {sources.length > 0 && (
            <button className="btn btn--line btn--sm" disabled={busy} onClick={onRun}>
              {busy && <Spinner />} 继续生成
            </button>
          )}
          {sources.length === 0 && !busy && (
            <button className="btn btn--line btn--sm" onClick={onRun}>
              跳过上传，直接生成
            </button>
          )}
        </div>
        {error && <div className="form-error">{error}</div>}
        <div className="muted small" style={{ marginTop: 12 }}>
          当前项目：{overview.title}（{overview.id}）· {overview.kind}
          {overview.sources.length > 0 ? ` · 已有 ${overview.sources.length} 份素材` : ""}
        </div>
      </div>
    </div>
  );
}

/* ------------------------------------------------------------------ */
/* 原作解读 · source_analysis                                          */
/* ------------------------------------------------------------------ */

function AnalysisTab({ data }: { data: any }) {
  const d = data?.doc;
  if (!d) return null;
  const chars = list(d.characters);
  const locs = list(d.world?.locations);
  return (
    <div className="doc doc--wide">
      <div className="doc__head">
        <div>
          <div className="sec-label">P1 · 原作理解 · 读原作</div>
          <h3 className="doc__h">{d.project_id} 原作解读</h3>
        </div>
        <Tag tone="muted">来源 {list(d.sources_used).join(" / ") || "—"}</Tag>
      </div>

      <p className="doc__lead fangsong">{d.logline}</p>
      {d.synopsis_short && <p className="doc__para">{d.synopsis_short}</p>}
      {d.synopsis_long && <p className="doc__para muted">{d.synopsis_long}</p>}

      <div className="doc__cols">
        <div>
          <div className="sec-label">主题 · Themes</div>
          <ChipList items={d.themes} tone="accent" />
          <div className="sec-label" style={{ marginTop: 14 }}>
            母题 · Motifs
          </div>
          <ChipList items={d.motifs} tone="blue" />
        </div>
        <div>
          <div className="sec-label">不可改约束 · Canon constraints</div>
          {list(d.canon_constraints).map((c: any, i: number) => (
            <div className="fact" key={i}>
              <span className="mono fact__id">{c.constraint_id}</span>
              <span className="fact__sev is-high">{c.severity}</span>
              <span>{c.statement}</span>
            </div>
          ))}
          <div className="sec-label" style={{ marginTop: 14 }}>
            待确认问题 · Open questions
          </div>
          {list(d.open_questions).map((q: string, i: number) => (
            <div className="bullet" key={i}>
              {q}
            </div>
          ))}
        </div>
      </div>

      <div className="sec-label" style={{ marginTop: 22 }}>
        角色 · Characters
      </div>
      <div className="card-grid">
        {chars.map((c: any) => (
          <div className="card" key={c.character_id}>
            <div className="card__top">
              <h4 className="card__title">{c.name}</h4>
              <span className="mono small muted">{c.character_id} · {c.role}</span>
            </div>
            <p className="card__lead">{c.summary}</p>
            <dl className="kv kv--tight">
              {c.appearance && (
                <div className="kv__row">
                  <dt className="kv__k">外貌</dt>
                  <dd className="kv__v">{c.appearance}</dd>
                </div>
              )}
              {c.personality && (
                <div className="kv__row">
                  <dt className="kv__k">性格</dt>
                  <dd className="kv__v">{c.personality}</dd>
                </div>
              )}
              {c.speech_style && (
                <div className="kv__row">
                  <dt className="kv__k">语感</dt>
                  <dd className="kv__v">{c.speech_style}</dd>
                </div>
              )}
              {c.motivation && (
                <div className="kv__row">
                  <dt className="kv__k">动机</dt>
                  <dd className="kv__v">{c.motivation}</dd>
                </div>
              )}
              {c.arc && (
                <div className="kv__row">
                  <dt className="kv__k">弧线</dt>
                  <dd className="kv__v">{c.arc}</dd>
                </div>
              )}
            </dl>
            {list(c.evidence).length > 0 && (
              <div className="evidence">
                {list(c.evidence).map((e: any, i: number) => (
                  <blockquote key={i}>
                    <span className="mono">
                      {e.source_id} · {e.locator}
                    </span>
                    <p className="fangsong">“{e.quote}”</p>
                  </blockquote>
                ))}
              </div>
            )}
          </div>
        ))}
      </div>

      <div className="doc__cols" style={{ marginTop: 22 }}>
        <div>
          <div className="sec-label">世界 · World</div>
          <p className="doc__para">{d.world?.setting}</p>
          {list(d.world?.rules).map((r: string, i: number) => (
            <div className="bullet" key={i}>
              {r}
            </div>
          ))}
          {locs.map((l: any) => (
            <div className="card card--flat" key={l.location_id}>
              <div className="card__top">
                <h4 className="card__title">{l.name}</h4>
                <span className="mono small muted">{l.location_id}</span>
              </div>
              <p className="small">{l.description}</p>
              <ChipList items={l.visual_cues} prefix="视觉 · " tone="muted" />
            </div>
          ))}
          {list(d.world?.terminology).length > 0 && (
            <>
              <div className="sec-label" style={{ marginTop: 10 }}>
                术语
              </div>
              <ChipList items={d.world.terminology} />
            </>
          )}
        </div>
        <div>
          <div className="sec-label">时间线 · Timeline</div>
          <ol className="timeline">
            {list(d.timeline).map((t: any, i: number) => (
              <li key={i}>
                <span>{t.event}</span>
                {list(t.source_refs).length > 0 && (
                  <span className="mono small muted">
                    {list(t.source_refs)
                      .map((r: any) => `${r.source_id} ${r.locator || ""}`)
                      .join(" · ")}
                  </span>
                )}
              </li>
            ))}
          </ol>

          <div className="sec-label" style={{ marginTop: 18 }}>
            名场面 · Iconic scenes
          </div>
          {list(d.iconic_scenes).map((s: any) => (
            <div className="fact" key={s.scene_id}>
              <span className="mono fact__id">{s.scene_id}</span>
              <span className="fact__sev is-accent">{s.adaptation_priority}</span>
              <span>
                <b>{s.name}</b> — {s.why_it_matters}
              </span>
            </div>
          ))}

          <div className="sec-label" style={{ marginTop: 18 }}>
            改编风险 · Adaptation risks
          </div>
          {list(d.adaptation_risks).map((r: any, i: number) => (
            <div className="fact" key={i}>
              <span className="fact__sev is-high">{r.severity}</span>
              <span>
                <b>{r.risk}</b> — 对策：{r.mitigation}
              </span>
            </div>
          ))}
        </div>
      </div>

      {list(d.chapter_index).length > 0 && (
        <>
          <div className="sec-label" style={{ marginTop: 22 }}>
            章节索引 · Chapter index
          </div>
          <table className="tbl tbl--compact">
            <thead>
              <tr>
                <th>Ref</th>
                <th>标题</th>
                <th>位置</th>
                <th>摘要</th>
              </tr>
            </thead>
            <tbody>
              {list(d.chapter_index).map((c: any, i: number) => (
                <tr key={i}>
                  <td className="mono small">{c.ref_id}</td>
                  <td>{c.title}</td>
                  <td className="mono small">{c.locator}</td>
                  <td className="small">{c.summary}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </>
      )}
    </div>
  );
}

/* ------------------------------------------------------------------ */
/* 故事圣经 + 系列构成                                                 */
/* ------------------------------------------------------------------ */

function BibleTab({ data }: { data: any }) {
  const b = data?.bible;
  const plan = data?.plan;
  if (!b) return null;
  const p = b.adaptation_policy || {};
  const sg = b.style_guide || {};
  return (
    <div className="doc doc--wide">
      <div className="doc__head">
        <div>
          <div className="sec-label">P2 · 改编 · 故事圣经 / 系列构成</div>
          <h3 className="doc__h">{b.project_id} 故事圣经</h3>
        </div>
        <Tag tone="accent">方针 · {p.faithfulness || "—"}</Tag>
      </div>

      <p className="doc__lead fangsong">{p.adaptation_notes || p.tone}</p>

      <div className="doc__cols">
        <div>
          <div className="sec-label">改编方针 · Adaptation policy</div>
          <dl className="kv">
            <div className="kv__row">
              <dt className="kv__k">忠实度</dt>
              <dd className="kv__v mono">{p.faithfulness}</dd>
            </div>
            <div className="kv__row">
              <dt className="kv__k">基调</dt>
              <dd className="kv__v">{p.tone}</dd>
            </div>
            <div className="kv__row">
              <dt className="kv__k">目标受众</dt>
              <dd className="kv__v">{p.target_audience}</dd>
            </div>
          </dl>
          <div className="sec-label" style={{ marginTop: 12 }}>
            Must keep · 必须保留
          </div>
          <ul className="ticks">
            {list(p.must_keep).map((x: string, i: number) => (
              <li key={i}>{x}</li>
            ))}
          </ul>
          <div className="sec-label sec-label--bad" style={{ marginTop: 12 }}>
            Forbidden · 禁止
          </div>
          <ul className="ticks ticks--red">
            {list(p.forbidden).map((x: string, i: number) => (
              <li key={i}>{x}</li>
            ))}
          </ul>
          <div className="sec-label" style={{ marginTop: 12 }}>
            May change · 可改
          </div>
          <ul className="ticks">
            {list(p.may_change).map((x: string, i: number) => (
              <li key={i}>{x}</li>
            ))}
          </ul>
        </div>
        <div>
          <div className="sec-label">风格指南 · Style guide</div>
          <dl className="kv">
            {Object.entries(sg).map(([k, v]) => (
              <div className="kv__row" key={k}>
                <dt className="kv__k mono">{k}</dt>
                <dd className="kv__v">{String(v)}</dd>
              </div>
            ))}
          </dl>
          <div className="sec-label" style={{ marginTop: 12 }}>
            连续性规则 · Continuity rules
          </div>
          <ul className="ticks">
            {list(b.continuity_rules).map((x: string, i: number) => (
              <li key={i}>{x}</li>
            ))}
          </ul>
          <div className="sec-label" style={{ marginTop: 12 }}>
            主题 / 母题 / 不可改
          </div>
          <ChipList items={b.themes} tone="accent" />
          <ChipList items={b.motifs} tone="blue" />
          <ChipList items={b.do_not_change} tone="bad" />
        </div>
      </div>

      <div className="sec-label" style={{ marginTop: 22 }}>
        角色圣经 · Characters
      </div>
      <div className="card-grid">
        {list(b.characters).map((c: any) => (
          <div className="card" key={c.character_id}>
            <div className="card__top">
              <h4 className="card__title">{c.name}</h4>
              <span className="mono small muted">{c.character_id} · {c.role}</span>
            </div>
            <dl className="kv kv--tight">
              {c.identity_notes && (
                <div className="kv__row">
                  <dt className="kv__k">身份</dt>
                  <dd className="kv__v">{c.identity_notes}</dd>
                </div>
              )}
              {c.personality_notes && (
                <div className="kv__row">
                  <dt className="kv__k">性格</dt>
                  <dd className="kv__v">{c.personality_notes}</dd>
                </div>
              )}
              {c.speech_style && (
                <div className="kv__row">
                  <dt className="kv__k">语感</dt>
                  <dd className="kv__v">{c.speech_style}</dd>
                </div>
              )}
              {c.arc && (
                <div className="kv__row">
                  <dt className="kv__k">弧线</dt>
                  <dd className="kv__v">{c.arc}</dd>
                </div>
              )}
            </dl>
            {list(c.must_match_features).length > 0 && (
              <>
                <div className="minilabel">must_match_features（设定必须还原）</div>
                <ChipList items={c.must_match_features} tone="blue" />
              </>
            )}
            {c.design_notes && <p className="small muted" style={{ marginTop: 8 }}>{c.design_notes}</p>}
          </div>
        ))}
      </div>

      <div className="doc__cols" style={{ marginTop: 22 }}>
        <div>
          <div className="sec-label">世界 · World</div>
          <p className="doc__para">{b.world?.setting_summary}</p>
          {list(b.world?.rules).map((r: string, i: number) => (
            <div className="bullet" key={i}>
              {r}
            </div>
          ))}
          {list(b.world?.locations).map((l: any) => (
            <div className="card card--flat" key={l.location_id}>
              <div className="card__top">
                <h4 className="card__title">{l.name}</h4>
                <span className="mono small muted">{l.location_id}</span>
              </div>
              <p className="small">{l.description}</p>
              <ChipList items={l.time_variants} prefix="时间 · " />
              <ChipList items={l.visual_cues} prefix="视觉 · " />
            </div>
          ))}
          <ChipList items={b.world?.glossary} prefix="术语 · " />
        </div>
        <div>
          <div className="sec-label">系列构成 · Series plan</div>
          {plan ? (
            <>
              <p className="doc__para">
                共 {plan.total_episodes} 集 · {plan.arc_summary}
              </p>
              {list(plan.episodes).map((e: any) => (
                <div className="card card--flat" key={e.episode_id}>
                  <div className="card__top">
                    <h4 className="card__title">
                      {e.episode_id} · {e.title}
                    </h4>
                    <span className="mono small muted">{e.target_duration_sec}s</span>
                  </div>
                  <p className="small">{e.logline}</p>
                  <ol className="beats">
                    {list(e.beats).map((x: any, i: number) => (
                      <li key={i}>{typeof x === "string" ? x : x.summary || x.description || JSON.stringify(x)}</li>
                    ))}
                  </ol>
                  {e.cliffhanger && <p className="small muted">悬念：{e.cliffhanger}</p>}
                </div>
              ))}
            </>
          ) : (
            <div className="muted small">系列构成尚未生成。</div>
          )}
        </div>
      </div>
    </div>
  );
}

/* ------------------------------------------------------------------ */
/* 剧本 · Screenplay                                                   */
/* ------------------------------------------------------------------ */

const BEAT_TYPE_LABEL: Record<string, string> = {
  action: "动作描写",
  dialogue: "台词",
  monologue: "独白",
  narration: "旁白",
  transition: "転換",
  sfx: "効果音",
};

function ScreenplayTab({ data }: { data: any }) {
  const d = data?.doc;
  if (!d) return null;
  return (
    <div className="script">
      <div className="script__paper">
        <div className="script__head">
          <div className="script__no mono">脚本 · {d.episode_id}</div>
          <h2 className="script__title">{d.title}</h2>
          <div className="script__logline fangsong">{d.logline}</div>
        </div>
        {list(d.scenes).map((s: any) => (
          <section className="scene" key={s.scene_id}>
            <div className="scene__slug">
              <span className="scene__no mono">{s.scene_id}</span>
              <span>{s.int_ext === "EXT" ? "外景" : s.int_ext === "INT" ? "内景" : s.int_ext}</span>
              <span className="scene__slug-text">{s.slug}</span>
              <span className="scene__loc mono">
                {s.location_id} · {s.time_of_day}
              </span>
            </div>
            {s.summary && <div className="scene__summary">{s.summary}</div>}
            {list(s.beats).map((b: any) => {
              const type = b.type || "action";
              if (type === "dialogue" || type === "monologue") {
                return (
                  <div className="beat beat--line" key={b.beat_id}>
                    <div className="beat__who mono">
                      {b.character_id}
                      {b.emotion ? <span className="beat__em">（{b.emotion}）</span> : null}
                    </div>
                    <div className="beat__line fangsong">
                      「{b.line}」
                      {type === "monologue" && <span className="beat__tag">心声</span>}
                    </div>
                  </div>
                );
              }
              if (type === "narration") {
                return (
                  <div className="beat beat--line beat--narration" key={b.beat_id}>
                    <div className="beat__who mono">旁白</div>
                    <div className="beat__line fangsong">「{b.line || b.description}」</div>
                  </div>
                );
              }
              return (
                <div className="beat beat--action" key={b.beat_id}>
                  <span className="beat__type mono">{BEAT_TYPE_LABEL[type] || type}</span>
                  <span className="beat__desc">{b.description}</span>
                </div>
              );
            })}
            <div className="scene__est mono">目安 {s.est_duration_sec}s</div>
          </section>
        ))}
      </div>
      <aside className="script__side">
        <div className="sec-label">场景一览</div>
        {list(d.scenes).map((s: any) => (
          <div className="script__side-item" key={s.scene_id}>
            <span className="mono">{s.scene_id}</span>
            <span>{s.slug}</span>
          </div>
        ))}
        <dl className="kv" style={{ marginTop: 14 }}>
          <div className="kv__row">
            <dt className="kv__k">目标时长</dt>
            <dd className="kv__v mono">{overviewDur(d)}</dd>
          </div>
          <div className="kv__row">
            <dt className="kv__k">出处</dt>
            <dd className="kv__v mono small">{d.provenance?.generator || "—"}</dd>
          </div>
        </dl>
      </aside>
    </div>
  );
}

function overviewDur(d: any): string {
  return d?.est_duration_sec != null ? `${d.est_duration_sec}s` : "—";
}

/* ------------------------------------------------------------------ */
/* 分镜表 · Storyboard (with online editing)                            */
/* ------------------------------------------------------------------ */

function StoryboardTab({
  pid,
  overview,
  data,
  busy,
  initialEditCut,
  onEditConsumed,
  onRefresh,
  onToast,
  reload,
}: {
  pid: string;
  overview: Overview;
  data: any;
  busy: boolean;
  initialEditCut?: string | null;
  onEditConsumed?: () => void;
  onRefresh: () => void;
  onToast: (m: string, k?: "ok" | "err" | "info") => void;
  reload: () => void;
}) {
  const [editCut, setEditCut] = useState<CutSpec | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const sb = data?.storyboard;
  const editable: boolean = !!data?.editable;
  const reason: string = data?.edit_reason || "";
  const ep = overview.state.episode;
  const needSubmit = ep.stages.storyboard === "rework" && ep.gates.storyboard === "changes_requested";
  const editApplied = useRef(false);
  useEffect(() => {
    if (!initialEditCut || editApplied.current || !sb || !editable) return;
    const target = (sb.cuts || []).find((c: any) => c.cut_id === initialEditCut);
    if (target) {
      editApplied.current = true;
      setEditCut(target as CutSpec);
      onEditConsumed?.();
    }
  }, [initialEditCut, sb, editable, onEditConsumed]);
  if (!sb) return null;
  const cuts: CutSpec[] = list(sb.cuts).slice().sort((a, b) => a.order - b.order);

  const submit = async () => {
    setSubmitting(true);
    try {
      await api.submitStoryboard(pid);
      onToast("已提交 Gate A 复审", "ok");
      reload();
      onRefresh();
    } catch (e) {
      onToast(e instanceof ApiError ? e.message : String(e), "err");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="doc doc--wide">
      <div className="doc__head">
        <div>
          <div className="sec-label">P4 · 分镜</div>
          <h3 className="doc__h">{sb.title || overview.title}</h3>
          <div className="doc__meta mono">
            {cuts.length} cuts · {sb.total_duration_frames} frames · {sb.fps} fps · target{" "}
            {Math.round(overview.format.target_runtime_sec * overview.format.fps)}f
          </div>
        </div>
        <div className="doc__head-actions">
          {editable ? <Tag tone="accent">在线编辑窗口开启</Tag> : <Tag tone="muted">已锁定 / 不可编辑</Tag>}
          {editable && needSubmit && (
            <button className="btn btn--primary btn--sm" disabled={submitting} onClick={submit}>
              {submitting ? <Spinner /> : <IconStamp size={13} />} 完成修订 · 提交复审
            </button>
          )}
        </div>
      </div>

      <div className={`notice ${editable ? "notice--edit" : "notice--quiet"}`}>
        {editable ? (
          needSubmit ? (
            <>
              分镜被打回（第 {ep.reworks.storyboard} 次返工）：可以直接在线修改各 cut 的字段，改完点右上角「完成修订 · 提交复审」回到待审；若点顶部的「重新生成」或右上角「继续生成」，AI 会重新生成整份分镜并覆盖在线修改。
            </>
          ) : (
            <>
              Gate A 待审：可以在线修改每个 cut 的时长、景别、机位、运镜、动作、台词、氛围（atmosphere）与 SE / BGM
              帧时机；保存即写入分镜文档并同步校验（总帧数必须等于目标 {Math.round(overview.format.target_runtime_sec * overview.format.fps)} 帧）。
              Gate A 通过后自动锁定，再改需走打回 / 重新打开。
            </>
          )
        ) : (
          <>{reason || "分镜当前不可在线编辑。"}</>
        )}
      </div>

      <div className="sb-table-wrap">
        <table className="tbl sb-table">
          <thead>
            <tr>
              <th style={{ width: 44 }}>#</th>
              <th style={{ width: 64 }}>CUT</th>
              <th style={{ width: 76 }}>时长</th>
              <th style={{ width: 150 }}>景别 · 机位 · 运镜</th>
              <th>动作 / 内容 · 台词</th>
              <th style={{ width: 190 }}>氛围 · SE / BGM</th>
              <th style={{ width: 60 }}>编辑</th>
            </tr>
          </thead>
          <tbody>
            {cuts.map((c) => (
              <tr key={c.cut_id}>
                <td className="mono muted">{c.order}</td>
                <td>
                  <span className="mono sb-cutid">{c.cut_id}</span>
                  {c.reuse_of && <span className="tag tag--muted" style={{ marginLeft: 4 }}>兼用 {c.reuse_of}</span>}
                </td>
                <td className="mono">
                  {c.duration_frames}f
                  <div className="small muted">{(c.duration_frames / (sb.fps || 24)).toFixed(2)}s</div>
                </td>
                <td className="small">
                  <div>
                    <b>{c.shot_size}</b> {SHOT_SIZE_LABEL[c.shot_size] || ""}
                  </div>
                  <div className="muted">
                    {c.camera_angle} · {c.camera_move}
                  </div>
                  <div className="muted">
                    {c.transition_in} → {c.transition_out}
                  </div>
                </td>
                <td>
                  <div className="sb-action">{c.action}</div>
                  {c.characters.length > 0 && (
                    <div className="sb-chars">
                      {c.characters.map((ch, i) => (
                        <span className="char-chip char-chip--sm" key={i}>
                          <b className="mono">{ch.character_id}</b> {ch.expression}
                          {ch.action ? ` · ${ch.action}` : ""}
                        </span>
                      ))}
                    </div>
                  )}
                  {c.dialogue.length > 0 && (
                    <div className="sb-dialogue">
                      {c.dialogue.map((dl, i) => (
                        <div className="sb-line" key={i}>
                          <span className="sb-line__kind">
                            {dl.kind === "dialogue" ? "台词" : dl.kind === "monologue" ? "心声" : dl.kind === "narration" ? "旁白" : "人声"}
                          </span>
                          <span className="mono sb-line__who">{dl.character_id || "—"}</span>
                          <span className="fangsong sb-line__text">「{dl.line}」</span>
                          {dl.emotion && <span className="muted small">{dl.emotion}</span>}
                          {!dl.on_screen && <span className="tag tag--muted">OFF</span>}
                        </div>
                      ))}
                    </div>
                  )}
                </td>
                <td className="small">
                  {c.atmosphere && <div className="sb-atmo">{c.atmosphere}</div>}
                  {c.sfx_cues.map((s, i) => (
                    <div className="sb-cue" key={`s${i}`}>
                      <span className="sb-cue__k">SE</span> {s.name}
                      <span className="mono muted">
                        {s.start_frame}–{s.end_frame}f
                      </span>
                    </div>
                  ))}
                  {c.bgm_cues.map((b, i) => (
                    <div className="sb-cue sb-cue--bgm" key={`b${i}`} title={b.mood + (b.note ? "\n" + b.note : "")}>
                      <span className="sb-cue__k">BGM</span>
                      <span className="mono">{b.cue_id}</span> {b.name}
                      <span className="mono muted">
                        {b.start_frame}–{b.end_frame}f
                      </span>
                      {b.mood && <div className="sb-cue__mood">{b.mood}</div>}
                    </div>
                  ))}
                </td>
                <td>
                  <button
                    className="btn btn--ghost btn--icon"
                    disabled={!editable}
                    title={editable ? `编辑 ${c.cut_id}` : reason || "不可编辑"}
                    onClick={() => setEditCut(c)}
                    aria-label={`编辑 ${c.cut_id}`}
                  >
                    <IconEdit size={15} />
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {list(sb.continuity_notes).length > 0 && (
        <>
          <div className="sec-label" style={{ marginTop: 16 }}>
            连续性备注
          </div>
          <ul className="ticks">
            {list(sb.continuity_notes).map((n: string, i: number) => (
              <li key={i}>{n}</li>
            ))}
          </ul>
        </>
      )}

      {editCut && (
        <CutEditDialog
          key={editCut.cut_id}
          pid={pid}
          cut={editCut}
          allCuts={cuts.map((c) => ({ cut_id: c.cut_id, duration_frames: c.duration_frames }))}
          targetFrames={Math.round(overview.format.target_runtime_sec * overview.format.fps)}
          onClose={() => setEditCut(null)}
          onSaved={() => {
            setEditCut(null);
            reload();
            onRefresh();
            onToast("已保存分镜修改", "ok");
          }}
        />
      )}
    </div>
  );
}

/* ------------------------------------------------------------------ */
/* 设定 · Design                                                       */
/* ------------------------------------------------------------------ */

function DesignTab({ pid, data }: { pid: string; data: any }) {
  const reg = data?.registry;
  const chars: any[] = data?.characters || [];
  const art = data?.art_bible;
  return (
    <div className="doc doc--wide">
      <div className="doc__head">
        <div>
          <div className="sec-label">P5 · 设定 · 角色设计 · 美术 · 色彩</div>
          <h3 className="doc__h">角色设定 · 美术设定</h3>
        </div>
        {reg && (
          <div className="chiplist">
            {list(reg.assets).map((a: any) => (
              <Tag key={a.asset_id} tone={a.status === "locked" ? "ok" : "muted"}>
                <span className="mono">{a.asset_id}</span> {a.name} · {a.status}
              </Tag>
            ))}
          </div>
        )}
      </div>

      {data?.editable != null && (
        <div className={`notice ${data.editable ? "notice--edit" : "notice--quiet"}`}>
          {data.editable
            ? "设定待审：可以让 AI 助手改设定（例如「把阿澈的服装改成黄色雨衣」「把美术色调改成暖黄」），也可以让它重画设定图（「把阿澈的设定图重画得更开朗」）；修改会先给出方案，点『应用』后生效。设定定稿（Gate B）通过后自动锁定。"
            : data.edit_reason || "设定当前不可在线修改。"}
        </div>
      )}

      {chars.length === 0 && !art && <Empty>设定尚未生成 — 完成「定设定」这一步后在这里查看角色与美术设定。</Empty>}

      {chars.map((sh) => (
        <section className="design-char" key={sh.character_id}>
          <div className="design-char__head">
            <div>
              <h4 className="design-char__name">{sh.name}</h4>
              <span className="mono small muted">
                {sh.character_id} · {sh.role} · v{sh.version}
              </span>
            </div>
            <div className="design-char__prop mono small">
              {sh.proportions?.height} · {sh.proportions?.head_body_ratio} · {sh.proportions?.age}
            </div>
          </div>

          <div className="design-char__imgs">
            <div>
              <div className="minilabel">三面图 · Turnaround</div>
              <div className="art-grid art-grid--chars">
                {list(sh.turnaround).map((t: any) => (
                  <Fig key={t.file} pid={pid} src={t.file} caption={t.label} sub={t.note} />
                ))}
              </div>
            </div>
            <div>
              <div className="minilabel">表情集 · Expressions</div>
              <div className="art-grid art-grid--expr">
                {list(sh.expressions).map((t: any) => (
                  <Fig key={t.file} pid={pid} src={t.file} caption={t.label} />
                ))}
              </div>
            </div>
          </div>

          <div className="doc__cols">
            <div>
              <div className="minilabel">特征 · Features</div>
              <ul className="ticks">
                {list(sh.features).map((f: string, i: number) => (
                  <li key={i}>{f}</li>
                ))}
              </ul>
              <div className="minilabel" style={{ marginTop: 10 }}>
                一致性锚点 · must not drift
              </div>
              <ChipList items={sh.consistency_anchors} tone="blue" />
              <div className="minilabel" style={{ marginTop: 10 }}>
                禁止出现 · Avoid
              </div>
              <ChipList items={sh.avoid} tone="bad" />
            </div>
            <div>
              <div className="minilabel">色指定 · Palette</div>
              <Swatches palette={sh.palette} />
              <div className="minilabel" style={{ marginTop: 10 }}>
                固定 Prompt（角色一致性）
              </div>
              <div className="promptbox mono small">{sh.prompt_positive}</div>
              {sh.prompt_negative && (
                <>
                  <div className="minilabel" style={{ marginTop: 8 }}>
                    Negative
                  </div>
                  <div className="promptbox promptbox--neg mono small">{sh.prompt_negative}</div>
                </>
              )}
            </div>
          </div>
        </section>
      ))}

      {art && (
        <section className="design-art">
          <div className="sec-label" style={{ marginTop: 10 }}>
            美术设定 · Art bible
          </div>
          <div className="doc__cols">
            <div>
              <div className="minilabel">风格指南 · Style guide</div>
              <dl className="kv">
                {Object.entries(art.style_guide || {}).map(([k, v]) => (
                  <div className="kv__row" key={k}>
                    <dt className="kv__k mono">{k}</dt>
                    <dd className="kv__v">{String(v)}</dd>
                  </div>
                ))}
              </dl>
              {list(art.art_board_files).length > 0 && (
                <>
                  <div className="minilabel" style={{ marginTop: 10 }}>
                    美术板 · Art board
                  </div>
                  <div className="art-grid art-grid--wide">
                    {list(art.art_board_files).map((f: string, i: number) => (
                      <Fig key={f} pid={pid} src={f} caption={`artboard ${i + 1}`} />
                    ))}
                  </div>
                </>
              )}
            </div>
            <div>
              <div className="minilabel">色彩脚本 · Color script</div>
              {list(art.color_script).map((cs: any, i: number) => (
                <div className="card card--flat" key={i}>
                  <div className="card__top">
                    <h4 className="card__title">
                      {cs.scene_id} · {cs.mood}
                    </h4>
                  </div>
                  <Swatches palette={cs.palette} />
                  {cs.notes && <p className="small muted">{cs.notes}</p>}
                </div>
              ))}
              <div className="minilabel" style={{ marginTop: 10 }}>
                场景 · Locations
              </div>
              {list(art.locations).map((l: any) => (
                <div className="card card--flat" key={l.location_id}>
                  <div className="card__top">
                    <h4 className="card__title">{l.name}</h4>
                    <span className="mono small muted">
                      {l.location_id} · {l.time_of_day}
                    </span>
                  </div>
                  <p className="small">{l.description}</p>
                  <Swatches palette={l.palette} />
                  {list(l.reference_files).length > 0 && (
                    <div className="art-grid art-grid--dense" style={{ marginTop: 8 }}>
                      {list(l.reference_files).map((f: string, i: number) => (
                        <Fig key={f} pid={pid} src={f} caption={f.split("/").pop() || `ref ${i + 1}`} />
                      ))}
                    </div>
                  )}
                </div>
              ))}
              {art.notes && <p className="small muted" style={{ marginTop: 8 }}>{art.notes}</p>}
            </div>
          </div>
        </section>
      )}
    </div>
  );
}

/* ------------------------------------------------------------------ */
/* 編集 · 成片                                                          */
/* ------------------------------------------------------------------ */

function EditTab({ pid, overview, data }: { pid: string; overview: Overview; data: any }) {
  const el = data?.edit_list;
  const dt = data?.dialogue_timing;
  const qc = data?.episode_qc;
  if (!el && !qc) return null;
  const video = el?.output_video || `episodes/${overview.episode_id}/episode.mp4`;
  const firstCut = overview.storyboard?.cuts?.[0];
  const poster = firstCut
    ? `episodes/${overview.episode_id}/cuts/${firstCut.cut_id}/composite/frames/f${String(
        Math.floor(firstCut.duration_frames * 0.3),
      ).padStart(4, "0")}.png`
    : "";
  return (
    <div className="doc doc--wide">
      <div className="doc__head">
        <div>
          <div className="sec-label">Post · 编辑 · 定剪 / 全片 QC</div>
          <h3 className="doc__h">{overview.title} · 成片 {overview.episode_id}</h3>
          {el && (
            <div className="doc__meta mono">
              {list(el.cuts).length} cuts · {el.total_duration_frames} frames · {el.fps} fps ·{" "}
              {list(el.cuts).reduce((a: number, c: any) => a + (c.duration_frames || 0), 0)}f
            </div>
          )}
        </div>
      </div>

      <div className="pre-grid pre-grid--edit">
        <div>
          <video
            className="art-video"
            controls
            preload="metadata"
            poster={poster ? fileUrl(pid, poster, overview.state.updated_at) : undefined}
            src={fileUrl(pid, video, overview.state.updated_at)}
          />
          <div className="muted small mono" style={{ marginTop: 6 }}>
            {video}
          </div>
        </div>
        <div>{qc ? <QaBlock qa={qc} /> : <div className="muted small">全片 QC 尚未生成。</div>}</div>
      </div>

      {el && (
        <>
          <div className="sec-label" style={{ marginTop: 18 }}>
            剪辑表 · Edit list
          </div>
          <table className="tbl tbl--compact">
            <thead>
              <tr>
                <th>#</th>
                <th>CUT</th>
                <th>时长</th>
                <th>转场</th>
                <th>源文件</th>
              </tr>
            </thead>
            <tbody>
              {list(el.cuts).map((c: any) => (
                <tr key={c.cut_id}>
                  <td className="mono">{c.order}</td>
                  <td className="mono">{c.cut_id}</td>
                  <td className="mono">{c.duration_frames}f</td>
                  <td className="mono small">{c.transition}</td>
                  <td className="mono small muted">{c.source_file}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </>
      )}

      {dt && list(dt.items).length > 0 && (
        <>
          <div className="sec-label" style={{ marginTop: 18 }}>
            全集台词时间表 · Dialogue timing（绝对帧）
          </div>
          <table className="tbl tbl--compact">
            <thead>
              <tr>
                <th>区间（全集帧）</th>
                <th>CUT</th>
                <th>角色</th>
                <th>类型</th>
                <th>台词</th>
                <th>备注</th>
              </tr>
            </thead>
            <tbody>
              {list(dt.items).map((it: any, i: number) => (
                <tr key={i}>
                  <td className="mono">
                    {it.episode_start_frame}–{it.episode_end_frame}f
                  </td>
                  <td className="mono">{it.cut_id}</td>
                  <td className="mono">{it.character_id}</td>
                  <td className="small">
                    {it.kind}
                    {it.on_screen === false ? " · OFF" : ""}
                  </td>
                  <td className="fangsong">「{it.line}」</td>
                  <td className="small muted">{it.note}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </>
      )}
    </div>
  );
}

/* ------------------------------------------------------------------ */
/* Main                                                                */
/* ------------------------------------------------------------------ */

export interface DocPanelProps {
  pid: string;
  overview: Overview;
  tab: string;
  busy: boolean;
  /** bump to force a refetch (e.g. after the AI assistant touched artifacts) */
  externalRev?: number;
  /** deep link (?edit=C001): open the storyboard editor for this cut once editable */
  initialEditCut?: string | null;
  onEditConsumed?: () => void;
  onRun: () => void;
  onRefresh: () => void;
  onToast: (m: string, k?: "ok" | "err" | "info") => void;
}

/** One document panel (原作素材 / 原作解读 / 故事圣经 / 剧本 / 分镜 / 设定 / 編集) used inside work-order steps. */
export function DocPanel({
  pid,
  overview,
  tab,
  busy,
  externalRev,
  initialEditCut,
  onEditConsumed,
  onRun,
  onRefresh,
  onToast,
}: DocPanelProps) {
  const [data, setData] = useState<{ tab: string; v: any } | null>(null);
  const [loading, setLoading] = useState(false);
  const [err, setErr] = useState("");
  const [rev, setRev] = useState(0);
  const reload = () => setRev((r) => r + 1);

  useEffect(() => {
    let alive = true;
    setLoading(true);
    setErr("");
    const load = async (): Promise<any> => {
      switch (tab) {
        case "source":
          return api.sources(pid);
        case "analysis":
          return { doc: await api.doc(pid, "source_analysis") };
        case "bible": {
          const [bible, plan] = await Promise.all([api.doc(pid, "story_bible"), api.doc(pid, "series_plan")]);
          return { bible, plan };
        }
        case "screenplay":
          return { doc: await api.doc(pid, "screenplay") };
        case "storyboard":
          try {
            return await api.storyboard(pid);
          } catch (e) {
            if (e instanceof ApiError && e.status === 404) {
              // 分镜还没生成：当作空文档，让 MissingDoc 提示，而不是报错
              return { storyboard: null, editable: false, edit_reason: "", episode_id: "" };
            }
            throw e;
          }
        case "design":
          return api.design(pid);
        case "edit": {
          const [edit_list, dialogue_timing, episode_qc] = await Promise.all([
            api.doc(pid, "edit_list"),
            api.doc(pid, "dialogue_timing"),
            api.doc(pid, "episode_qc"),
          ]);
          return { edit_list, dialogue_timing, episode_qc };
        }
        default:
          return null;
      }
    };
    load()
      .then((v) => {
        if (!alive) return;
        setData({ tab, v });
        setLoading(false);
      })
      .catch((e) => {
        if (!alive) return;
        setErr(e instanceof ApiError ? e.message : String(e));
        setData(null);
        setLoading(false);
      });
    return () => {
      alive = false;
    };
  }, [pid, tab, overview.state.updated_at, overview.storyboard_editable, overview.design_editable, externalRev, rev]);

  const v = data && data.tab === tab ? data.v : null;
  const canRun = !overview.complete && !busy;

  let body: React.ReactNode = null;
  if (!v && !loading && !err) body = null;
  else if (v) {
    switch (tab) {
      case "source":
        body = (
          <SourceTab
            pid={pid}
            overview={overview}
            data={v}
            busy={busy}
            onRun={onRun}
            onRefresh={onRefresh}
            onToast={onToast}
            reload={reload}
          />
        );
        break;
      case "analysis":
        body = v.doc ? <AnalysisTab data={v} /> : <MissingDoc what="原作解读" busy={busy} onRun={onRun} canRun={canRun} />;
        break;
      case "bible":
        body = v.bible ? <BibleTab data={v} /> : <MissingDoc what="故事圣经" busy={busy} onRun={onRun} canRun={canRun} />;
        break;
      case "screenplay":
        body = v.doc ? <ScreenplayTab data={v} /> : <MissingDoc what="剧本" busy={busy} onRun={onRun} canRun={canRun} />;
        break;
      case "storyboard":
        body = v.storyboard ? (
          <StoryboardTab
            pid={pid}
            overview={overview}
            data={v}
            busy={busy}
            initialEditCut={initialEditCut}
            onEditConsumed={onEditConsumed}
            onRefresh={onRefresh}
            onToast={onToast}
            reload={reload}
          />
        ) : (
          <MissingDoc what="分镜" busy={busy} onRun={onRun} canRun={canRun} />
        );
        break;
      case "design":
        body =
          v.registry || v.art_bible ? (
            <DesignTab pid={pid} data={v} />
          ) : (
            <MissingDoc what="角色 / 美术设定" busy={busy} onRun={onRun} canRun={canRun} />
          );
        break;
      case "edit":
        body =
          v.edit_list || v.episode_qc ? (
            <EditTab pid={pid} overview={overview} data={v} />
          ) : (
            <MissingDoc what="编辑 / 成片" busy={busy} onRun={onRun} canRun={canRun} />
          );
        break;
    }
  }

  return (
    <>
      {err && <div className="notice notice--bad">读取失败：{err}</div>}
      {loading && !v && (
        <div className="pre__loading">
          <Spinner size={18} /> 读取文档…
        </div>
      )}
      {body}
    </>
  );
}
