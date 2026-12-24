import {
  CUT_STAGE_BY_ID,
  EPISODE_STAGE_BY_ID,
  GATE_BY_KEY,
  STAGE_STATUS_LABEL,
  episodeStageStatus,
} from "../pipeline";
import {
  FLOW_NODE_BY_KEY,
  NSTATUS_LABEL,
  nodeStatus,
  statusTone,
  type FlowGateNode,
  type FlowStageNode,
  type NStatus,
} from "../flow";
import type { GatesMeta, Overview, ReviewTarget } from "../types";
import { IconArrow, IconEdit, IconStamp } from "./Icons";
import { Spinner, Tag } from "./ui";

interface Props {
  overview: Overview;
  gatesMeta: GatesMeta | null;
  nodeKey: string | null;
  viewCut: string | null;
  busy: boolean;
  onReview: (target: ReviewTarget) => void;
  onOpenCut: (cutId: string) => void;
  onGotoPreprod: (tab: string) => void;
  onRun: () => void;
}

function ToneTag({ status }: { status: NStatus }) {
  return <Tag tone={statusTone(status)}>{NSTATUS_LABEL[status]}</Tag>;
}

function StageDrawer({
  n,
  overview,
  viewCut,
  onOpenCut,
  onGotoPreprod,
  onRun,
}: {
  n: FlowStageNode;
  overview: Overview;
  viewCut: string | null;
  onOpenCut: (cutId: string) => void;
  onGotoPreprod: (tab: string) => void;
  onRun: () => void;
}) {
  const ep = overview.state.episode;
  const status = nodeStatus(ep, viewCut, n);
  const info = n.scope === "episode" ? EPISODE_STAGE_BY_ID[n.stageId] : CUT_STAGE_BY_ID[n.stageId];
  const firstCut = ep.cuts_instantiated
    ? viewCut || Object.keys(ep.cuts || {})[0] || ""
    : overview.storyboard?.cuts?.[0]?.cut_id || "";
  const isStoryboard = n.key === "p4";
  const editable = overview.storyboard_editable;
  const needSubmit = ep.stages.storyboard === "rework" && ep.gates.storyboard === "changes_requested";

  return (
    <aside className="drawer">
      <div className="drawer__head">
        <div className="drawer__eyebrow">
          <span className="mono">{info?.code}</span>
          <span className="drawer__scope">{n.scope === "episode" ? "剧集阶段" : `CUT 工序${viewCut ? ` · ${viewCut}` : ""}`}</span>
        </div>
        <div className="drawer__titlerow">
          <h2 className="drawer__title">{info?.title ?? n.title}</h2>
          <ToneTag status={status} />
        </div>
        <div className="drawer__jp">{info?.jp}</div>
      </div>
      <div className="drawer__body">
        <p className="drawer__summary">{info?.summary}</p>

        {n.scope === "cut" && !ep.cuts_instantiated && (
          <div className="notice notice--quiet">
            还没到作画这一步：需要分镜定稿（Gate A）与设定定稿（Gate B）都通过，再点「继续生成」，各个 cut 才会开工。
          </div>
        )}

        {info && (
          <dl className="kv">
            <div className="kv__row">
              <dt className="kv__k">输入</dt>
              <dd className="kv__v">{info.inputs}</dd>
            </div>
            <div className="kv__row">
              <dt className="kv__k">输出</dt>
              <dd className="kv__v mono small">{info.outputs}</dd>
            </div>
            <div className="kv__row">
              <dt className="kv__k">负责</dt>
              <dd className="kv__v">{info.roles}</dd>
            </div>
            {n.scope === "episode" && (
              <div className="kv__row">
                <dt className="kv__k">状态</dt>
                <dd className="kv__v">
                  {STAGE_STATUS_LABEL[episodeStageStatus(overview, n.stageId)] ?? episodeStageStatus(overview, n.stageId)}
                </dd>
              </div>
            )}
          </dl>
        )}

        {isStoryboard && (
          <div className="drawer__callout">
            <div className="drawer__callout-title">在线编辑窗口</div>
            {editable ? (
              <>
                <p>
                  分镜当前可在线修改（Gate A 通过前，或打回后）。
                  {needSubmit
                    ? " 处于打回状态：改完后请点「提交复审」回到待审，或直接重新推进让引擎重做分镜。"
                    : " 改完后由 Gate A 评审定稿；一旦通过即锁定，再改需重新打开。"}
                </p>
                <button className="btn btn--line btn--sm" onClick={() => onGotoPreprod("storyboard")}>
                  <IconEdit size={13} /> 打开分镜表编辑
                </button>
              </>
            ) : (
              <p className="muted">{overview.storyboard_edit_reason || "分镜尚未生成或已锁定。"}</p>
            )}
          </div>
        )}

        <div className="drawer__actions">
          {n.scope === "cut" && firstCut && (
            <button className="btn btn--primary btn--sm" onClick={() => onOpenCut(firstCut)}>
              在 Cut 工作台打开 {firstCut} <IconArrow size={13} />
            </button>
          )}
          {n.scope === "episode" && info?.preprodTab && (
            <button className="btn btn--line btn--sm" onClick={() => onGotoPreprod(info.preprodTab!)}>
              查看文档 <IconArrow size={13} />
            </button>
          )}
          {(status === "pending" || status === "changes") && (
            <button className="btn btn--line btn--sm" onClick={onRun}>
              <IconArrow size={13} /> 继续生成
            </button>
          )}
        </div>
      </div>
    </aside>
  );
}

function GateDrawer({
  g,
  overview,
  gatesMeta,
  viewCut,
  busy,
  onReview,
}: {
  g: FlowGateNode;
  overview: Overview;
  gatesMeta: GatesMeta | null;
  viewCut: string | null;
  busy: boolean;
  onReview: (t: ReviewTarget) => void;
}) {
  const ep = overview.state.episode;
  const status = nodeStatus(ep, viewCut, g);
  const info = GATE_BY_KEY[g.gate];
  const def = gatesMeta?.gates?.[g.gate];
  const cutKey = g.scope === "cut" ? viewCut : null;
  const cut = cutKey ? ep.cuts?.[cutKey] : null;
  const cutIds = ep.cuts_instantiated ? Object.keys(ep.cuts || {}) : [];
  const locked = g.scope === "cut" && (!cut ? false : cut.locked);

  const awaitingCuts = cutIds.filter((cid) => ep.cuts[cid]?.gates?.[g.gate] === "awaiting_review");

  const target: ReviewTarget = { gate: g.gate, cutId: cutKey || null, mode: "review" };

  return (
    <aside className="drawer">
      <div className="drawer__head">
        <div className="drawer__eyebrow">
          <span className="mono">{g.code}</span>
          <span className="drawer__scope">
            {g.scope === "episode" ? "剧集关口 · Human gate" : `CUT 关口${cutKey ? ` · ${cutKey}` : " · 全部 CUT"}`}
          </span>
        </div>
        <div className="drawer__titlerow">
          <h2 className="drawer__title">
            {g.title} <span className="drawer__jp-inline">{g.jp}</span>
          </h2>
          <ToneTag status={status} />
        </div>
      </div>
      <div className="drawer__body">
        {g.scope === "cut" && !ep.cuts_instantiated && (
          <div className="notice notice--quiet">
            还没到作画这一步：先通过分镜定稿（Gate A）与设定定稿（Gate B），再点「继续生成」。
          </div>
        )}

        {/* --- action block --- */}
        {g.scope === "episode" ? (
          <div className="drawer__actionbox">
            {status === "awaiting" && (
              <button className="btn btn--primary" disabled={busy} onClick={() => onReview(target)}>
                <IconStamp size={15} /> 评审 / 签章
              </button>
            )}
            {status === "approved" && (
              <>
                <button
                  className="btn btn--line"
                  disabled={busy}
                  onClick={() => onReview({ gate: g.gate, cutId: null, mode: "reopen" })}
                >
                  重新打开并打回…
                </button>
                <span className="hint">已通过。如需改稿，可重新打开此关口（会作废下游并回到返工）。</span>
              </>
            )}
            {status === "changes" && (
              <>
                <div className="notice notice--warn">
                  已打回。受影响的工序已标为待重做，点右上角「继续生成」重新做完后会回到待审。
                  {g.gate === "storyboard" && ep.stages.storyboard === "rework" && (
                    <> 也可以在「画分镜」这一步里直接在线修改后点「提交复审」。</>
                  )}
                </div>
              </>
            )}
            {status === "pending" && (
              <div className="muted small">
                尚未到达：上一步通过后进入待审；点右上角「继续生成」可先做掉能做的工序。
              </div>
            )}
          </div>
        ) : (
          <div className="drawer__actionbox">
            {!ep.cuts_instantiated ? null : cutKey && cut ? (
              <>
                <div className="drawer__cutline">
                  <span className="mono">{cutKey}</span>
                  <ToneTag status={singleGate(ep, cutKey, g.gate)} />
                </div>
                {singleGate(ep, cutKey, g.gate) === "awaiting" && (
                  <button className="btn btn--primary" disabled={busy} onClick={() => onReview(target)}>
                    <IconStamp size={15} /> 评审 / 签章
                  </button>
                )}
                {singleGate(ep, cutKey, g.gate) === "approved" && (
                  <>
                    <button
                      className="btn btn--line"
                      disabled={busy || locked}
                      onClick={() => onReview({ gate: g.gate, cutId: cutKey, mode: "reopen" })}
                    >
                      重新打开并打回…
                    </button>
                    <span className="hint">
                      {locked
                        ? "全片已锁定（Gate F 已通过）；如需修改，请先重新打开 Gate F。"
                        : "已通过。可重新打开并指定打回目标阶段。"}
                    </span>
                  </>
                )}
                {singleGate(ep, cutKey, g.gate) === "changes" && (
                  <div className="notice notice--warn">
                    已打回。目标工序待重做，点右上角「继续生成」重新做完后回到待审。
                  </div>
                )}
                {singleGate(ep, cutKey, g.gate) === "pending" && (
                  <div className="muted small">
                    {cut.stages?.[info?.stage ?? ""] === "done"
                      ? "阶段已完成，等待进入待审。"
                      : "尚未到达：前置阶段完成后进入待审。"}
                  </div>
                )}
              </>
            ) : (
              <>
                {awaitingCuts.length > 0 ? (
                  <>
                    <div className="sec-label">待审 cut（{awaitingCuts.length}）</div>
                    <div className="drawer__cutlist">
                      {awaitingCuts.map((cid) => (
                        <div className="drawer__cutrow" key={cid}>
                          <span className="mono">{cid}</span>
                          <span className="muted small">
                            {g.gate === "cut" ? "成片" : g.gate === "genga" ? "原画" : "Layout"} 待审
                          </span>
                          <button
                            className="btn btn--primary btn--sm"
                            disabled={busy}
                            onClick={() => onReview({ gate: g.gate, cutId: cid, mode: "review" })}
                          >
                            评审
                          </button>
                        </div>
                      ))}
                    </div>
                  </>
                ) : (
                  <div className="muted small">
                    选择下方某个 cut，或到「作画」这一步逐个审。
                  </div>
                )}
                {cutIds.length > 0 && (
                  <div className="drawer__cutstat">
                    {cutIds.map((cid) => (
                      <span key={cid} className="drawer__cutstat-item">
                        <span className="mono">{cid}</span>
                        <ToneTag status={singleGate(ep, cid, g.gate)} />
                      </span>
                    ))}
                  </div>
                )}
              </>
            )}
          </div>
        )}

        {g.scope === "cut" && ep.cuts_instantiated && (
          <div className="drawer__callout">
            <div className="drawer__callout-title">打回规则</div>
            <p className="small">
              {g.gate === "layout" && "Gate C 打回 → 只重做 layout（C1），需重过 Gate C。"}
              {g.gate === "genga" && "Gate D 打回 → 默认重做 genga（C2）；也可在打回目标里选 layout 回溯 C1。"}
              {g.gate === "cut" &&
                "Gate E 打回 → 默认只重做 composite（C6）；可选 finish / background / douga / genga / layout，选中阶段及其下游全部作废。"}
            </p>
          </div>
        )}

        {def?.checklist?.length ? (
          <div className="drawer__section">
            <div className="sec-label">检查清单</div>
            <ul className="checklist checklist--compact">
              {def.checklist.map((c, i) => (
                <li key={i}>
                  <span className="checklist__box" />
                  <span>{c}</span>
                </li>
              ))}
            </ul>
          </div>
        ) : null}
        {def?.red_lines?.length ? (
          <div className="drawer__section">
            <div className="sec-label sec-label--bad">红线 · 必须打回</div>
            <ul className="checklist checklist--compact checklist--red">
              {def.red_lines.map((c, i) => (
                <li key={i}>
                  <span className="checklist__dash" />
                  <span>{c}</span>
                </li>
              ))}
            </ul>
          </div>
        ) : null}
        {def?.reviewers?.length ? (
          <div className="reviewers-line">
            <span className="muted">建议评审：</span>
            {def.reviewers.join(" / ")}
          </div>
        ) : null}
      </div>
    </aside>
  );
}

function singleGate(ep: Overview["state"]["episode"], cutId: string, gate: string): NStatus {
  const v = ep.cuts?.[cutId]?.gates?.[gate] || "none";
  if (v === "awaiting_review") return "awaiting";
  if (v === "approved") return "approved";
  if (v === "changes_requested") return "changes";
  return "pending";
}

export function NodeDrawer(props: Props) {
  const { nodeKey, overview, gatesMeta, viewCut, busy, onReview, onOpenCut, onGotoPreprod, onRun } = props;
  const node = nodeKey ? FLOW_NODE_BY_KEY[nodeKey] : null;
  const ep = overview.state.episode;

  if (!node) {
    const pending = overview.pending;
    const cuts = ep.cuts_instantiated ? Object.values(ep.cuts || {}) : [];
    const approvedCuts = cuts.filter((c) => c.approved).length;
    return (
      <aside className="drawer">
        <div className="drawer__head">
          <div className="drawer__eyebrow">
            <span className="mono">FLOWCHART</span>
            <span className="drawer__scope">给 STAFF 看的工序图</span>
          </div>
          <div className="drawer__titlerow">
            <h2 className="drawer__title">流程说明</h2>
          </div>
        </div>
        <div className="drawer__body">
          <p className="drawer__summary">
            这张图就是本作的施工单：上方是前期（P1–P5 与 G1–Gate B），中间是每个 cut 的作画 DAG（C1–C6 与
            Gate C–E），下方是全片编辑与 Gate F。圆形印章是人工关口，方框是自动阶段。
          </p>

          <div className="drawer__section">
            <div className="sec-label">当前进度</div>
            <dl className="kv">
              <div className="kv__row">
                <dt className="kv__k">剧集</dt>
                <dd className="kv__v">
                  {overview.episode_id} · {overview.complete ? "已完成并锁定" : overview.next || "—"}
                </dd>
              </div>
              <div className="kv__row">
                <dt className="kv__k">CUT</dt>
                <dd className="kv__v">
                  {ep.cuts_instantiated ? `${approvedCuts} / ${cuts.length} 个 cut 已通过` : "尚未开工（等待分镜定稿 + 设定定稿）"}
                </dd>
              </div>
            </dl>
          </div>

          {pending.length > 0 ? (
            <div className="drawer__section">
              <div className="sec-label">待审事项（{pending.length}）</div>
              <div className="drawer__pending">
                {pending.map((p) => (
                  <button
                    key={`${p.gate}-${p.cut_id || "ep"}`}
                    className="pending-item"
                    disabled={busy}
                    onClick={() => onReview({ gate: p.gate, cutId: p.cut_id, mode: "review" })}
                  >
                    <span className="pending-item__dot" />
                    <span className="pending-item__label">{p.label}</span>
                    <span className="pending-item__cta">评审 →</span>
                  </button>
                ))}
              </div>
            </div>
          ) : (
            <div className="notice notice--quiet">
              {overview.complete
                ? "全部关口已通过，全片已锁定。点击 Gate F / Gate A 等已通过关口可重新打开。"
                : "当前没有待审关口。点右上角「继续生成」做下一批工序。"}
            </div>
          )}

          <div className="drawer__section">
            <div className="sec-label">操作提示</div>
            <ul className="hintlist">
              <li>点击方框或圆形关口，查看阶段说明与检查清单。</li>
              <li>拖动平移、滚轮缩放；右下角按钮可复位。</li>
              <li>右上角「继续生成」会按工作顺序自动做完所有能做的工序，直到下一个要审的地方。</li>
              <li>在图上方的 CUT 标签里可选「全部 CUT」看汇总，或单独看某个 cut 的工序状态。</li>
            </ul>
          </div>

          {pending.length === 0 && !overview.complete && (
            <div className="drawer__actions">
              <button className="btn btn--primary btn--sm" disabled={busy} onClick={onRun}>
                {busy && <Spinner />} 继续生成 <IconArrow size={13} />
              </button>
            </div>
          )}
        </div>
      </aside>
    );
  }

  if (node.kind === "stage") {
    return (
      <StageDrawer
        n={node}
        overview={overview}
        viewCut={viewCut}
        onOpenCut={onOpenCut}
        onGotoPreprod={onGotoPreprod}
        onRun={onRun}
      />
    );
  }
  return (
    <GateDrawer g={node} overview={overview} gatesMeta={gatesMeta} viewCut={viewCut} busy={busy} onReview={onReview} />
  );
}
