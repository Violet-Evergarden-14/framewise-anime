import { useEffect, useState } from "react";
import { api, ApiError } from "../api";
import { GATE_BY_KEY, fmtTime } from "../pipeline";
import type { Overview, ReviewRecord } from "../types";
import { Empty, Spinner, Tag } from "./ui";

interface Props {
  pid: string;
  overview: Overview;
  onRefresh: () => void;
}

interface LogData {
  report: any;
  reviews: ReviewRecord[];
  runs: any[];
  ledger: any[];
  validate: { ok: boolean; results: any[]; failed: number };
}

function Stat({ label, value, sub, tone = "" }: { label: string; value: string; sub?: string; tone?: string }) {
  return (
    <div className={`stat ${tone}`}>
      <div className="stat__label">{label}</div>
      <div className="stat__value mono">{value}</div>
      {sub && <div className="stat__sub">{sub}</div>}
    </div>
  );
}

function unitsText(u: any): string {
  if (!u || typeof u !== "object") return "";
  const parts: string[] = [];
  for (const [k, v] of Object.entries(u)) {
    if (typeof v === "number" && v !== 0) parts.push(`${k.replace(/_/g, " ")} ${v}`);
  }
  return parts.join(" · ");
}

export function LogsView({ pid, overview, onRefresh }: Props) {
  const [data, setData] = useState<LogData | null>(null);
  const [err, setErr] = useState("");
  const [rev, setRev] = useState(0);
  const [validating, setValidating] = useState(false);

  useEffect(() => {
    let alive = true;
    setErr("");
    Promise.all([
      api.report(pid),
      api.reviews(pid),
      api.runs(pid),
      api.ledger(pid),
      api.validate(pid),
    ])
      .then(([report, reviews, runs, ledger, validate]) => {
        if (!alive) return;
        setData({
          report,
          reviews: reviews.reviews || [],
          runs: runs.runs || [],
          ledger: ledger.entries || [],
          validate,
        });
      })
      .catch((e) => {
        if (!alive) return;
        setErr(e instanceof ApiError ? e.message : String(e));
      });
    return () => {
      alive = false;
    };
  }, [pid, overview.state.updated_at, rev]);

  const revalidate = async () => {
    setValidating(true);
    try {
      const v = await api.validate(pid);
      setData((d) => (d ? { ...d, validate: v } : d));
    } catch (e) {
      setErr(e instanceof ApiError ? e.message : String(e));
    } finally {
      setValidating(false);
    }
  };

  if (err) return <div className="notice notice--bad">读取日志失败：{err}</div>;
  if (!data) {
    return (
      <div className="logs-loading">
        <Spinner size={18} /> 读取报告、评审、账本与校验结果…
      </div>
    );
  }

  const rep = data.report || {};
  const gates = rep.gates || {};
  const episode = rep.episode || {};
  const ledger = rep.ledger || {};
  const units = ledger.units || {};
  const byStage: [string, any][] = Object.entries(ledger.by_stage || {});
  const byKind: [string, any][] = Object.entries(ledger.by_kind || {});
  const reviews = [...data.reviews].reverse();
  const runs = [...data.runs].reverse();
  const ledgerEntries = [...data.ledger].reverse();
  const val = data.validate;
  const results = [...(val.results || [])].sort((a, b) => {
    const rank = (r: any) => (r.skipped ? 2 : r.ok ? 1 : 0);
    return rank(a) - rank(b);
  });

  return (
    <div className="logs">
      <div className="logs__top">
        <div className="stat-grid">
          <Stat
            label="一次通过率"
            value={
              gates.first_pass_rate != null ? `${Math.round(Number(gates.first_pass_rate) * 100)}%` : "—"
            }
            sub={`一次通过 ${gates.first_pass_approvals ?? "—"} / 共 ${gates.total_decisions ?? "—"} 次评审`}
            tone={gates.changes_requested > 0 ? "is-warn" : "is-ok"}
          />
          <Stat
            label="打回次数"
            value={String(gates.changes_requested ?? 0)}
            sub={`评审对象 ${gates.targets_reviewed ?? "—"} 个`}
          />
          <Stat
            label="CUT 完成"
            value={`${episode.cuts_approved ?? 0} / ${episode.cuts_total ?? 0}`}
            sub={episode.complete ? "全片已完成并锁定" : overview.next || "进行中"}
            tone={episode.complete ? "is-ok" : ""}
          />
          <Stat
            label="接口 / 模型调用"
            value={String(ledger.entries ?? 0)}
            sub={`费用 $${Number(ledger.total_cost_usd || 0).toFixed(2)} USD`}
          />
          <Stat
            label="渲染帧数"
            value={String(units.frames ?? "—")}
            sub={`图像 ${units.images ?? 0} · 中割 ${units.inbetweens ?? 0}`}
          />
          <Stat
            label="校验结果"
            value={val.ok ? "全部通过" : `${val.failed} 项失败`}
            sub={`共 ${results.filter((r) => !r.skipped).length} 项检查`}
            tone={val.ok ? "is-ok" : "is-bad"}
          />
        </div>
      </div>

      <div className="logs__grid">
        {/* validate */}
        <section className="logsec logsec--validate">
          <div className="logsec__head">
            <div>
              <div className="sec-label">校验 · Validation</div>
              <h3 className="logsec__title">{val.ok ? "产物与状态一致" : `发现 ${val.failed} 项校验失败`}</h3>
            </div>
            <button className="btn btn--line btn--sm" disabled={validating} onClick={revalidate}>
              {validating && <Spinner />} 重新校验
            </button>
          </div>
          {(() => {
            const failed = results.filter((r) => !r.skipped && !r.ok);
            const checked = results.filter((r) => !r.skipped).length;
            const item = (r: any, i: number) => (
              <li key={i} className={`val-item ${r.skipped ? "is-skip" : r.ok ? "is-ok" : "is-bad"}`}>
                <span className="val-item__mark">{r.skipped ? "–" : r.ok ? "✓" : "✕"}</span>
                <span className="val-item__name mono">{r.path || r.name || "check"}</span>
                <span className="val-item__detail mono">
                  {r.skipped ? "skipped" : r.ok ? r.model || "" : r.error || "failed"}
                </span>
              </li>
            );
            return (
              <>
                {failed.length > 0 && (
                  <>
                    <div className="sec-label sec-label--bad">失败项 · {failed.length}</div>
                    <ul className="val-list val-list--one">{failed.map(item)}</ul>
                  </>
                )}
                {failed.length === 0 && (
                  <div className="val-okline">
                    共 {checked} 项检查全部通过（模型结构校验 + 媒体完整性 + 状态一致性）。
                  </div>
                )}
                <details className="jsonbox">
                  <summary>展开全部 {checked} 项检查明细</summary>
                  <ul className="val-list">{results.map(item)}</ul>
                </details>
              </>
            );
          })()}
        </section>

        {/* ledger */}
        <section className="logsec">
          <div className="sec-label">账本汇总 · Ledger</div>
          <h3 className="logsec__title">调用与用量</h3>
          <div className="ledger-kinds">
            {byKind.map(([k, v]) => (
              <div className="ledger-kind" key={k}>
                <span className="ledger-kind__k mono">{k}</span>
                <span className="ledger-kind__v mono">{v.calls} calls</span>
                <span className="ledger-kind__c mono">${Number(v.cost_usd || 0).toFixed(2)}</span>
              </div>
            ))}
          </div>
          <table className="tbl tbl--compact">
            <thead>
              <tr>
                <th>阶段</th>
                <th>调用</th>
                <th>费用</th>
              </tr>
            </thead>
            <tbody>
              {byStage.map(([k, v]) => (
                <tr key={k}>
                  <td className="mono small">{k}</td>
                  <td className="mono small">{v.calls}</td>
                  <td className="mono small">${Number(v.cost_usd || 0).toFixed(4)}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <details className="jsonbox">
            <summary>最近账本条目（{Math.min(ledgerEntries.length, 40)} / {ledgerEntries.length}）</summary>
            <table className="tbl tbl--compact">
              <thead>
                <tr>
                  <th>时间</th>
                  <th>阶段</th>
                  <th>对象</th>
                  <th>类型</th>
                  <th>模型</th>
                  <th>用量</th>
                </tr>
              </thead>
              <tbody>
                {ledgerEntries.slice(0, 40).map((e, i) => (
                  <tr key={i}>
                    <td className="mono small">{String(e.created_at || "").slice(5, 19).replace("T", " ")}</td>
                    <td className="mono small">{e.stage}</td>
                    <td className="mono small">{e.target_id}</td>
                    <td className="small">{e.kind}</td>
                    <td className="mono small muted">{e.model}</td>
                    <td className="mono small">{unitsText(e.units)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </details>
        </section>

        {/* reviews */}
        <section className="logsec logsec--reviews">
          <div className="sec-label">评审记录 · Reviews</div>
          <h3 className="logsec__title">关口签章历史 · {data.reviews.length}</h3>
          {reviews.length === 0 ? (
            <Empty>还没有评审记录。</Empty>
          ) : (
            <div className="revtable">
              {reviews.map((r) => {
                const info = GATE_BY_KEY[r.gate];
                return (
                  <div className={`revrow ${r.decision === "approve" ? "is-ok" : "is-bad"}`} key={r.review_id}>
                    <div className="revrow__head">
                      <span className="mono revrow__id">{r.review_id}</span>
                      <Tag tone={r.decision === "approve" ? "ok" : "bad"}>
                        {r.decision === "approve" ? "通过" : "打回"}
                      </Tag>
                      <span className="revrow__gate">
                        {info?.code} · {info?.title}
                      </span>
                      <span className="mono small muted">{r.target_type === "cut" ? r.target_id : r.episode_id}</span>
                      {r.target_stage && <Tag tone="blue">→ {r.target_stage}</Tag>}
                      {r.artifact_version != null && <Tag tone="muted">v{r.artifact_version}</Tag>}
                      {r.auto_simulated && <Tag tone="muted">auto</Tag>}
                      <span className="spacer" />
                      <span className="mono small muted">{fmtTime(r.created_at)}</span>
                    </div>
                    <div className="revrow__who">
                      {r.reviewer || "—"}
                      {r.reviewer_role ? ` · ${r.reviewer_role}` : ""}
                    </div>
                    {r.notes && <div className="revrow__notes">{r.notes}</div>}
                    {r.corrections?.length > 0 && (
                      <ul className="revrow__corr">
                        {r.corrections.map((c, i) => (
                          <li key={i} className={c.severity === "red" ? "is-red" : "is-yellow"}>
                            <b>{c.severity === "red" ? "赤" : "黄"}</b>
                            {c.drawing_ref && <span className="mono">{c.drawing_ref}</span>}
                            <span>{c.instruction}</span>
                          </li>
                        ))}
                      </ul>
                    )}
                  </div>
                );
              })}
            </div>
          )}
        </section>

        {/* runs */}
        <section className="logsec">
          <div className="sec-label">运行记录 · Runs</div>
          <h3 className="logsec__title">推进历史 · {runs.length}</h3>
          {runs.length === 0 ? (
            <Empty>还没有生成记录。点任意一步的「生成」或右上角「继续生成」执行一次。</Empty>
          ) : (
            <div className="runlist">
              {runs.map((run, i) => {
                const acts: any[] = run.stage_actions || [];
                const gatesActs: any[] = run.gate_actions || [];
                const cutsCreated: any[] = run.cuts_created || [];
                return (
                  <div className="runrow" key={i}>
                    <div className="runrow__head">
                      <span className="mono runrow__time">{fmtTime(run.finished_at)}</span>
                      <span className="runrow__steps mono">{run.steps_this_run} steps</span>
                      {run.complete && <Tag tone="ok">完成</Tag>}
                      <span className="muted small">{run.next}</span>
                    </div>
                    {cutsCreated.length > 0 && (
                      <div className="runrow__line">
                        {cutsCreated.map((c, j) => (
                          <span className="runchip runchip--cut" key={j}>
                            实例化 CUT ×{c.cuts?.length ?? 0}
                          </span>
                        ))}
                      </div>
                    )}
                    <div className="runrow__line">
                      {acts.map((a, j) => (
                        <span className={`runchip ${a.scope === "cut" ? "runchip--cut" : ""}`} key={j}>
                          {a.scope === "cut" ? `${a.cut_id} · ` : ""}
                          {a.stage}
                        </span>
                      ))}
                      {gatesActs.map((g, j) => (
                        <span className="runchip runchip--gate" key={`g${j}`}>
                          {g.decision === "approve" ? "✓" : "✕"} {g.gate}
                          {g.target && g.target !== overview.episode_id ? ` · ${g.target}` : ""}
                        </span>
                      ))}
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </section>
      </div>
    </div>
  );
}
