# 08 · 路线图与验证计划

> 目标不是“再写更多代码”，而是用**最小的真实样片**把未知数变成数字：原画接受率、跨镜头一致性、可控性、分层可用率、插值返工率、自动质检漏检率。
> 每个阶段都有 Exit Criteria；不达标就缩小目标或换方案，不硬扩。

## 阶段 0（已完成）：框架与离线闭环

**做了什么**

- 全流程文档（01–09、99，共 10 份）+ 状态机 + 引擎 + Provider 抽象 + 渲染器 + QA + 账本 + 评审 + CLI + 22 个 schema + 9 份关口清单 + 10 份 prompt 模板（9 个阶段 / 预检 + `assistant.md`）+ `research/` 调研底稿（5 份报告 + 完整性批评）。
- **Web 工作台**（`sakuga web`）：FastAPI 后端 + React/Vite 前端（深浅双主题）——**按工作顺序 1→6 组织**（读原作 → 定改编、写剧本 → 画分镜 → 定设定 → 作画 → 編集・终审），每步一页 + 内联审稿（检查清单 / 红线 / 通过并进入下一步 / 打回 / 重新打开）+ 下一步自动生成；作画页是逐帧 Cut 工作台（当前工序条 + 帧查看器 + 此帧信息 + 律表 + 阶段产物 + 制作管理）；Gate A 前在线编辑分镜、Gate B 前在线编辑设定；顶栏「API 接入」弹窗（网页保存 openai 的 API Key / Base URL / 模型并测试连接，本机 `config/providers.local.json`，也支持环境变量 / `.env`）；全局流程图与记录校验为次要视图；新建项目支持 **4K（3840×2160）** 档。见 [`09_web_tool.md`](09_web_tool.md)。
- **AI 对话端口（AI 助手）**：项目内对话（`logs/chat.json`）——离线规则助手（mock）与真实 LLM 协议（openai 参考路径）；可让 AI **修图**（原画单张、Layout、背景、仕上、合成、角色设定图，带改前 / 改后对比与自动重合成）、**改分镜与设定**（提案 + 差异 + 应用 / 放弃，受编辑窗口与 `base_sha` 保护）、**联网搜索**（DuckDuckGo HTML → 360 回退，无需 API Key）；打回状态下修完自动回到待审且不被引擎重跑覆盖。
- **每帧信息模型**：分镜 cut 的 `atmosphere`、`sfx_cues[]`、`bgm_cues[]`（帧区间）进入律表与 `timesheet.frame_context`，并注入 Layout/原画/背景/仕上提示词；Web 工作台任意一帧都能看到当下台词/SE/BGM/氛围。
- 离线 mock demo《风铃与旧车站》：P1 原作解读 → P5 设定 → Gate A/B → C1–C6 × 3 cuts → 剪辑 → Gate F；产出 12 秒 720p 占位 mp4（24 fps，288 帧，h264），含氛围与贯穿三 cut 的 BGM cue。
- 测试：103 个通过（状态机全部迁移/打回失效/reopen；律表展开与校验；schema 同步；端到端；视觉预检 fail-closed；素材提取；CLI；Web API 11 项 + AI 助手 13 项 + 联网搜索 7 项 + Provider 设置 6 项）。

**Exit Criteria（已验证）**

- `sakuga demo --force` → `complete=True`；
- `sakuga validate examples/demo-short` → 0 失败；
- `pytest` 全绿。

**当前边界**（详见 `06_architecture.md` §11）：出图/中割/上色为占位实现；真实模型适配器为参考实现且**尚未把 refs 作为图像输入发送**；漫画/PDF 页级读取未接入（仅 txt/md/docx 提取）；律表为单层单 cadence 简化模型；局部返修是整阶段重跑 + 文本反馈；自动 QA 不阻断。人工评审由 `--auto-approve` 模拟（标记 `auto_simulated`）。

## 阶段 1：1 分钟样片（约 15 cut）——把“感觉可行”变成数字

**入口条件**：确认 API 供应商与预算（推理约 ¥650–1,450，取整预算 ¥700–1,500）；准备原创角色三视图/原创短篇（避免同人 IP 与训练数据熟脸）；指定 1 名作监 + 1 名演出（可兼）。

**做法**

1. 接入真实 Provider（`OPENAI_API_KEY` + `--provider openai` 或自写 provider），**先接通参考图输入**（images/edits 或 Responses `image_generation` 输入图）与结构化输出，用现有 prompt 模板跑通 `sakuga run` + 人工 `sakuga review`。
2. 把样片拆成 15 个 cut（可分 3 场戏），覆盖：对白、特写、动作、转场、1 个背景复用（`reuse_of`）练习。
3. 每个关口真实走人工评审：Gate A/B 一次性定稿；Gate C/D/E 每 cut 记录 decision + `corrections` + 时间戳。
4. 至少 **2 轮**（同输入不同 seed）以估计方差；同一提示重复 3–5 次测首次通过率。
5. 用 `sakuga report` + 人工记录填表：

| # | 未知数 | 怎么量 | 决策含义 |
|---|---|---|---|
| ① | **原创角色原画接受率** | Gate D 首轮通过的 cut/原画比例；`corrections` 的红线问题分布 | <30%：缩小目标/换模型/加参考约束；30–60%：多候选+自动筛；≥60%：可扩 |
| ② | **跨镜头一致性** | 同一角色跨 3+ cut 的人审 on-model 率；自动身份相似度（cosine，阈值 0.65/0.70）与人工的相关性 | 自动指标不可信就调参；漂移严重加 LoRA/参考图 |
| ③ | **可控性 / 分镜服从度** | Layout/原画是否按镜头、机位、构图出；layout 叠加 IoU 或人审 | 低则加强 layout 条件（ControlNet/线稿条件/Layout 图输入） |
| ④ | **分层可用率** | 线/色/影可分离比例；返修工时 | 决定 C4 后人工修补编制与工具选型 |
| ⑤ | **插值返工率** | 中割失败帧/总中割（`interp_failures`）；每 cut 插值 vs 模型补画比例 | 失败率高→回退加关键帧（成本回 C2）或换插值方案 |
| ⑥ | **自动质检漏检率** | 预检通过但人审打回的比例（抽检 100%） | 校准阈值与预检提示；决定各 gate 抽检比例 |
| ⑦ | **成本/时间** | 每 cut 图像调用数、token、耗时；`sakuga report` | 反推整集成本；修正重试系数 |

**Exit Criteria**

- 15 cut 全流程产出可播放的 1 分钟样片（含至少 1 次 Gate E 打回→重做→通过）。
- 7 个数各有区间与置信度（重复 ≥3 次），并写成一页《样片结题》。
- 决定：扩到 5 分钟，还是先修单点（如一致性/Layout）。

## 阶段 2：单场景 / 5 分钟（30–60 cut）——跑顺“人机流水线”

**目标**：把样片里的“人工盯每一步”变成可重复的流水线。

- **并行调度**：替换 `Engine._step_cut` 的单进程串行（`cut_runnable` 已建模依赖），按 cut 并发 fan-out；ledger/state 换中心存储。
- **真实中割/上色/合成后端**：接入插值/上色模型或人工外包；`render.py` 换 Blender/AE/Nuke/Remotion 后端；支持 `dissolve/wipe/match_cut`。
- **候选生成与选择**：`candidates_per_asset > 1` + 自动预检 + 人审只挑候选；降低首轮接受率对成本的冲击。
- **资产库/兼用**：背景复用（`reuse_of`）+ 色変え（`palette_by_time`）；整 cut 兼用、BANK 清单与同场景背景一次性产出（见 TODO）。
- **看板/报表**：`report.py` 指标按 cut/阶段汇总；Web 工作台（`sakuga web`）已按工作顺序提供 6 步工顺、内联审稿、Cut 逐帧工作台、AI 对话端口（修图 / 改设定 / 联网搜索）与记录/校验页；整集阶段需补多用户/鉴权、大列表分页与 WebSocket 推送（见 TODO 16）。

**Exit Criteria**

- 30–60 cut 全部通过 Gate C/D/E；作监每日审稿吞吐 ≥ 目标（预测 **0.5–1.5 人月/集**，见 07）。
- 墙钟：从 Gate A 到 Gate F ≤ 2 周（不含前期）。
- 单 cut 推理成本与样片预测偏差 ≤ ±40%。

## 阶段 3：整集（22 分钟，约 300 cut）——首次端到端交付

- **规模**：300 cut 的并行调度、断点续跑、重试/预算护栏；设定圣经的检索与上下文管理（分集资产包、场景/角色索引）。
- **质量**：总作监抽检机制（自动预检 + 人审采样）；跨 cut 连续性检查（服装/道具/光源/色彩）；成片 QC 清单与母版输出（分辨率/帧率/色域/编码）。
- **人员**：作监 **0.5–1.5 人月/集**（按 07 修正值；旧粗估 1.5–2 人月/集为 4,500 张粒度，以样片实测校准）+ 演出/导演关口；制片管理 cut 状态与期限。
- **成本**：推理 ¥1.4–3.3 万 + 人工 ¥3–15 万/集（见 07 文档）；按样片实测重算。

**Exit Criteria**

- 一集 300 cut 在预算内完成并通过 Gate F；成片达到约定档位（“有限动画/动态漫级” 或 “标准 TV 级”——立项时写死）。
- 形成可复用的制作包：设定圣经模板、prompt 版本库、质检阈值、返修 SOP、成本报表。

## 阶段 4：系列化（季番 / 多集）

- 跨集一致性：总作监统一、角色设定锁定、色彩设计跨集复用；每集 `episode_id` 扩展。
- 资产复用与 BANK：复用率指标、单集边际成本下降。
- 模型换代：Provider 抽象 + pricing 配置 + 回归集（20–50 cut 金标 + 自动指标）在换模型前必跑。供应商停服 → 多 provider 回退链。
- 持续评测：金标集 + rubric + 人审一致性（Kappa）；prompt/模型变更即回归。

## 风险与缓解

| 风险 | 信号 | 缓解 |
|---|---|---|
| 原画接受率过低 | Gate D 首轮 <30%；打回原因集中于 off-model/不服从 layout | 多候选、加强参考/LoRA、控制 layout 条件、缩小相机/姿态幅度、换模型 |
| 角色漂移 | 跨 cut 同一角色不像 | 设定圣经 + 参考图/LoRA + 身份相似度门限 + 人审；角色资产锁版本 |
| 分层可用率低 | finish 前后大量人工修补 | 设计阶段按“可拆件”造角色；分割/上色工具选型；必要时人修关键层 |
| 插值失败（大形变/手/发） | `interp_failures` 升高 | 加密关键帧回退 C2；对难动作改用 1 拍 2 或人工作画；视频模型只做候选 |
| 自动质检漏检 | 预检通过却被人打回 | 用样片校准阈值；异模型评审；抽检比例动态调整 |
| 人工作监瓶颈 | 待审队列增长、单 cut 审稿时间变长 | 关口前移（layout 先审）；局部编辑通道（corrections）；返修预算上限；清单化验收 |
| 误差累积（300 cut） | 后段 cut 一致性/质量下滑 | 每个 cut 独立状态机 + 金标回归 + 总作监抽检 + 早停规则 |
| 成本超支 | 重试系数/质量档位失控 | ledger 预算护栏、预览档→定稿档、Batch/缓存、候选数限制 |
| 供应商变更/停服 | 模型下线/涨价/限流 | Provider 抽象 + 多 provider 回退 + 版本 pin + 资产/harness 可迁移 |
| 法律与合规 | 上线地区要求 AI 标识/授权 | 只在独立目录用自有/授权素材；按发布地区补齐 AI 生成标识（如《人工智能生成合成内容标识办法》2025-09 施行）、C2PA、日志留存。**本框架只做技术管线，不处理版权/IP 决策** |
| 舆情/披露 | “AI 动画”标签争议 | 提前确定披露口径与人工参与程度；保留评审与人工修改记录 |

## 下一步（仓库内 TODO，按优先级）

1. **真实 Provider + 参考图闭环**（M1 第一优先）：用 `--provider openai` 跑 1 个 cut 的 C1–C2；把 `ImageRequest.refs` 真正作为图像输入发送（images/edits 或 Responses `image_generation` 工具）并传 seed/quality；structured outputs JSON Schema；修适配器字段。
2. **原作 ingest 管线**：漫画/PDF 页级 VLM/OCR（每页结构化：页码、阅读顺序、分格、气泡台词+说话人、拟音、视觉线索、quote/locator）+ 长文分章 map-reduce → 页/章级产物契约；`source_analysis` 支持按章/页读取；Gate G1 覆盖检查；mock 加漫画样例。
3. **局部返修内核**：`Correction` 增 bbox/frame/status/resolved_in_version；Review 绑定 artifact 版本+hash；按 `drawing_ref` 只重绘被点名的 drawing（mask/inpaint 或 image edit）、未改原画复用；retake sheet 产物；CLI 支持 region/逐条 target_stage；finish/background/douga 消费结构化指示。
4. **演出检查 / 原撮（animatic，TAKE0）**：用 `timesheet` + layout/genga 静帧 + 临时背景合成低清预览 mp4，在进入 douga 前审 timing/表演（Gate D 加看 animatic 项或独立 TAKE0 关口）。
5. **律表扩展**：多角色层（A–F）、タメ・ツメ/不等间隔、逆シート（●）、空セル（×/～）、Re 循环、混拍（1/2/3 コマ）；`GengaPlan` 按角色/段输出中割枚数与 spacing；门限级高级 timing 支持。
6. **多角色与色彩工程**：分层渲染（A/B/C 层）+ 各角色 palette/refs；按分镜需求补设定（表情集/poses/小物 prop 资产/服装变体/口型集）；分 cut `color_spec.json`（部位×normal/shadow/highlight/line）与色板 ΔE 校验；`palette_checked` 做实。
7. **分镜画面与前期资产**：`CutSpec.panel_file` 生成分镜面板草图（Gate A 视觉对照 + C1/C5 参考）；可选 イメージボード/キービジュアル资产与关口；改编类项目的原作者/编辑监修记录槽位（`reviewer_role="原作監修"`）。
8. **候选与预算护栏**：`candidates_per_asset` 生效（N 候选 + 预检打分 + 人审挑一）；`max_rework_rounds_per_gate` 超限阻断/升级；ledger 实时上限；降级策略（预览→定稿）。
9. **真实插值钩子**：`run_douga` 的 in-between 抽象为 `Interpolator` 接口（本地/远程/人工），失败帧触发 C2 补关键帧或 `request_changes` 自动事件；`interp_failures` 非空时自动 hold。
10. **并发调度与持久化**：基于 `cut_runnable` 的 cut 级并行 worker；状态原子写 + 并发锁；ledger/reviews 并发安全。
11. **渲染后端与格式**：`RenderPlan` → 适配层（Blender/AE/Nuke/Remotion）；OTIO/EDL 导出；`dissolve/wipe/match_cut` 转场；`subtitle_mode` CLI 开关；整 cut 兼用/BANK 继承逻辑。
12. **音声接口补齐**：分镜/律表层已建帧级 SE / BGM cue（`sfx_cues` / `bgm_cues`、跨 cut 连续 `cue_id`、mood）；仍需口型轨（closed/mid/open 或 あいうえお）、字幕/テロップ轨、真实音频合成与混音、TTS 对接（`edit/dialogue_timing.json` 已提供绝对帧台词表）。
13. **评测脚本**：角色一致性/布局 IoU/闪烁检测离线评测 CLI，用于样片打分与回归；预检漏检率统计（join `*_qa.json` × `reviews.jsonl`）。
14. **样片执行包**：15 cut 样片分镜模板、记录表、`sakuga report` → 结题表生成脚本。
15. **合规开关**：输出内嵌 AI 生成标识/元数据（按地区）。
16. **Web 工作台增强（面向整集/多人）**：鉴权与多用户角色（评审人/只读）、WebSocket 或 SSE 推送任务进度与助手流式回复、300 cut 级列表虚拟化与分页、拖拽调整 cut 顺序/拆分 cut（带总帧数再平衡）、历史版本对比（`*_v{n}.json` diff）、审片评论时间线、时间线剪辑 UI、分镜面板图与 animatic 预览；AI 修图接真实图像 edit（refs / mask / 按 region 局部重绘：images/edits 或 Responses `image_generation` 带输入图），助手请求期间释放项目锁（异步 job + 确认卡片）；默认仍保持本地单机可用。

## 后续调研待办（来自 `research/06_completeness_critic.md`）

5 份调研完成后由独立性批评列出的缺口，按本框架当前范围筛选（用户已明确「声音暂不管、外包/法务先不管」）：

| 缺口 | 何时需要 | 说明 |
|---|---|---|
| **音声工程**（アフレコ/プレスコ/MA/声优/口型/响度） | M3 整集前（若交付需声音） | アフレコ是「先有編集映像再配音」，プレスコ相反——决定口型/台词 timing 的生成顺序；本框架已留 `dialogue[]` 时间轴，阶段设计待补 |
| **撮影的 color management 与素材语义** | M2 真实后端前 | sRGB 生成素材 → 仕上/背景/撮影 → Rec.709 交付的转换、α/叠加/加算、gamma、8/16bit、图层顺序；3 コマ打ち hold 与相机关键帧的关系 |
| **3DCG / 2D-3D ハイブリッド** | M2–M3 | 3D レイアウト、セルルック、渲染分层（深度/法线）、3D 相机与 2D 角色合成（Blender 5.x headless 候选） |
| **編集・V編・考査・納品细节** | M3 | 本編集/V 编分工、テロップ/クレジット/色パカ/频闪考査、配信/放送母版（ProRes/IMF/ARIB）、V 编后不可改 |
| **成本基准细化** | M1 后 | 通常 TV 1,000–1,500 万円模型 vs 3,800 万円特殊案例已区分；工程别配分、内外注单价差、返修率/人时实测仍需样片数据 |
| **RACI・演技/演出评价基准** | M1 前 | 谁最终裁决、全修/部分修/无修标准、演技（しぐさ・間・目線・シルエット）的评审 rubric——自动 QC 替代不了 |
| **实测产能 / 返修率 / 人审负荷** | M1–M2 | 如 OLM ACTF2026 的实测（仕上工时 −30–50%、作监支援返修 40%→10%）；用样片建立自己的数字 |
| **法务・AI 治理・机密管理** | 上线前（当前按用户要求先不处理） | 日本文化庁 AI と著作権、AI 事业者指南、声优肖像/日本俳優連合 AI 指南、未公开素材外发/NDA/私有推理、生成物权利/署名 |
| **AI 受入基准 / 缺陷分类 / 数据集 / 资产 schema** | M1–M2 | 通用指标 ≠ 制作合格；设定画/カラーモデル 的机器可读 schema（已有 `character_sheet`/`art_bible` 雏形）；数据集许可 |
| **海外外注・動仕 的 2026 实务** | M3（make-or-buy 决策） | 9 成外注、地区结构变化、カット袋/数据交付/返修 QC 与自由职业法实务 |

> 这些不是现在要全部实现的：先做 M1 样片测数，再按 Exit Criteria 决定是否进入声音、3DCG、V 編/纳品等分支。

## 里程碑一览

| 里程碑 | 规模 | 目标 | 状态 |
|---|---|---|---|
| M0 框架 | 1 cut 离线 | 全流程状态机 + 契约 + demo + Web 工顺工作台 + AI 对话端口 + 4K | ✅ 完成 |
| M1 样片 | 15 cut / 1 分钟 | 测出 7 个数，决定是否扩 | ⏳ 待真实模型接入 |
| M2 场景 | 30–60 cut / 5 分钟 | 并行流水线 + 真实后端 | ⏳ |
| M3 整集 | 300 cut / 22 分钟 | 首集交付，预算内 | ⏳ |
| M4 系列 | 多集/季番 | 资产复用 + 回归体系 | ⏳ |
