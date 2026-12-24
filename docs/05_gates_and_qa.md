# 05 · 关口、验收清单、返修协议与 QA

> 完整可执行的清单在 [`checklists/gates.yaml`](../checklists/gates.yaml)（红线 = 必打回；黄线 = 记录后放行）。
> 本文解释这些关口为什么存在、怎么用、自动 QA 做到什么程度、以及评估指标怎么算。
> 对应代码：`state.py`（迁移）、`engine.py`（评审 API）、`qa.py` + `context.checked_image`（自动预检）、`report.py`（统计）。

## 1. 关口总表（Human gates）

| Gate | CLI `--gate` | 对象 | 评审人（建议） | 审什么（产物） | 通过后 |
|---|---|---|---|---|---|
| G0 立项规格 | （`init` 前） | 项目 | 制片人、导演 | `project.yaml` | 开始 P1 |
| G1 原作解读 | `source` | episode | 导演、编剧、设定 | `analysis/source_analysis.json` | 进入改编（P2） |
| G2 剧本/系列构成 | `script` | episode | 导演、编剧、制片人 | `bible/story_bible.json`、`series_plan.json`、`screenplay.json` | 分镜与设定并行启动 |
| **Gate A 分镜** | `storyboard` | episode | 导演、演出 | `storyboard.json`（cut 表） | （与 Gate B 都通过后）实例化 cuts |
| **Gate B 设定** | `design` | episode | 导演、角色设计/总作监、美术监督、色彩设计 | `asset_registry`、`character_sheet` × N、`art_bible` | 锁定资产（`locked`）、实例化 cuts |
| **Gate C Layout** | `layout` | cut | 作画監督、演出 | `layout.json`、`layout_v*.png`、`layout_qa.json` | 允许 genga / background |
| **Gate D 原画** | `genga` | cut | 作画監督（总作监：关键镜）、演出 | `genga.json`、`timesheet.json`、`G*.png`、`genga_qa.json` | 允许 douga；background 独立 |
| **Gate E Cut 成片** | `cut` | cut | 演出、作画監督、导演（抽检） | `composite.json`、`cut.mp4`、`composite_qa.json` | cut `approved`（全部后进入 assembly） |
| **Gate F 全片** | `final` | episode | 导演、制片人 | `edit_list.json`、`episode.mp4`、`episode_qc.json` | 全部 cut `locked`，交付 |

**命令**：

```powershell
# 通过
sakuga review <project> --gate genga --cut C001 --decision approve --by "作监甲" --role "作画監督" --note "OK，G2 手略修"
# 打回（cut 级：可指定重做阶段 + 逐条修正指示）
sakuga review <project> --gate cut --cut C001 --decision request-changes --by "演出乙" --role "演出" `
    --note "回头动作不连贯" --target-stage genga `
    --correction "red|G3|回头姿态缺中间过渡，补一张关键原画" `
    --correction "yellow|G1|发梢飘动幅度略大"
# episode 级打回：script 可 --target-stage adaptation|screenplay；storyboard/design/final 不需要 target
```

- 每次评审追加一行 `ReviewRecord` 到 `reviews/reviews.jsonl`（`review_id` 递增、`corrections[]`、`target_stage`、`artifact_version`（cut 关口记录所审产物版本）、`auto_simulated`）。
- 评审命令会推进状态机（通过 = 解锁下游；打回 = 目标阶段 `rework` + 下游失效），**不会**自动运行引擎；接着执行 `sakuga run` 即可继续。
- **重新打开已通过的关口**：`sakuga review ... --decision request-changes --reopen`。典型用法：Gate F 通过后要修单个 cut → 先 `--gate final ... --reopen`（解锁 cuts、assembly 置 rework），再 `--gate cut --cut C001 ... --reopen --target-stage finish`；Gate B 通过后要改设定 → `--gate design ... --reopen`（cuts 清空重建）。locked 的 cut 不能直接 reopen。若在 Gate F 待审时打回 / 重新打开某个 cut，`assembly` 会自动作废且 `final` 关口归零，修好并通过 Gate E 后需重新剪辑再过 Gate F。`target_stage` 按关口校验（script: `adaptation`/`screenplay`；cut 的 `cut` 关口：任意 cut 阶段；其它关口不接受），非法值在状态变化前拒绝。
- 重做时阶段会读取最近一次打回的意见（`notes` + `corrections`）并放进 `review_feedback`：layout/genga 进 LLM payload（genga 另存 `GengaArtifact.review_feedback`），douga/finish/background 进图像 prompt（见 §3.2）。**注意**：当前是整阶段重跑 + 文本反馈，不是按 drawing/region 的局部重绘（见 06 §11）。

## 2. 各关口检查要点（摘要；完整版见 YAML）

### G1 原作解读（source）
- ✅ 每个主要角色带 `evidence`（source_id + locator + 原文引用）；名场面/不可改约束可回查；改编风险与待确认问题已列。
- ⛔ 红线：核心设定与原作矛盾且无依据；关键结论无引用来源。

### G2 剧本（script）
- ✅ 改编方针（faithful/balanced/loose）与 must_keep/forbidden 明确；节拍支撑目标时长；关键台词保留；心理/旁白已转成可见动作/表情/少量モノローグ。
- ⛔ 红线：违反 forbidden/do_not_change；关键角色 OOC 或原作主线被改写。

### Gate A 分镜（storyboard）
- ✅ cut 编号连续唯一；**时长（帧）之和 = 目标帧数**；每 cut 的景别/机位/运镜/动作/角色与表情/背景/道具/台词/音效/转场齐全；`atmosphere`（氛围）写明；SE（`sfx_cues`）与 BGM（`bgm_cues`：cue_id、情绪 mood、帧区间、强度）已标注且不超出 cut 时长；轴线与连续性写明；兼用 `reuse_of` 已标；台词 `timing_hint` 与 `kind`/`on_screen`；`performance_notes`（コマ打ち倾向）。
- ⛔ 红线：总时长不等于目标且未说明；与原作必须保留场景冲突；相邻 cut 服装/造型无理由变化。
- 编辑窗口：Gate A 通过前可在 Web 工作台在线修改 cut 白名单字段（含氛围、台词、SE/BGM 帧区间；总帧数约束实时校验）；打回后的在线修订点「提交复审」回到待审；通过即锁定，再改走打回 / 重新打开（`reopen`）。

### Gate B 设定（design）
- ✅ 每个角色：三面图 + 表情集 + 色指定（hex）；`must_match_features → consistency_anchors` 对应；`avoid` 明确；美术设定与 story_bible 一致；资产登记版本/prompt/refs。
- ⛔ 红线：与 must_match_features 冲突；缺正/侧/背任一视角或色指定；角色剪影/配色撞车。

### Gate C Layout（layout）
- ✅ 景别/机位/透视/视平线与分镜一致；人物站位/大小/朝向符合 `layout_notes` 与设定比例；背景透视与人物地平线一致；运镜预留画幅余量；与设定并排对照无 off-model。
- ⛔ 红线：构图与分镜镜头意图不符；比例或透视明显崩坏；关键角色 off-model。
- 打回：`layout` 直接重做 C1，C2–C6 全部作废（自动重置）。

### Gate D 原画（genga）
- ✅ 关键姿态覆盖动作/情绪节点（首帧 G1）；律表无空隙且覆盖整段；コマ打ち与关键帧帧号合理；角色 on-model；手/脸/道具无明显崩坏；动作方向/轴线正确；表情与台词情绪匹配、台词 timing 对位；能局部修的用 `corrections` 而不是整张重来。
- ⛔ 红线：off-model；关键姿态不表达分镜动作/情绪；律表时长与 cut 帧数不一致。
- 打回：`genga` 重做 C2（background 保留）；方向性错误可 `--target-stage layout` 回溯 C1。
- AI 局部修图（Web 工作台）：打回后也可以只修个别原画——例如「把 G2 的右手抬高一点」只重画 G2（新文件 `v{n}_G2_ai{k}.png`，其余原画、律表不动），完成后 Gate D 自动回到待审；角色 / 美术设定可在 Gate B 通过前让 AI 改（提案 → 应用）或重画设定图。

### Gate E Cut 成片（cut）
- ✅ 播放观感：动作连贯、无跳帧/黑帧/闪烁；节奏与台词对位；台词 / SE / BGM 的帧时机与分镜、律表一致（`sfx_cues` / `bgm_cues` 区间落在成片对应位置）；运镜幅度与分镜一致；转场正确；人物与背景光影/色调统一、氛围与分镜 `atmosphere` 相符；律表展开帧数与时长一致；字幕不挡主体。
- ⛔ 红线：明显漂移/穿帮；帧数/时长错误、黑帧、严重闪烁；动作断链。
- 打回必须选**最小的重做范围**：`--target-stage ∈ {layout, genga, background, douga, finish, composite}`（默认 `composite`）。下游阶段自动失效；若回溯到 `layout`/`genga`，对应的 Gate C/D 需要**重新通过**。
- AI 局部修图（Web 工作台）：打回对象是 `finish` / `background` / `composite` 时，可以让 AI 只重画仕上单张（或全部）、按指示重画背景三层、或单独重新合成成片——修完自动重新合成并回到待审；若重新合成失败，Gate E 会被降回待重做，旧视频不会被当作待审成片。打回对象是更早工序时，AI 会拒绝并提示先处理对应工序。

### Gate F 全片（final）
- ✅ 跨 cut 服装/道具/光源/色彩一致；总时长与目标一致；cut 顺序/转场/字幕完整；交付清单齐全（母版、分镜、律表、设定、评审记录、账本）。
- ⛔ 红线：cut 缺失/顺序错误/总时长超限；明显连续性问题。

## 3. 评审记录与返修协议

### 3.1 ReviewRecord

```json
{
  "review_id": "R0009", "gate": "cut", "target_type": "cut", "target_id": "C003",
  "episode_id": "ep01", "decision": "request_changes",
  "reviewer": "演出乙", "reviewer_role": "演出",
  "notes": "结尾回头动作不够清楚",
  "corrections": [
    {"severity": "red", "region": "", "drawing_ref": "G3", "instruction": "回头姿态缺中间过渡，补一张关键原画", "target_stage": ""}
  ],
  "target_stage": "genga", "auto_simulated": false, "created_at": "2026-12-23T00:10:00Z"
}
```

- `severity`：`red` 必改（不通过）；`yellow` 可记录放行（下一版或后续工序处理）。
- `drawing_ref` / `region`：定位到具体原画编号或画面区域（例如 `x:340,y:200,w:120,h:90`），便于做局部重绘/局部修正，而不是整张重 roll。
- 每个对象（episode gate 或 cut gate）的决策序列构成 `sakuga report` 的首轮通过率统计。

### 3.2 返修回路（与状态机对应）

```
Gate C 打回 → layout 重跑（v2）→ Gate C 再审 → 通过 → genga / background
Gate D 打回 → genga 重跑（v2）→ 律表随 genga 版本重生成 → Gate D 再审 → 通过 → douga
Gate D 打回且 --target-stage layout → layout 重跑 → Gate C 再审 → …
Gate E 打回 --target-stage finish → finish 重跑 → composite 重跑 → Gate E 再审
Gate E 打回 --target-stage genga → genga 重跑（律表 v2）→ Gate D 再审 → douga → finish → composite → Gate E
Gate E 打回 --target-stage background → background 重跑 → composite 重跑 → Gate E 再审
Gate E 打回 --target-stage layout → layout 重跑 → Gate C 再审 → genga / background → … → Gate E
```

- 打回目标之外的已完成阶段保持 `done`（如 Gate E 只打回 finish 时，genga/douga/background 不动）。
- 每次打回 `reworks[gate] += 1`。**cut 级阶段**每次执行 `attempts[stage] += 1`、产物 `version` 递增，并保留旧版本的 PNG 与 JSON 副本（`layout_v1.png` / `layout_v1.json`、`genga_v1.json`、`timesheet_v1.json`、`finish_v1.json`、`background_v1.json`、`composite_v1.json`…）；角色设定与美术板也版本化（`sheet_v{n}.json`、`artboard_<loc>_v{n}.png`）。**剧集级前期产物**（source_analysis/story_bible/series_plan/screenplay/storyboard）没有 `version` 字段、重跑原地覆盖，仅 `episode.reworks[gate]` 计数。
- **反馈注入**：重跑阶段时，引擎把该 cut 最近一次与目标阶段相关的 `request_changes` 记录的 `notes` + `corrections` 作为 `review_feedback` 注入：layout/genga 进 LLM payload（genga 另存 `GengaArtifact.review_feedback`），douga/background/finish 进图像 prompt。**这仍是“整阶段重跑 + 文本指示”**：未实现按 `drawing_ref`/region 的局部重绘、未改 drawing 复用与 mask/inpaint（M1/M2 TODO，见 08）。
- **返修预算**：`project.budget.max_rework_rounds_per_gate`（默认 2）。框架累计 `reworks` 并可在 `report`/`status` 中查看；当前**不强制阻断**（仅在报告/状态可见），整集阶段建议超限升级到总作监/导演。
- **review 之后的状态查询**：`sakuga status <project>` 显示每个 cut 的各阶段状态与关口状态，以及 `next_pending_action`。

### 3.3 人工关口的工作方式（建议）

| 阶段 | 评审范围 | 建议工具化辅助 |
|---|---|---|
| Gate C Layout | 100% 审（样片期 100%，整集可先审风险 cut） | 与分镜叠图、与角色设定并排 |
| Gate D 原画 | 100% 审（作监） | 自动预检标红（布局服从/on-model）、关键姿态连播看动作、律表与台词对位检查 |
| Gate E 成片 | 100% 审（演出）+ 导演抽检 ≥20–30% | 与分镜对照、自动 QC 报告、前后 cut 连播看连续性 |
| Gate F 全片 | 100% 看片 | 全片 QC 报告 + 连续性清单 |

> 先做一遍“人审 100% + 自动预检全开”，用样片统计**自动预检漏检率**，再决定哪些 cut 可以降为抽检。

## 4. 自动预检（VLM / 代码 QA）

### 4.1 两层自动 QA

**A. 视觉预检（`ctx.checked_image`，模型驱动）**：每次生成图像后 `provider.inspect(...)` 问一组 checks；生成的图像为 `images`，该请求 `refs`（layout 图、角色设定图、美术板等）转为 `VisionRequest.reference_images` 一并送给 VLM 做对照；**fail-closed**：请求的 check 只要有一个没返回就记为失败；有 error 级失败则 `seed+attempt` 重试（上限 `budget.max_image_attempts_per_asset`，默认 4）；结果写 `AutoQAReport`（`*_qa.json`）。

| 产物 kind | checks | 判定依据（真实模型提示词见 `prompts/qa_precheck.md`） |
|---|---|---|
| `layout` | `layout_follows_storyboard_camera_and_composition`、`perspective_and_horizon_consistent`、`character_scale_and_placement_reasonable` | 参考图=角色设定图；对照分镜 cut 的景别/机位/构图与 layout_notes |
| `genga` | `follows_approved_layout`、`character_on_model`、`clean_lineart_ready_for_inbetweening` | 参考图=已通过 layout 图 + character_sheet；对照 consistency_anchors |
| `background` | `background_matches_art_bible`、`layer_separation_clean` | 参考图=layout 图 + 美术板；对照 art_bible style/palette/time_of_day |

> 视觉预检是**筛查**不是终审：模型可能自评偏高/漏检，必须用人工评审校准（见 07 文档“自动质检漏检率”）。
> 当前边界：`character_sheet`/`art_board`/`douga`/`finish` 不走 `checked_image`（`design` 的三面图/表情由 Gate B 人审；`douga`/`finish` 用代码 QA）；**参考适配器尚未真正把 refs 作为图像输入发送**（M1 TODO），mock provider 忽略 refs。

**B. 代码级 QA（`qa.py` + 各阶段 `*_qa.json`）**：确定性、零成本。

| 阶段 / 产物 | checks（节选） |
|---|---|
| 通用 | 文件存在、图像可读（Pillow `verify`）、JSON 过 pydantic 校验 |
| `genga` | `key_drawing_count`、`drawing_files_exist`、`timesheet_expands_to_duration`、`key_frames_sorted_and_in_range`；模型级：律表层无空隙/无重叠/覆盖时长；台词超出 cut 帧数直接抛错（不再静默截断） |
| `douga` | `every_frame_has_drawing`、`all_drawing_files_readable`、`every_drawing_used`、`no_interp_failures` |
| `finish` | `finish_covers_all_douga_drawings`、`all_finish_files_readable`、`palette_design_present`（warning；`palette_checked` 目前仅表示文件可读，真实色板 ΔE 为 M2 TODO） |
| `background` | `layers_present`（far/mid/fg）、`all_layer_files_exist` |
| `composite` | `frames_rendered`、`frame_files_written`、`cut_video_encoded`（有 ffmpeg 时 error，无 ffmpeg 时 warning）、`cut_video_exists`（同左） |
| `assembly` | `cut_count_matches_storyboard`、`total_duration_matches_storyboard`、`episode_duration_matches_target`、`all_cuts_approved`、`episode_video_encoded`、`episode_frame_count`（ffprobe ±1）、`episode_resolution` |
| storyboard（模型校验 + 阶段校验） | 模型：`total_duration_frames == Σ duration_frames`、cut_id 唯一且正则 `^C\d{3,}$`、fps ∈ {24,25,30}、`reuse_of` 必须指向更早 cut；阶段：`run_storyboard` 写盘前强制 `total == round(target_runtime_sec × fps)` |
| timesheet（模型校验） | 每层 cells 从 0 无缝隙/无重叠覆盖 `duration_frames` |
| `sakuga validate` | 所有已存在 JSON 产物过模型 + 产物引用的媒体文件存在性（layout/genga/douga/finish/background 图片、`edit_list.output_video`、`episode.mp4`）与 composite 帧数 |

`passed` 仅由 **error 级** checks 决定；warning 失败会留在报告里但不阻断。自动 QA 失败**不阻断状态机**——它把问题带到下一个关口让人判断。

### 4.2 可扩展的自动指标（真实部署建议）

| 指标 | 方法（建议） | 备注 |
|---|---|---|
| 角色一致性 | 人脸/角色 embedding（ArcFace/InsightFace、CLIP/DINO）与设定图相似度；参考阈值：cosine <0.65 触发修复、>0.70 通过 | 阈值需在样片上校准；同人/熟脸 IP 会虚高 |
| Layout 服从度 | 线稿叠加 / 边缘 IoU（建议 ≥0.60）、深度/pose 对齐；或 VLM+人审 | 作为重试门限 |
| 色指定符合度 | 图像颜色聚类与色板 ΔE（如 ΔE ≤ 8）；漏涂/脏边 | 需要调色一致性处理 |
| 闪烁/boil | 相邻帧亮度/直方图差、光流一致性、线宽波动 | 阈值如亮度差 >12 告警；抽帧连播最直观 |
| 构图/解剖异常 | 手/眼/比例检测（专用模型或 VLM）、pose 合理性 | VLM 单帧尚可，运动连贯性弱 |
| 时长/帧数/分辨率/码率 | ffprobe / 文件校验 | 已有（`assembly`） |
| 评审一致性 | 多评审对同一对象的 approve 一致率 / Cohen's Kappa | 用于校准清单与培训 |

## 5. 评审统计与指标

- **首轮通过率** = 首次决策为 `approve` 的对象数 ÷ 被评审对象数（`report["gates"]["first_pass_rate"]`）。注意“对象”是 gate×target（例如 `layout:C001`、`cut:C002`、`storyboard:ep01`）。
- **打回次数** = `request_changes` 总数；分关口/分 cut 的 `reworks`。
- **重试系数** = 阶段总执行次数 ÷ 完成 cut 数（`stage_attempts`）。
- **自动预检漏检率** = 预检 passed 但人工打回的对象数 ÷ 人工打回对象数（需要 join `*_qa.json` 与 `reviews.jsonl`；样片期建议写个脚本统计，见 `08_roadmap.md` TODO）。
- **人工一致性**：同一批 cut 两人独立评审的一致率。
- 这些数字如何进入成本/容量模型见 [07_cost_and_metrics.md](07_cost_and_metrics.md)。

## 6. 验收口径示例（可直接用于样片）

1. Gate C：layout 与分镜 cut 的景别/机位一致；人物比例误差 ≤ 设定比例的可见偏差；无红线项。
2. Gate D：首轮通过率 ≥ 60% 为“可扩”门槛；打断原因按 `corrections` 分类统计（off-model / 不服从 layout / 动作/表情 / 手/道具 / 其他）。
3. Gate E：帧数 = `duration_frames`（误差 0）；无黑帧/跳帧；首尾 fade 正确；台词字幕在 `dialogue` 区间内出现。
4. Gate F：`episode_qc.json` 全 error checks 通过；总时长与目标偏差在约定范围；连续性清单逐项签字。

## 7. 附录：工业化 QA 参考（调研速查）

### 7.1 数字制作主链上的检查节点（每个交接点都是一次 check）

```
絵コンテ → レイアウト＋ラフ原画 → 原画 → 動画(中割) → 動画検査 → スキャン/トレス → 色指定
→ 仕上げ → 仕上検査(セル検) → 撮出し → 撮入れ → 撮影 → ラッシュ(TAKE0/1/2) → 編集 → V編 → 納品
```

- **ラッシュ三档**：**TAKE0** 只由演出・作監・制作进行看作画与タイミング（**不看色**）；**TAKE1** 各 section 责任人看色味与效果处理；**TAKE2** 以后确认返修是否落实。本框架 Gate E 对应 TAKE1 性质（画面+节奏），Gate F 对应最终确认。
- **タイムシート 是唯一贯穿全流程的控制文档**（Oki 2026），但没有行业通用数据模型——这是本框架把它做成 `Timesheet` JSON 契约的原因。
- 典型红线错误（工业通用）：①角色崩坏/身份错（顔型・髪・目・衣装・左右）；②透视/轴线/比例错、越轴；③线抜け/重なり/不闭合→色漏れ；④色パカ、色指定/色パターン違い、色トレス線漏れ；⑤割り間違い/逆行/中割り抜け、原画番号・動画番号・タイムシート不一致；⑥撮ミス（位置ズレ、フレア/パラ抜け、フレーム落ち、解像度/フレームレート違い）；⑦尺（本編尺超過、カット尺不一致、音ズレ）；⑧考査（明滅、テロップ/クレジット誤り）；⑨文件（命名、連番、α/色空間/ビット深度、版の取り違え）。

### 7.2 工期、返修与成本（工业数字，供对照）

- AJA 制作进行手册工期雏形（两种模板，起点/样本口径不同，勿混用）：① レイアウト/ラフ原画 2 周＋原画 4 周＋動画 2 周＋仕上 2 周＋撮影約 10 日＋リテイク 3–4 日；② レイアウト 3 周＋原画 3 周＋動画・仕上・背景・撮影・リテイク各 1 周（调研原文写作 13 周，逐项相加为 11 周，原表/口径待核——均为无缓冲示意，样本 84 カット）；編集 3–5 小时/话。另有口径：作画イン〜撮影上がり约 3 个月、一话约 2–3 个月。
- 公正取引委員会 2025-12 报告：标准 1 话约 300 cut，因反复返修可膨胀到 **600 cut 超**（持续一季）；一括委托契约常见「返修约 1 割（10%）以内不追加报酬」；V 编阶段替换需重做音响（1 话约 130 万日元、剧场约 1,000 万日元）。
- 仕上げ・彩色・検査 约占 1 话预算 10.5%（2017 成本模型，Oki 2026 引用）；日程紧张时会跳过仕上検査、放弃返修（反面教材）。
- **返修成本随发现时间指数上升（建议乘数）**：layout/原画审 1× → 动画检查 1.3–2× → 上色检查 2–3× → 摄影/ラッシュ TAKE1 3–5× → 編集/V編 10–30× → 放送后/DVD 50×+。→ 这就是本框架把 Gate C（Layout）放在最前、Gate E 打回必须指定最小重做范围的原因。

### 7.3 自动质检方法与阈值（补充 4.2；全部需在样片上校准）

| 项 | 方法 | 建议阈值/注意 |
|---|---|---|
| 规格/容器 | ffprobe/MediaInfo + schema 校验 | 帧数误差 0、时长=Σcut 帧数、分辨率/fps 精确；注意 24 vs 23.976 误报 |
| 切点/时长 | OTIO/EDL 切点 vs 场景切分（TransNetV2 等，±2 帧容差） | 叠化/渐变/同场景连续镜头易漏检 |
| 序列帧完整性 | 命名解析 + 哈希清单、α、空帧、重复帧 | 合法的 1/2/3 コマ打ち hold 不能被判成“重复帧” |
| 角色一致性（cut 内） | 人脸/角色 embedding 对设定图/首帧余弦（ArcFace/AdaFace；无脸用 DINOv2/CLIP）；pHash | 二次元用真人 ArcFace 权重常失准（夸张/侧脸/背面），需微调或换 DINOv2；DINO 相似度 <0.90–0.92 告警；pHash Hamming ≤10 同源 |
| 跨 cut 一致性 | 角色多视角参考集 gallery Top-1 + margin | 服装/时间带/表情变化会误报；新角色 100% 人审 |
| Layout 服从 | 线稿边缘对齐/叠加 IoU/Chamfer、pose 关键点 PCK、深度相关 | 如相对基准线稿 IoU 降 >10%、PCK@0.1 <0.85、深度 r <0.9 告警；相机运动需先按轨迹 warp |
| 色板/色指定 | 区域主色聚类 vs 色指定表，CIEDE2000 | 仕上前 ΔE00 ≤ 2、摄影调色后 ≤ 5；光效/滤镜/抗锯齿混色会误报 |
| 涂り漏れ | 闭合透明连通域 BFS + 面积阈值（GapFill 思路） | 高光留白/透け/小区域易误报；1080p 下连通域 ≥8–20 px 才报 |
| 闪烁/色パカ | 静止区掩码后帧间 ΔY/ΔE00、直方图差（BlazeBVD 思路） | 静止区单帧 ΔY > 3–5/255 或 ΔE00 > 3 告警；光流误差/运动模糊会污染 |
| 黑帧/冻结/频闪 | 广播级 QC 同款：black frame、freeze/duplicate frame、flash/PSE | 黑帧 ≤2 帧；计划外冻结 >3s；注意有意黑场 |
| 口型同步 | SyncNet LSE-D/LSE-C、音量包络与嘴开合相关 | 经验线 LSE-D ≤8–9、LSE-C ≥6–7；但 2026 实测其与真实偏移相关性弱——只作参考 |
| 响度/音频 | ffmpeg ebur128（ITU-R BS.1770-4） | 日本放送 ARIB TR-B32：−24 LKFS ±1、TP ≤ −1 dBTP；48 kHz/24-bit PCM |
| 字幕/文字 | OCR + 与台本 diff；行数/显示时长/安全区 | 艺术字/竖排误识，差异人工确认 |

**重要局限（Oki 2026）**：学术界没有「動画検査/仕上検査自动化」的论文与公开缺陷数据集；也不存在跨镜头颜色一致性/色指定表比对的现成实现。学习型指标对生成稿多属**无参考**，阈值必须按角色/镜头类型/模型版本条件化，并与「参考型」真源（layout、色指定表、律表、设定画）双轨。**VLM-as-judge 只能做 triage**，要 gold set 校准、盲评、随机顺序。

### 7.4 评审统计与 rubric（建议）

- **缺陷分类学（rubric）**：D1 角色（顔/髪/衣装/比率）、D2 デッサン/透视、D3 線（抜け/重なり/強弱）、D4 色（色パカ/塗り漏れ/色指定）、D5 タイミング/尺、D6 撮影/エフェクト、D7 規格/文件、D8 考査/テロップ。每项 0–3：**0 合格；1 可接受小瑕（S3，记录放行）；2 应修（S2）；3 红线（S1，阻塞下游）**。判定规则：**任一 S1 → Reject；有 S2 → Revise（逐项列出）；仅 S3/0 → Accept with notes**。
- 每条缺陷建议记录：`{cut, frame/frame_range, class, severity(S1/S2/S3), bbox, confidence, method, evidence, reviewer, timestamp, version}`，并回灌为自动检测训练/校准集。
- **评审一致性**：2 人 Cohen's κ；多人 Fleiss' κ；可缺失 Krippendorff's α。Landis–Koch 0.41–0.60 中等、0.61–0.80 实质、>0.80 几乎完美；红线判定建议 κ≥0.80，S2/S3 分级 α≥0.67。
- **抽样**：auto-flag 100% 人审；auto-pass 抽 5–10%（300 cut/话 ≈ 15 cut/话）；新角色/新模型/新 prompt 版本 100% 审；用注入缺陷（seeded）或 capture-recapture 估计漏检率（零缺陷 n 样本时 95% 上界 ≈ 3/n：n=30→10%，n=60→5%）。
- **漏检成本 ≫ 人审成本**：阈值取高召回工作点（recall 0.90–0.95），由人审过滤；自动层目标是把人审压到 flagged + 抽样（每话人工 QC ≈ 300 cut × 2–5 分钟 = 10–25 人时，自动 QC 目标压到 20–30%）。

### 7.5 规格与交换格式参考

| 类别 | 事实 |
|---|---|
| 时间线 | **OpenTimelineIO (OTIO)** JSON（`.otio/.otioz/.otiod`）；adapter 覆盖 CMX3600 EDL、FCP7 XML、FCPX XML、AAF、ALE（v0.16 后非核心 adapter 拆到 plugins）。`EditList` 可映射到 OTIO，当前未导出 |
| 分层图像 | **OpenRaster `.ora`**：ZIP；`mimetype`=`image/openraster` 必须为首个且不压缩；`stack.xml`（栈顶在前，`layer` 含 src/x/y/opacity/visibility/composite-op，可嵌套）；`data/*.png`；`Thumbnails/thumbnail.png`（≤256×256）；`mergedimage.png`。PSD/SVG 亦可 |
| 母版 | **ProRes 422 HQ** 10-bit 4:2:2（1080p24 ≈176 Mbps / 79 GB/h）；**IMF ST 2067-21 App 2E**（JPEG 2000 4:4:4）与 **SMPTE RDD 45**（IMF 内 ProRes）；Rec.709 / BT.1886、legal range |
| 画幅/DPI | 1920×1080 16:9；仕上げ 惯例留 10% 余白 → **2112×1188**；192 dpi=1920×1080；144 dpi=1440×810 |
| 帧率 | 制作 24 fps（23.976）；TV 放送 29.97i（60 field，2-3 pulldown）；动画因重复帧多常直接 29.97i 完结 |
| 声响 | 48 kHz/24-bit PCM；ARIB TR-B32：−24 LKFS ±1、TP ≤ −1 dBTP |
| 其他 | **XDTS**（Celsys 主导的 JSON 数字化律表格式，CSP 等可读）；**TDTS**（東映デジタルタイムシート `.tdts`，2018 公开）——两者不同；香盤表/リテイク表/撮入れ表/カット袋仍大量使用 |

> 本骨架当前输出：h264 mp4（crf 20, yuv420p, 24fps），未做 ProRes/IMF/OTIO/分层格式导出——`EditList`、`LayerFile.role`、`RenderPlan` 是预留的扩展点（见 06 文档 §9 与 08 文档 TODO）。
