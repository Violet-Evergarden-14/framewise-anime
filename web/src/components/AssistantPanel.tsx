import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { api, ApiError, fileUrl } from "../api";
import type { ChatContext, ChatEvent, ChatMessage, ChatProposal, ChatState } from "../types";
import { IconChat, IconClose, IconSend, IconTrash } from "./Icons";
import { Spinner, Tag } from "./ui";

export interface AssistantSeed {
  text: string;
  nonce: number;
}

interface Props {
  pid: string;
  provider: string;
  context: ChatContext;
  contextLabel: string;
  open: boolean;
  seed: AssistantSeed | null;
  onOpen: () => void;
  onClose: () => void;
  onApplied: () => void;
  onToast: (msg: string, kind?: "ok" | "err" | "info") => void;
}

const TARGET_LABEL: Record<string, string> = {
  genga: "原画",
  layout: "Layout",
  finish: "上色",
  background: "背景",
  composite: "成片合成",
  character_sheet: "角色设定图",
};

function isHttpUrl(url: string): boolean {
  try {
    const u = new URL(url);
    return u.protocol === "http:" || u.protocol === "https:";
  } catch {
    return false;
  }
}

function hostOf(url: string): string {
  try {
    return new URL(url).hostname.replace(/^www\./, "");
  } catch {
    return url.slice(0, 40);
  }
}

function fmtVal(v: any): string {
  if (v === null || v === undefined || v === "") return "（空）";
  if (typeof v === "string") return v.length > 220 ? v.slice(0, 220) + "…" : v;
  if (typeof v === "boolean") return v ? "是" : "否";
  try {
    const s = JSON.stringify(v, null, 0);
    return s.length > 220 ? s.slice(0, 220) + "…" : s;
  } catch {
    return String(v);
  }
}

function fmtValFull(v: any): string {
  if (v === null || v === undefined || v === "") return "（空）";
  if (typeof v === "string") return v;
  try {
    return JSON.stringify(v, null, 1);
  } catch {
    return String(v);
  }
}

function quickPrompts(ctx: ChatContext, overviewTitle: string): string[] {
  const step = ctx.step || "";
  const cut = ctx.cut_id || "C001";
  if (step === "cuts") {
    const out: string[] = [];
    if (ctx.stage === "genga") {
      out.push(`把 ${ctx.drawing_ref || "G1"} 改成：`);
    } else if (ctx.stage === "layout") {
      out.push("把这张 Layout 改成：");
    } else if (ctx.stage === "finish") {
      out.push("把人物颜色改得：");
    } else if (ctx.stage === "background") {
      out.push("把背景改成：");
    } else if (ctx.stage === "composite") {
      out.push("重新合成成片");
    }
    for (const q of ["把背景改成黄昏", "把人物颜色调暖一点", "重新合成成片", "搜一下 构图参考"]) {
      if (!out.includes(q)) out.push(q);
    }
    return out;
  }
  if (step === "storyboard") {
    return [`把 ${cut} 的氛围改成：`, `把 ${cut} 的台词改成「……」`, "搜一下 分镜参考"];
  }
  if (step === "design") {
    return ["把角色的服装改成：", "把美术色调改成：", "把设定图重画得：", "搜一下 配色参考"];
  }
  if (step === "source") {
    return ["搜一下 原作 背景资料", "你能做什么？"];
  }
  if (step === "script") {
    return ["你能做什么？", "搜一下 分镜参考"];
  }
  if (step === "final") {
    return ["你能做什么？", "搜一下 交付规格"];
  }
  return [`搜一下 ${overviewTitle} 参考`, "你能做什么？"];
}

function ImageCard({ pid, ev }: { pid: string; ev: ChatEvent }) {
  const target = ev.target || "";
  const files = ev.files && ev.files.length ? ev.files : ev.before_file || ev.after_file
    ? [{ label: ev.drawing_ref || "", before: ev.before_file || "", after: ev.after_file || "" }]
    : [];
  const shown = files.slice(0, 4);
  const isVideo = (f: string) => /\.(mp4|webm|mov)$/i.test(f);
  return (
    <div className="chat-card chat-card--img">
      <div className="chat-card__head">
        <span className="chat-card__kind">已重画 · {TARGET_LABEL[target] || target}</span>
        <span className="mono chat-card__id">
          {ev.cut_id || ev.character_id || ""}
          {ev.drawing_ref ? ` · ${ev.drawing_ref}` : ""}
          {ev.version != null ? ` · v${ev.version}` : ""}
        </span>
        {ev.rerendered && <Tag tone="blue">已重新合成成片</Tag>}
        {ev.qa_passed === false && <Tag tone="bad">QA 未通过</Tag>}
      </div>
      <div className="chat-card__pairs">
        {shown.map((f, i) => (
          <div className="chat-pair" key={i}>
            {f.label && <div className="chat-pair__label mono">{f.label}</div>}
            <div className="chat-pair__imgs">
              {f.before ? (
                <figure className="chat-thumb">
                  {isVideo(f.before) ? (
                    <span className="chat-thumb__file mono">旧版视频</span>
                  ) : (
                    <img src={fileUrl(pid, f.before)} alt="修改前" loading="lazy" />
                  )}
                  <figcaption>改前</figcaption>
                </figure>
              ) : null}
              {f.after ? (
                <figure className="chat-thumb is-after">
                  {isVideo(f.after) ? (
                    <a className="chat-thumb__file mono" href={fileUrl(pid, f.after)} target="_blank" rel="noreferrer">
                      打开成片视频 ↗
                    </a>
                  ) : (
                    <img src={fileUrl(pid, f.after)} alt="修改后" loading="lazy" />
                  )}
                  <figcaption>改后</figcaption>
                </figure>
              ) : null}
            </div>
          </div>
        ))}
        {files.length > shown.length && (
          <div className="muted small">另有 {files.length - shown.length} 张已更新（到工作台查看全部）</div>
        )}
      </div>
      {ev.instruction && (
        <div className="chat-card__note">
          <span className="chat-card__note-k">说明</span>
          {ev.instruction}
        </div>
      )}
      {(ev.dependent_cuts || []).length > 0 && (
        <div className="chat-card__note">
          <span className="chat-card__note-k">兼用</span>
          兼用这张背景的 {(ev.dependent_cuts || []).join("、")} 需要重做（下次生成时会自动刷新并回到成片审）
        </div>
      )}
    </div>
  );
}

function SearchCard({ ev }: { ev: ChatEvent }) {
  const results = ev.results || [];
  return (
    <div className="chat-card chat-card--search">
      <div className="chat-card__head">
        <span className="chat-card__kind">联网搜索</span>
        <span className="chat-card__query">「{ev.query}」</span>
        {ev.provider && <Tag tone="muted">{ev.provider === "duckduckgo" ? "DuckDuckGo" : ev.provider === "360" ? "360 搜索" : ev.provider}</Tag>}
      </div>
      {ev.error ? (
        <div className="chat-card__err">{ev.error}</div>
      ) : (
        <div className="chat-hits">
          {results.map((r, i) =>
            isHttpUrl(r.url) ? (
              <a key={i} className="chat-hit" href={r.url} target="_blank" rel="noreferrer">
                <span className="chat-hit__title">{r.title}</span>
                <span className="chat-hit__host mono">{hostOf(r.url)}</span>
                {r.snippet && <span className="chat-hit__snip">{r.snippet}</span>}
              </a>
            ) : (
              // only http(s) links are clickable — never render javascript: / data: URLs as anchors
              <div key={i} className="chat-hit">
                <span className="chat-hit__title">{r.title}</span>
                {r.snippet && <span className="chat-hit__snip">{r.snippet}</span>}
              </div>
            ),
          )}
        </div>
      )}
    </div>
  );
}

function ProposalCard({
  prop,
  busy,
  onApply,
  onDismiss,
}: {
  prop: ChatProposal;
  busy: boolean;
  onApply: (id: string) => void;
  onDismiss: (id: string) => void;
}) {
  const statusLabel =
    prop.status === "applied" ? "已应用" : prop.status === "dismissed" ? "已放弃" : "待确认";
  return (
    <div className={`chat-card chat-card--prop is-${prop.status}`}>
      <div className="chat-card__head">
        <span className="chat-card__kind">修改方案</span>
        <b className="chat-card__title">{prop.title}</b>
        <Tag tone={prop.status === "applied" ? "ok" : prop.status === "pending" ? "accent" : "muted"}>
          {statusLabel}
        </Tag>
      </div>
      {prop.summary && <div className="chat-card__summary">{prop.summary}</div>}
      <div className="chat-diff">
        {prop.diff.map((d, i) => (
          <div className="diffrow" key={i}>
            <span className="diffrow__field mono">{d.cut_id ? `${d.cut_id} · ${d.field}` : d.field}</span>
            <div className="diffrow__vals">
              <span className="diffrow__old" title={fmtValFull(d.before)}>
                {fmtVal(d.before)}
              </span>
              <span className="diffrow__arrow">→</span>
              <span className="diffrow__new" title={fmtValFull(d.after)}>
                {fmtVal(d.after)}
              </span>
            </div>
          </div>
        ))}
      </div>
      {prop.status === "pending" && (
        <div className="chat-card__actions">
          <button className="btn btn--primary btn--sm" disabled={busy} onClick={() => onApply(prop.id)}>
            {busy ? <Spinner size={12} /> : null} 应用
          </button>
          <button className="btn btn--ghost btn--sm" disabled={busy} onClick={() => onDismiss(prop.id)}>
            放弃
          </button>
          <span className="muted small">应用后写入项目文件；若设定处于「已打回」会同时重新送审。</span>
        </div>
      )}
    </div>
  );
}

export function AssistantPanel({
  pid,
  provider,
  context,
  contextLabel,
  open,
  seed,
  onOpen,
  onClose,
  onApplied,
  onToast,
}: Props) {
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [proposals, setProposals] = useState<ChatProposal[]>([]);
  const [loadedPid, setLoadedPid] = useState("");
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const [pendingUser, setPendingUser] = useState<string | null>(null);
  const [applying, setApplying] = useState<string | null>(null);
  const [err, setErr] = useState("");
  const listRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);
  const seedRef = useRef<number>(0);

  const ctxKey = JSON.stringify(context);

  useEffect(() => {
    let alive = true;
    setLoadedPid("");
    api
      .chatGet(pid)
      .then((st: ChatState) => {
        if (!alive) return;
        setMessages(st.messages || []);
        setProposals(st.proposals || []);
        setLoadedPid(pid);
        setErr("");
      })
      .catch((e) => {
        if (alive) setErr(e instanceof ApiError ? e.message : String(e));
      });
    return () => {
      alive = false;
    };
  }, [pid]);

  // prefill from a contextual "让 AI …" button
  useEffect(() => {
    if (seed && seed.nonce !== seedRef.current) {
      seedRef.current = seed.nonce;
      setInput(seed.text);
      window.setTimeout(() => {
        inputRef.current?.focus();
        const el = inputRef.current;
        if (el) el.setSelectionRange(el.value.length, el.value.length);
      }, 60);
    }
  }, [seed]);

  useEffect(() => {
    if (listRef.current) listRef.current.scrollTop = listRef.current.scrollHeight;
  }, [messages.length, loading, pendingUser, proposals]);

  const propById = useMemo(() => {
    const m: Record<string, ChatProposal> = {};
    for (const p of proposals) m[p.id] = p;
    return m;
  }, [proposals]);

  const send = useCallback(
    async (raw?: string) => {
      const text = (raw !== undefined ? raw : input).trim();
      if (!text || loading || applying !== null) return;
      setErr("");
      setInput("");
      setPendingUser(text);
      setLoading(true);
      try {
        const ctx: ChatContext = JSON.parse(ctxKey) as ChatContext;
        const st = await api.chatPost(pid, { message: text, provider, context: ctx as Record<string, unknown> });
        setMessages(st.messages || []);
        setProposals(st.proposals || []);
        const last = (st.messages || [])[st.messages.length - 1];
        if (last && last.role === "assistant" && (last.events || []).some((e) => e.type === "image" && e.ok)) {
          onApplied();
        }
      } catch (e) {
        setErr(e instanceof ApiError ? e.message : String(e));
        setInput(text);
      } finally {
        setPendingUser(null);
        setLoading(false);
      }
    },
    [input, loading, applying, pid, provider, ctxKey, onApplied],
  );

  const applyProposal = async (id: string) => {
    if (loading || applying !== null) return;
    setApplying(id);
    try {
      const res = await api.chatApply(pid, id);
      setMessages(res.chat.messages || []);
      setProposals(res.chat.proposals || []);
      onToast("已应用修改", "ok");
      onApplied();
    } catch (e) {
      onToast(e instanceof ApiError ? e.message : String(e), "err");
    } finally {
      setApplying(null);
    }
  };

  const dismissProposal = async (id: string) => {
    if (loading || applying !== null) return;
    setApplying(id);
    try {
      const res = await api.chatDismiss(pid, id);
      setMessages(res.chat.messages || []);
      setProposals(res.chat.proposals || []);
    } catch (e) {
      onToast(e instanceof ApiError ? e.message : String(e), "err");
    } finally {
      setApplying(null);
    }
  };

  const clearChat = async () => {
    if (!window.confirm("清空本项目全部助手对话与修改提案？")) return;
    try {
      const st = await api.chatClear(pid);
      setMessages(st.messages || []);
      setProposals(st.proposals || []);
    } catch (e) {
      onToast(e instanceof ApiError ? e.message : String(e), "err");
    }
  };

  if (!open) {
    return (
      <button className="chat-launcher" onClick={onOpen} title="打开 AI 助手：修图 / 改分镜与设定 / 上网搜索">
        <span className="chat-launcher__icon">
          <IconChat size={16} />
        </span>
        <span className="chat-launcher__text">
          <span className="chat-launcher__name">AI 助手</span>
          <span className="chat-launcher__sub">修图 · 改设定 · 上网搜</span>
        </span>
      </button>
    );
  }

  const quick = quickPrompts(context, "");
  const lastAssistantId = (() => {
    for (let i = messages.length - 1; i >= 0; i--) if (messages[i].role === "assistant") return messages[i].id;
    return "";
  })();

  return (
    <aside className="chatpanel" aria-label="AI 助手">
      <div className="chatpanel__head">
        <div className="chatpanel__title">
          <span className="chatpanel__icon">
            <IconChat size={16} />
          </span>
          <div>
            <div className="chatpanel__name">AI 助手</div>
            <div className="chatpanel__ctx" title={contextLabel}>
              {contextLabel || "当前项目"}
            </div>
          </div>
        </div>
        <div className="chatpanel__tools">
          <span className={`chatpanel__prov ${provider === "mock" ? "" : "is-live"}`} title="跟随顶部 Provider：mock 为离线规则助手，openai 为真实模型">
            {provider === "mock" ? "mock · 离线" : `${provider} · 实模`}
          </span>
          <button
            className="btn btn--ghost btn--icon"
            disabled={loading || applying !== null}
            onClick={clearChat}
            title="清空对话"
            aria-label="清空对话"
          >
            <IconTrash size={14} />
          </button>
          <button className="btn btn--ghost btn--icon" onClick={onClose} title="收起" aria-label="收起">
            <IconClose size={15} />
          </button>
        </div>
      </div>

      <div className="chatpanel__list" ref={listRef}>
        {!loadedPid && (
          <div className="chatpanel__loading">
            <Spinner size={14} /> 读取对话…
          </div>
        )}
        {loadedPid && messages.length === 0 && !pendingUser && (
          <div className="chat-welcome">
            <div className="chat-welcome__seal">助</div>
            <div className="chat-welcome__title">要改哪里，直接说</div>
            <p>
              这个对话端口可以直接改项目里的东西——修图、改分镜、改设定，也可以上网查参考资料。
            </p>
            <ul className="chat-welcome__list">
              <li>
                <b>修图</b>
                <span>「把 G2 的右手抬高一点」「把背景改成黄昏」「把人物颜色调暖一点」</span>
              </li>
              <li>
                <b>改分镜</b>
                <span>「把 C001 的氛围改成 夏日午后 · 欢快」「把 C001 的台词改成『……』」</span>
              </li>
              <li>
                <b>改设定</b>
                <span>「把阿澈的服装改成黄色雨衣」「把美术色调改成暖黄」「把角色设定图重画得开朗些」</span>
              </li>
              <li>
                <b>上网搜</b>
                <span>「搜一下 夏日车站 构图参考」</span>
              </li>
            </ul>
            <div className="chat-welcome__note">
              改分镜 / 设定会先给出「修改方案」卡片，点「应用」才写入；修图会直接重画并保留旧图可对比。
              {provider === "mock" && " 离线 mock 助手按规则理解常见说法；要自由改写/真实重画，可在顶部把 Provider 切到 openai。"}
            </div>
          </div>
        )}

        {messages.map((m) => {
          if (m.role === "user") {
            return (
              <div className="chat-msg chat-msg--user" key={m.id}>
                <div className="chat-bubble chat-bubble--user">{m.text}</div>
              </div>
            );
          }
          const events = m.events || [];
          const isLast = m.id === lastAssistantId;
          return (
            <div className="chat-msg chat-msg--assistant" key={m.id}>
              <div className="chat-bubble chat-bubble--assistant">
                <div className="chat-bubble__text">{m.text}</div>
                {events.map((ev, i) => {
                  if (ev.type === "image") return <ImageCard key={i} pid={pid} ev={ev} />;
                  if (ev.type === "search") return <SearchCard key={i} ev={ev} />;
                  if (ev.type === "error") {
                    return (
                      <div className="chat-err" key={i}>
                        <b>{ev.title || "没有成功"}</b>
                        <span>{ev.detail || "请稍后再试"}</span>
                      </div>
                    );
                  }
                  if (ev.type === "proposal") {
                    const prop = ev.proposal_id ? propById[ev.proposal_id] : undefined;
                    if (!prop) return null;
                    return (
                      <ProposalCard
                        key={i}
                        prop={prop}
                        busy={loading || applying !== null}
                        onApply={applyProposal}
                        onDismiss={dismissProposal}
                      />
                    );
                  }
                  return null;
                })}
                {m.provider && (
                  <div className="chat-msg__meta mono">
                    {m.provider === "mock" ? "离线规则助手" : m.provider} · {String(m.created_at || "").slice(11, 16)}
                  </div>
                )}
              </div>
              {isLast && !loading && (m.suggestions || []).length > 0 && (
                <div className="chat-sugg">
                  {m.suggestions!.map((s, i) => (
                    <button
                      key={i}
                      className="chat-sugg__chip"
                      disabled={loading || applying !== null}
                      onClick={() => {
                        setInput(s);
                        inputRef.current?.focus();
                      }}
                    >
                      {s}
                    </button>
                  ))}
                </div>
              )}
            </div>
          );
        })}

        {pendingUser && (
          <div className="chat-msg chat-msg--user">
            <div className="chat-bubble chat-bubble--user">{pendingUser}</div>
          </div>
        )}
        {loading && (
          <div className="chat-msg chat-msg--assistant">
            <div className="chat-bubble chat-bubble--assistant chat-bubble--thinking">
              <Spinner size={13} />
              <span>正在处理（改分镜 / 修图 / 搜索）…</span>
            </div>
          </div>
        )}
      </div>

      <div className="chatpanel__composer">
        {err && <div className="chat-composer__err">{err}</div>}
        <div className="chat-quick">
          {quick.slice(0, 5).map((q) => (
            <button
              key={q}
              className="chat-quick__chip"
              disabled={loading || applying !== null || !loadedPid}
              onClick={() => {
                const startsWithExample = q.endsWith("：") || q.endsWith("「……」");
                if (startsWithExample) {
                  const filled = q.endsWith("「……」") ? q.replace("「……」", "「") : q;
                  setInput(filled);
                  inputRef.current?.focus();
                  window.setTimeout(() => {
                    const el = inputRef.current;
                    if (el) el.setSelectionRange(filled.length, filled.length);
                  }, 30);
                } else {
                  send(q);
                }
              }}
              title={q.endsWith("：") || q.endsWith("「……」") ? "填入输入框后补全" : "直接发送"}
            >
              {q}
            </button>
          ))}
        </div>
        <div className="chat-input">
          <textarea
            ref={inputRef}
            className="chat-input__box"
            rows={2}
            value={input}
            disabled={loading || applying !== null || !loadedPid}
            placeholder="说说想怎么改，例如：把 G2 的右手抬高一点 / 把 C001 的氛围改成 夏日午后 · 欢快 / 搜一下 构图参考"
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
                e.preventDefault();
                send();
              }
            }}
          />
          <button
            className="btn btn--primary chat-input__send"
            disabled={loading || applying !== null || !loadedPid || !input.trim()}
            onClick={() => send()}
            title="发送（Enter）"
            aria-label="发送"
          >
            {loading ? <Spinner size={14} /> : <IconSend size={15} />}
          </button>
        </div>
        <div className="chat-composer__hint">
          Enter 发送 · Shift+Enter 换行 · 修图会直接重画（保留旧图）；改分镜 / 设定先出方案、点「应用」写入
        </div>
      </div>
    </aside>
  );
}
