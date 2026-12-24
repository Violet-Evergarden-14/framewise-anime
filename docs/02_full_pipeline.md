# 02 · SAKUGA 全流程：从原作到成片

> 本文是整套框架的“主文档”：把一集动画从立项到母版的**每一个阶段、输入、输出、由谁做、过什么关口、失败怎么回退**串成一条线。
> 阶段 ID（`P0–P5` / `C1–C6` / `Post`）在代码、产物路径、CLI、状态机里通用。字段细节见 [04_data_contracts.md](04_data_contracts.md)，关口清单见 [05_gates_and_qa.md](05_gates_and_qa.md)，工业化对照见 [01_industry_workflow.md](01_industry_workflow.md)。

## 0. 定位：混合架构

**一句话**：图像模型/LLM 负责出稿（原作解读、改编、分镜、设定、Layout、关键原画、背景…），**确定性代码**负责时间轴（律表展开）、上色/合成/运镜/编码/校验，**人**在关口做作画监督式的精确判定（通过、打回、局部修正指示）。

```
                 ┌───────────────────────────── 前期（剧集级）─────────────────────────────┐
 原作素材 ──▶ P0 规格 ──▶ P1 原作解读 ─G1─▶ P2 改编/故事圣经/系列构成 ─▶ P3 剧本 ─G2─▶ P4 分镜 ─Gate A─┐
                                                                    └─▶ P5 设定 ─Gate B──────────────┤
                                                                                                     ▼
                 ┌──────────────────────── 单 cut 流水线（每个 cut 独立状态机）────────────────────────────┐
                 │ C1 Layout ─Gate C─▶ C2 原画 + 律表 ─Gate D─▶ C3 動画（中割/清线）─▶ C4 仕上（上色/分层）─┐  │
                 │        └────────────▶ C5 背景（Gate C 后即可并行）──────────────────────────────┐       │  │
                 │                                                                                ▼       ▼  │
                 │                                                                              C6 撮影（合成）─Gate E─▶ cut 通过
                 └──────────────────────────────────────────────────────────────────────────────────────────┘
                                                                                                     ▼
                 ┌──────────────────────────── 后期（剧集级）──────────────────────────────────────────────┐
                 │                                         編集/拼接（EditList）→ 全片 QC → 母版 episode.mp4 ─Gate F─▶ 交付
                 └──────────────────────────────────────────────────────────────────────────────────────────┘
```

- **两条链**：剧集级（P0–P5、Post）与 cut 级（C1–C6）。Gate A 与 Gate B 都通过后，引擎按分镜 cut 表实例化每个 cut 的状态。
- **并行**：Gate G2 后 `storyboard` 与 `design` 都可运行；Gate C 后 `genga` 与 `background` 都可运行；`douga → finish` 与 `background` 可并行；`composite` 等 `finish` 与 `background` 都完成。当前引擎**串行调度**（确定性、便于测试），依赖关系已经建模，可替换为并行调度器（见 06 文档 §9）。
- **产物**：每个阶段写出带 schema 的 JSON + 图像/视频文件，均位于项目目录（结构见 04 文档 §7）。
- **状态**：`state/state.json` 记录每个阶段 `pending/running/done/rework/skipped`、每个关口 `none/awaiting_review/approved/changes_requested`、`attempts`/`reworks`；每次 `sakuga review` 追加评审记录。

**工业流程 → SAKUGA 阶段对照**

| 工业环节 | SAKUGA | 产物 | 自动化 | 人 |
|---|---|---|---|---|
| 企画・规格 | P0 规格 | `project.yaml` | 模板 | 制片/导演定稿 |
| 原作読み込み・企画書・シリーズ構成案 | P1 原作解读 / P2 改编与系列构成 | `source_analysis.json`、`story_bible.json`、`series_plan.json` | LLM 出稿 | Gate G1/G2 |
| 脚本 | P3 剧本 | `screenplay.json` | LLM 出稿 | Gate G2 |
| 絵コンテ | P4 分镜 | `storyboard.json` | LLM 出稿 | Gate A（演出/导演） |
| キャラクターデザイン / 美術設定 / 色彩設計 | P5 设定 | `character_sheet.json`、`art_bible.json`、`registry.json`、三面图/表情集/美术板 | LLM＋图像模型 | Gate B |
| レイアウト | C1 Layout | `layout.json` + `layout_v*.png` | LLM 规划＋图像模型 | Gate C（作监/演出） |
| 原画＋タイムシート | C2 原画＋律表 | `genga.json` + `G*.png` + `timesheet.json` | LLM 提议关键姿态＋律表由代码生成 | Gate D（作监） |
| 動画（中割・清线）＋動画検査 | C3 動画 | `douga.json` + 中割图 | 代码/插值为主，失败回退 | 抽查 |
| 仕上げ（彩色） | C4 仕上 | `finish.json` + 分层/彩色图 | 代码/模型 | 自动 QA＋抽查 |
| 背景 | C5 背景 | `background.json` + far/mid/fg | 图像模型 | 自动预检 |
| 撮影（コンポジット） | C6 撮影 | `composite.json` + `cut.mp4` | 确定性渲染（Pillow/ffmpeg） | Gate E（演出/作监） |
| 編集・V編 | Post 編集 | `edit_list.json` + `episode.mp4` + `episode_qc.json` | 代码（ffmpeg） | Gate F（导演/制片） |
| 音響（アフレコ/効果/音楽） | **本轮不含**；留 `dialogue[]` 时间轴接口 | — | — | — |

---

## 阶段 0（P0）· 立项与规格

**工业对应**：企画書・规格确认。

**输入**：标题、类型（original / novel_adaptation / manga_adaptation / game_adaptation / other）、logline、目标受众、目标时长、集数、档位（limited/standard/full）、分辨率/帧率、预算参数、风格参考。

**产出**：`project.yaml`（`ProjectSpec`）：`format{fps,width,height,aspect,animation_tier,target_runtime_sec,episode_count}`、`budget{max_image_attempts_per_asset,max_rework_rounds_per_gate,max_douga_interp_retries}`、`target_audience`、`style_refs[]`。

**命令**：

```powershell
sakuga init D:\Projects\my-anime --title "标题" --kind original --runtime 60 --tier limited --width 1920 --height 1080 --fps 24 --audience "全年龄"
```

**Gate G0（立项规格）**：时长/帧率/分辨率/档位/目标受众/原作清单/预算参数明确。人定，不是状态机里的评审（规格提交前确认）。

**要点**

- `animation_tier` 影响默认节奏与表现目标：`limited`（有限动画，默认 3 コマ打ち）→ `standard` → `full`（作画重视）。demo 为 limited。
- `target_runtime_sec` 是整条管线时长的硬约束：`run_storyboard` 写盘前强制校验 `total_duration_frames == round(target_runtime_sec × fps)`（不等则抛错回滚，不进入 Gate A）；`assembly` 的 QC 再校验成片帧数相对目标（`episode_duration_matches_target`）与 ffprobe 回读。
- 规格一旦进入 P1，后续改成大改要走相应关口打回；小调整可改 `project.yaml`（例如只改预算）。

---

## 阶段 1（P1）· 原作理解（原作読み込み）

**目标**：把原作（小说/漫画/剧本/笔记/原创）读成一份**可回查的事实底座**。详细方法见 [03_source_and_design.md](03_source_and_design.md) §1–2。

**输入**：`sources/` 中登记的原作素材（`sources/index.json`，含 sha256）。

**产出**：`analysis/source_analysis.json`（`SourceAnalysis`）：logline、synopsis、chapter_index、characters（外貌/性格/说话方式/关系/名台词/视觉线索/evidence）、world（locations/terminology/rules）、themes/motifs、timeline、iconic_scenes（must_keep/should_keep/optional）、canon_constraints（hard/soft）、adaptation_risks、open_questions。

**谁做**：LLM（`prompts/source_analysis.md`）出稿；编剧/导演在 Gate G1 补全与确认；漫画/图片素材由 VLM/OCR 预处理后喂入（真实部署）。

**Gate G1（`source`）**：证据可回查；名场面/不可改约束与原文对应；风险与待确认问题已列；无凭空设定。打回 → P1 重跑（下游全部重置、cuts 清空；重做次数记 `episode.reworks['source']`；剧集级产物无 version 字段，文件原地更新）。

**素材提取现状**：`intake` 接受 txt/md/docx/pdf/png 等；离线 `extract_text` 支持 `.txt/.md/.docx`（docx 读 `word/document.xml`）；`.pdf/图片` 目前只登记、不自动读图 → preview 标为 `[binary source ... 需页级 OCR/VLM 预处理]`；文本预览上限 12000 字符并显式标注截断。漫画/PDF 的页级读取契约是 M1 优先 TODO（见 08）。

**命令**：`sakuga run <p>`（跑 P1 后停在 Gate G1）→ `sakuga review <p> --gate source --decision approve --by ...`（或 `request-changes`）。

---

## 阶段 2（P2）· 改编与系列构成（シリーズ構成）

**目标**：定下“怎么改”和“每集讲什么”，并沉淀为故事圣经。

**输入**：`source_analysis.json` + `project.yaml`。

**产出**：
- `bible/story_bible.json`：`adaptation_policy{faithfulness, tone, target_audience, must_keep[], may_change[], forbidden[], adaptation_notes}`、`characters[CharacterBibleEntry]`（含 `must_match_features[]`——角色一致性的源头）、`world`、`themes/motifs`、`continuity_rules[]`、`style_guide`、`do_not_change[]`。
- `bible/series_plan.json`：`total_episodes`、`arc_summary`、`episodes[{episode_id, title, logline, source_refs[], target_duration_sec, beats[], characters[], cliffhanger}]`。

**谁做**：LLM（`prompts/adaptation.md`）出稿；导演/编剧/制片在 Gate G2 一起确认（也可视为脚本会议）。

**Gate G2（`script`，覆盖 P2+P3）**：改编方针与 must_keep/forbidden 明确；节拍能支撑目标时长；关键台词保留；心理/旁白已转为可见动作或少量モノローグ；无 OOC/违反 do_not_change。打回可选 `--target-stage adaptation`（返回 P2）或默认 `screenplay`（只重写剧本）。

---

## 阶段 3（P3）· 剧本（脚本）

**输入**：`source_analysis.json`、`story_bible.json`、`series_plan.json`、`project.yaml`。

**产出**：`episodes/ep01/screenplay.json`：`scenes[{scene_id, slug, int_ext, location_id, time_of_day, summary, source_refs[], est_duration_sec, beats[]}]`；`Beat{beat_id, type(action|dialogue|monologue|narration|sfx|transition), description, character_id, line, emotion, est_duration_sec}`。

**谁做**：LLM（`prompts/screenplay.md`），遵循日本脚本惯例：柱書き → ト書き（只写可见动作，不写心理）→ セリフ；心声/旁白/音效/转场分型；原作名台词保留原文。

**过关**：Gate G2 的一部分（与 P2 一起在 `script` 关口评审）。通过后 `storyboard` 与 `design` 同时可运行。

**时长**：各 beat 的 `est_duration_sec` 合计应接近 `target_runtime_sec`（±15% 可接受，分镜阶段再调）。

---

## 阶段 4（P4）· 分镜（絵コンテ）→ 施工图

**目标**：把剧本拆成 **cut 表**——全片主键与唯一施工图（后续设定/律表/原画/摄影/剪辑都引用 cut_id）。

**输入**：`screenplay.json`、`story_bible.json`、`project.yaml`。

**产出**：`episodes/ep01/storyboard.json`（`Storyboard`，`cuts[]: CutSpec`）：

| 字段 | 说明 |
|---|---|
| `cut_id` / `order` / `scene_id` | 主键（`C001`…）、顺序、场次 |
| `duration_frames` | 整数帧（24fps）；所有 cut 之和 = `target_runtime_sec × fps` |
| `shot_size` / `camera_angle` / `camera_move` / `camera_notes` | 景别、机位、运镜（TU/TB/PAN/TILT/…）、幅度说明 |
| `action` | 画面可见动作（演出内容） |
| `characters[]{character_id, expression, action, note}` | 出场角色、表情、动作（**表情要具体**：“不甘”而非“难过”） |
| `background_location_id` / `time_of_day` / `props[]` | 场景、时间带、道具 |
| `dialogue[]{character_id, line, emotion, timing_hint, kind, on_screen}` | 台词与情绪、时间提示（如 `2.5s–4.0s`）；`kind ∈ dialogue/monologue/narration/sfx`，`on_screen=false` 表示画外音 |
| `atmosphere` | 镜头整体氛围（如 `夏日午后 · 安静 · 怀旧`）；写进 Layout / 原画 / 背景 / 仕上的提示词与元数据 |
| `sfx[]` / `sfx_cues[]{name, start_frame, end_frame, note}` | 音效名称列表 + **帧级效果音区间**（如 蝉鸣 0–96f、远处汽笛 84–112f） |
| `bgm_cues[]{cue_id, name, mood, start_frame, end_frame, intensity, note}` | 帧级音乐线索；**同一 `cue_id` 跨 cut 表示同一段连续音乐**；`mood` 进入提示词与逐帧信息 |
| `transition_in` / `transition_out` | 转场（cut/dissolve/wipe/fade_in/fade_out/…） |
| `layout_notes` / `performance_notes` | 构图/站位要点；演出メモ（`3 コマ打ち`/`2 コマ打ち`/`一拍二`、节奏） |
| `reuse_of` | 兼用カット（复用已有 cut） |
| `source_refs[]` / `notes` | 对应原作/脚本的引用 |

外加 `continuity_notes[]`（轴线、视线、道具/服装连续性、光源方向、转场匹配）。

**谁做**：LLM（`prompts/storyboard.md`）出稿，演出/导演在 Gate A 定稿。

**Gate A（`storyboard`）**：cut 编号连续唯一；时长之和等于目标（`run_storyboard` 已强校验）；每 cut 字段齐全（含氛围 atmosphere、BGM / SE 帧线索已标注）；轴线/连续性写明；兼用 `reuse_of` 必须指向更早的 cut（模型校验）；コマ打ち倾向写明。打回 → 分镜重跑（`storyboard.json` 原地更新，重做次数记 `episode.reworks['storyboard']`），cuts 清空，待重新通过后再实例化。

**在线编辑窗口（Web 工作台）**：Web 工作台把 P1–P5 组织成工作顺序的第 1–4 步（读原作 → 定改编、写剧本 → 画分镜 → 定设定）。分镜在 Gate A 通过前（待审，或打回 / 重新打开后的 `rework + changes_requested` 状态）可在「画分镜」一步或作画工作台逐 cut 在线修改时长、景别、机位、运镜、动作、台词、氛围、SE / BGM 帧区间等白名单字段；保存即按同一套模型校验（总帧数必须等于目标帧数）。打回状态下改完点「完成修订 · 提交复审」回到待审，不重跑、不覆盖；Gate A 通过后立即锁定，再改需走打回 / 重新打开。设定（角色设定 / 美术设定）在 Gate B 通过前有同样的编辑窗口。两种编辑也都可以让工作台的 AI 助手（对话端口）代做：改分镜 / 设定先给出「修改方案」由人点应用，修图（单张原画、Layout、背景、仕上、合成、设定图）则按说明重画并保留改前 / 改后文件。规则、护栏与 API 见 [`09_web_tool.md`](09_web_tool.md) §5–§6。

**规模目安**：TV 平均 3–4 秒/cut（250–400 cut/集）；1 分钟样片约 15 cut（2–4 秒/cut）；demo 3 cut（4s/3s/5s = 288 帧）。

---

## 阶段 5（P5）· 设定（キャラクターデザイン・美術設定・色彩設計）

**目标**：产出锁定的**设定圣经资产**——角色设定、美术设定、色彩设计，以及资产登记表。详细方法见 [03_source_and_design.md](03_source_and_design.md) §6–7。

**输入**：`source_analysis.json`、`story_bible.json`、`project.yaml`（与 `storyboard.json` 可并行；角色/场景清单来自故事圣经）。

**产出**：
- `assets/characters/<character_id>/sheet.json`（`CharacterSheet`）：proportions、features、palette（hex 色指定）、line_color、consistency_anchors、avoid、prompt_positive/negative + `turnaround[]`（front/side/back）+ `expressions[]`（平静/微笑/惊讶）。图像：`v{n}_front.png` 等。
- `assets/art/art_bible.json`（`ArtBible`）：style_guide、color_script、locations（调色板/美术板 `artboard_<loc>.png`）、notes。
- `assets/registry.json`（`AssetRegistry`）：character / location / style 资产，版本、文件、prompt、refs、状态。

**谁做**：LLM（`prompts/character_design.md`、`prompts/art_bible.md`）出设定方案；图像模型出三面图/表情集/美术板；导演/角色设计（总作监）/美术监督/色彩设计在 Gate B 定稿。

**Gate B（`design`）**：三面图+表情集+色指定齐全；must_match_features → consistency_anchors 对应；avoid 明确；美术设定与故事圣经一致；资产登记完整。通过时引擎 `lock_assets()` 把 registry 全部置 `locked`；Gate A 与 Gate B 都通过 → 实例化 cuts。

---

## 单 cut 流水线（C1–C6）

每个 cut 有独立状态：`stages{layout, genga, background, douga, finish, composite}` × `gates{layout, genga, cut}`。依赖与打回规则见下及 [06_architecture.md](06_architecture.md) §4.2。

### C1 · Layout（レイアウト）

| 项 | 内容 |
|---|---|
| 目的 | 在“便宜”的阶段把构图、机位、透视、人物站位/比例、背景关系定死 |
| 输入 | `storyboard` 的该 cut、`character_sheet`×N（refs 传给生成与视觉预检）、`story_bible`（style_guide / continuity_rules） |
| 产出 | `episodes/ep01/cuts/C001/layout/layout.json`（`LayoutArtifact`：camera、subjects、background_notes、prompt、refs）+ `layout_v{n}.png` + `layout_v{n}.json` + `layout_qa.json` |
| AI 方法 | LLM（`prompts/layout.md`）产出 `LayoutPlan`（camera/subjects/render_subjects/background_notes/prompt；提示词与 meta 带上 `cut.atmosphere` 氛围）→ 图像模型生成レイアウト线稿 → 视觉预检 |
| 人 | **Gate C**（作画監督/演出）：景别/机位/透视/视平线与分镜一致；站位/大小/朝向符合 `layout_notes` 与设定比例；无 off-model |
| 自动预检 | `layout_follows_storyboard_camera_and_composition`、`perspective_and_horizon_consistent`、`character_scale_and_placement_reasonable` |
| 打回 | `layout` 重做 C1（v+1）；genga/background/douga/finish/composite 全部重置 pending；`gates.genga/cut = none` |
| 备注 | 运镜 TU/TB/PAN/TILT 需要画幅外扩余量（写进 `background_notes`，C6 用 camera_keys 实现） |

### C2 · 原画（原画）＋ 律表（タイムシート）

| 项 | 内容 |
|---|---|
| 目的 | 关键姿态（表演节点）＋ 帧精确时间表 |
| 输入 | 已通过的 layout、该 cut、character sheets、story_bible |
| 产出 | `genga/genga.json`（`GengaArtifact`：drawings G1…Gn、layout_version、prompt、refs、review_feedback）、`genga/timesheet.json`（`Timesheet`）、`genga/v{n}_G{i}.png`、`genga_qa.json` |
| AI 方法 | LLM（`prompts/genga.md`）→ `cadence`（1–4 帧コマ打ち）＋ `key_poses[{at_sec, pose, expression, notes}]`＋prompt；帧号 = `round(at_sec × fps)`（规范化：首帧 0、去重、排序、范围 `[0, duration)`）→ 每个关键帧由图像模型生成原画线稿 → 视觉预检 |
| **律表生成（确定性代码）** | `_build_timesheet`：character 层 `A`：每个关键帧 `G{i+1}` 起 `cadence` 帧，其后到下一关键帧前放入 `I{start:03d}-{end:03d}-{j:02d}` 中割占位（每格 `cadence` 帧，最后一格吸收余数）；最后关键帧 `G{last}` 拉满至 cut 末。background 层 `BG` 一格覆盖全 cut。`dialogue[]` 由 `timing_hint`（`2.5s–4.0s`）解析为帧区间（无 hint 则估时顺序排）。`sfx_cues[]` / `bgm_cues[]` 从 CutSpec 原样带入律表。`camera_keys[]` 由 `camera_move` 生成：TU 1.0→1.1、TB 1.1→1.0、PAN zoom 1.06 x ±3% 画宽、TILT zoom 1.06 y ±2% 画高，其余静止。`exposure_summary` 汇总主体 hold。**模型级校验**：每层 cells 从 0 开始、无缝隙/无重叠、总和 = `duration_frames`；cue 区间 `[start, end)` 不越界。`timesheet.frame_context(ts, frame)` 给出任意一帧的画面编号、相机、台词、SE、BGM |
| 人 | **Gate D**（作画監督；总作监：关键镜）：关键姿态覆盖动作/情绪；律表合理（コマ打ち/关键帧/台词对位）；角色 on-model；手/脸/道具无明显崩坏；动作方向/轴线正确；局部问题给 `corrections`（`red|G2|左手抬高`），不要整张重 roll |
| 自动预检 | `follows_approved_layout`、`character_on_model`、`clean_lineart_ready_for_inbetweening`；代码 QA：关键帧数、文件存在、律表展开长度、关键帧范围/排序 |
| 打回 | `genga`：genga 重跑（v+1，律表随之重建）；douga/finish/composite 重置；background 保留。`--target-stage layout`：回溯 C1（一切重置，Gate C 重审） |
| 反馈注入 | 重跑时 `ctx.review_feedback(cut_id,"genga")` 把最近一次相关打回的 `notes+corrections` 注入 LLM payload 与 `GengaArtifact.review_feedback` |
| 工业对照 | 工业上的**第二原画**（按设定清书一原）在本框架并入 C2：genga 产出即清稿/成片线稿；作监修正以 Gate D 的 `corrections` + 重跑体现，没有独立的二原产物 |
| 律表能力边界 | 当前律表生成器为**单角色层 `A`、每 cut 单一 `cadence`、等间隔中割**；可表达 key/hold、逐帧覆盖、台词帧区间、SE / BGM 帧线索（来自分镜 `sfx_cues` / `bgm_cues`）、相机 keys。**暂不支持** タメ・ツメ、逆シート、空セル、Re、混拍、多角色层（见 06 §11、08 TODO）；SE/BGM 为数据与展示层线索，尚无声音引擎 |

### C3 · 動画（中割・清线）

| 项 | 内容 |
|---|---|
| 目的 | 把律表展开成**逐帧可用的线稿序列**：原画复用 + 原画之间补中割 |
| 输入 | `genga.json`（`refs` 含 layout 图与角色设定图，作为中割参考）、`timesheet.json` |
| 产出 | `douga/douga.json`（`DougaArtifact`：drawings[]{drawing_ref, file, source, frames[]}, interp_failures[]）+ `douga/v{n}_{ref}.png` + `douga_qa.json` |
| 方法 | 读 character 层：`G*` 直接指向原画文件（source=genga）；`I*` 占位引用逐张生成中割（mock：占位图，source=inbetween_interp；真实部署：插值/生成式中割或人工，source=inbetween_model / inbetween_human；大形变失败帧进 `interp_failures` 并回退 C2 补关键帧） |
| 自动 QA | `every_frame_has_drawing`、`all_drawing_files_readable`、`every_drawing_used`、`no_interp_failures` |
| 打回 | 由 Gate E `--target-stage douga` 触发：douga 重跑，finish/composite 重置（genga 保留） |
| 诚实边界 | 骨架的中割是占位实现；插值/失败回退协议已通过 `interp_failures` 与打回目标阶段预留（见 08_roadmap TODO） |

### C4 · 仕上（上色・彩色・分层）

| 项 | 内容 |
|---|---|
| 目的 | 把线稿变成**带色指定、可合成的彩色图层** |
| 输入 | `douga.json`、角色 `palette`/`line_color`（色彩设计）、`art_bible.style_guide`（注入生成提示与 metadata） |
| 产出 | `finish/finish.json`（`FinishArtifact`：drawings[]{drawing_ref, files[]: LayerFile{role: line|color|shadow|fx|combined, file}, palette_checked}, color_design_ref）+ `finish/v{n}_{ref}_color.png` + `finish_qa.json` |
| 方法 | 按色指定上色：mock 生成透明底 RGBA 角色占位；真实部署=分割/平涂/色トレス（线色）/阴影/高光；`LayerFile.role` 已为线/色/影/特效分层预留 |
| 自动 QA | `finish_covers_all_douga_drawings`、`all_finish_files_readable`、`palette_design_present`（warning） |
| 打回 | Gate E `--target-stage finish`：finish 重跑，composite 重置 |

### C5 · 背景（美術）

| 项 | 内容 |
|---|---|
| 目的 | 每 cut 的背景图层（可做视差），遵循美术设定与色彩设计 |
| 输入 | layout（已通过 Gate C；`layout.json` 的 `background_notes`/`version` + layout PNG 作为参考图）、`art_bible`（location 调色板/美术板；若提供 `palette_by_time` 则按 `cut.time_of_day` 做色変え）、该 cut 的 `background_location_id`/`time_of_day`、`reuse_of` |
| 产出 | `background/background.json`（`BackgroundArtifact`：location_id、time_of_day、layers[]: BgLayer{name: far|mid|fg, file, parallax}、reuse_of）+ `background/v{n}_{far,mid,fg}.png` + `background_qa.json` |
| 方法 | 三层背景：far（天空/远景，parallax 0.0）、mid（主体场景，0.25）、fg（前景，0.60）——合成时位移倍率 = 1 + parallax（1.0× / 1.25× / 1.6×）；图像模型生成 + 视觉预检（refs=layout 图+美术板）；`cut.reuse_of` 时复用来源 cut 的背景（来源缺背景时引擎会等待源 cut 的背景完成，不会静默重画）；调色板来自 `art_bible` 的 location palette 或 `palette_by_time[time_of_day]` |
| 自动预检/QA | `background_matches_art_bible`、`layer_separation_clean`；`layers_present`、`all_layer_files_exist` |
| 打回 | Gate E `--target-stage background`：background 重跑，composite 重置 |
| 依赖 | 只需要 Gate C（layout 通过）即可开始，与 genga/douga/finish 并行 |

### C6 · 撮影（合成・摄影）

| 项 | 内容 |
|---|---|
| 目的 | 把彩色角色层 + 背景层 + 运镜/转场/字幕按律表合成为 cut 成片 |
| 输入 | `timesheet.json`、`finish.json`、`background.json`、该 cut 的转场/运镜 |
| 产出 | `composite/composite.json`（`CompositeArtifact`：render_plan（fps/width/height/duration_frames/character_layer_id/camera_keys/transition_in/out/effects/subtitle_mode/output_video/frames_dir）、timesheet/finish/background 版本、output_video、qc）+ `frames/f0000.png…` + `cut.mp4` + `cut_v{n}.mp4`（版本化；output_video 指向它）+ `composite_qa.json` |
| 方法（全代码） | 先校验 finish/background 媒体文件都存在（缺失直接报错，不渲染空白帧）→ `render.render_cut`：按律表展开 character 层 → 逐帧：背景层 `far→mid→fg` 依次做 `camera_view`（zoom 放大 + 居中裁剪 + dx/dy 平移，位移倍率 1+parallax）→ 角色 RGBA 同样变换后 alpha 合成 → 台词字幕（`subtitle_mode=burn_in` 时，`dialogue` 生效帧底部居中，跳过 `kind=sfx`，多条重叠向上堆叠）→ `fade_in/out` 黑场渐入渐出（首尾 `min(12, duration//4)` 帧）→ 写 PNG → `ffmpeg … cut.mp4`（编码前先删旧 `cut.mp4`；成功后复制为 `cut_v{n}.mp4`） |
| 自动 QA | `frames_rendered`、`frame_files_written`、`cut_video_encoded`（ffmpeg 可用时为 error）、`cut_video_exists`（同）；`assembly` 只用 `composite.output_video`，编码失败会阻断 episode QC |
| 人 | **Gate E**（演出/作画監督；导演抽检）：播放观感、节奏、运镜/转场、光影统一、帧数时长、无黑帧/闪烁；打回必须指定最小重做范围 `--target-stage {layout,genga,background,douga,finish,composite}`（默认 composite） |
| 备注 | 当前转场只实现 fade_in/fade_out；`dissolve/wipe/match_cut` 仅数据预留；字幕只在 `dialogue` 区间显示 |

---

## 后期（Post）· 編集与全片 QC

**工业对应**：本編集 → V編 → 全片检查 → 纳品。

**输入**：已通过 Gate E 的全部 cut 的 `composite.json`/`cut.mp4`、`storyboard.json`。

**产出**：
- `episodes/ep01/edit/edit_list.json`（`EditList`：cuts[]{cut_id, order, source_file, duration_frames, transition}、total_duration_frames、output_video）
- `episodes/ep01/episode.mp4`（`ffmpeg concat` 重编码；无 ffmpeg 时记 warning，仍有 edit_list）
- `episodes/ep01/episode_qc.json`（`AutoQAReport`）：`cut_count_matches_storyboard`、`total_duration_matches_storyboard`、`all_cuts_approved`、`episode_video_encoded`、`episode_frame_count`（ffprobe ±1）、`episode_resolution`

**谁做**：代码（`assembly` 阶段）；导演/制片在 Gate F 看片。

**Gate F（`final`）**：跨 cut 连续性（服装/道具/光源方向/色彩）、总时长、cut 顺序/转场/字幕、交付清单。通过 → 所有 cut `locked=True`，`episode_is_complete=True`。打回 → `assembly` 重跑（cuts 保持 approved）。若在 Gate F 待审（或全片剪辑已完成后重新打开 Gate F）期间又打回 / 重新打开某个 cut，引擎会让 `assembly` 作废（`rework`）并清空 `final` 关口——修好该 cut 并通过 Gate E 后需要重新剪辑、重做全片 QC 才能再次进入 Gate F（不会用旧 `episode.mp4` 过审）。

**用 `--reopen` 修订已通过的关口**（例如 Gate F 后定位到某个 cut，或 Gate B 后修订设定）：
```powershell
# 1) 重新打开 Gate F：解锁 cuts，assembly 置 rework
sakuga review <p> --gate final --decision request-changes --reopen --by "导演" --note "C001 结尾需修"
# 2) 重新打开该 cut 的 Gate E 并指定最小重做范围
sakuga review <p> --gate cut --cut C001 --decision request-changes --reopen --target-stage finish --by "导演" --note "只重做 finish"
# 3) sakuga run <p> → 重过 Gate E → assembly → Gate F
```
（Gate B 若已通过，可 `--gate design --decision request-changes --reopen`：design 置 rework，cuts 清空并重新实例化。locked 的 cut 不能直接 reopen，需先 reopen `final`。）

**交付清单**（`sakuga validate` 校验产物 JSON 契约 + 产物引用的媒体文件存在性/合成帧数，含 `episode.mp4`）：`episode.mp4`、`storyboard.json`、`edit_list.json`、`dialogue_timing.json`、`episode_qc.json`、`assets/` 设定、`genga/timesheet.json`、`reviews/reviews.jsonl`、`logs/ledger.jsonl`、`state/state.json`。

**声音接口（本轮不做）**：台词侧已备：`CutDialogue.kind`（dialogue/monologue/narration/sfx）与 `on_screen` → `DialogueTiming`（character_id/line/start_frame/end_frame/kind/on_screen）；`assembly` 另写 `edit/dialogue_timing.json`（按 `EditList` 换算的**全集绝对帧**台词表）；`storyboard.cut.dialogue.timing_hint` → 帧区间已打通。**仍缺**：带帧时机的 SE/BGM cue、口型（口パク）轨、字幕/テロップ轨与混音——音声阶段另建时需补这些字段（M2/M3 TODO，见 08）。

---

## 角色与职责（AI 管线版）

| 角色 | 负责 | 落在哪 |
|---|---|---|
| 制片人 | 规格/预算/排期、Gate F | `project.yaml`、`budget`、`final` 关口 |
| 导演 | 原作解读确认、剧本/分镜/设定/全片定稿；抽检 Gate E | Gate G1/G2/A/B/F |
| 演出 | 分镜演出、连续性、Gate C/E | storyboard、layout/cut 评审 |
| 作画監督 / 总作画监督 | Layout/原画/成片审稿、`corrections`、局部修正、角色一致性 | Gate C/D/E、`character_sheet.consistency_anchors` |
| 角色设计 / 美术监督 / 色彩设计 | 设定定稿、色指定、美术设定 | Gate B、`character_sheet`/`art_bible` |
| 编剧 | 原作解读、改编、剧本 | P1–P3、Gate G1/G2 |
| **LLM（Astra 等）** | 原作解读、改编、剧本、分镜、设定方案、Layout/原画规划与提示词、视觉预检 | `provider.llm_json`、`inspect`、`prompts/*` |
| **图像模型** | 三面图/表情/美术板/Layout/原画/中割/上色/背景 | `provider.generate_image` |
| **确定性代码** | 律表、时间轴展开、帧合成、运镜/转场/字幕、编码、schema/QA/账本 | `timesheet.py`、`render.py`、`qa.py`… |
| 制作进行（你/运维） | intake、跑 `sakuga run`、收集评审、看报表/预算、催关口 | CLI、`report`、`state.json` |

---

## 返修与回退：一张表

| 打回点 | 命令 | 目标阶段 | 自动失效 | 需重新通过的关口 |
|---|---|---|---|---|
| G1 | `review --gate source --decision request-changes` | source_analysis | 下游全部 + cuts | G1… |
| G2 | `--gate script` | screenplay（或 `--target-stage adaptation`） | storyboard/design/assembly + cuts | G2… |
| Gate A | `--gate storyboard` | storyboard | assembly + cuts（design 保留） | Gate A |
| Gate B | `--gate design` | design | assembly + cuts（storyboard 保留） | Gate B |
| Gate C | `--gate layout --cut C001` | layout | genga/background/douga/finish/composite | Gate C |
| Gate D | `--gate genga --cut C001` | genga | douga/finish/composite（background 保留） | Gate D |
| Gate E | `--gate cut --cut C001 --target-stage X` | X（默认 composite） | X 的下游 | 若 X∈{layout,genga} 需重过 Gate C/D；之后 Gate E |

每次打回：`reworks[gate]+=1`。**cut 级阶段**重跑时 `attempts[stage]+=1`、产物 `version` 递增（`next_version` = 旧版本+1），文件名/JSON 都带版本（`layout_v{n}.png` + `layout_v{n}.json` 等，旧版保留可解析）；**角色设定与美术板**同样版本化（`sheet_v{n}.json`、`v{n}_*.png`、`artboard_*_v{n}.png`）；**剧集级前期产物**（source_analysis/story_bible/series_plan/screenplay/storyboard）无 `version` 字段、重跑原地覆盖，只有 `episode.reworks[gate]` 计数。评审 + 修正指示进入 `reviews/reviews.jsonl`（cut 关口记录 `artifact_version`），重跑时 `review_feedback` 注入 layout/genga 的 LLM payload 与 douga/finish/background 的图像 prompt（整阶段重跑，非按 drawing 局部重绘——见 06 §11）。

---

## 两种规模的差异：1 分钟样片 vs 22 分钟整集

| | 1 分钟样片（M1） | 22 分钟整集（M3） |
|---|---|---|
| cut 数 | ~15（2–4s/cut） | ~300（250–400） |
| 设定 | 1–2 角色 + 1–2 场景 | 多角色/多场景 + 服装变体；设定 200–400 点/季 |
| 调度 | 单进程串行（当前引擎即可） | cut 并行队列 + 断点续跑 + 预算护栏（替换 `Engine._step_cut`） |
| 人审 | 全量审 Gate C/D/E，测 7 个数（见 08） | 作监全量 Gate C/D、演出全量 E、导演抽检；总作监审关键镜 |
| 自动质检 | 校准阈值/漏检率 | 预检 + 相似度/闪烁/IoU 门限 + 抽样 |
| 兼用/复用 | 1 个背景复用（`reuse_of`）练手 | 背景复用/色変え；整 cut 兼用与 BANK 为 M2 TODO |
| 声音 | 留接口 | 另建音声阶段（TTS/配音/音效/BGM/口型） |
| 成本 | 推理 ¥700–1,600 | 推理 ¥1.4–3.3 万 + 人工 ¥3–15 万 |
| 主要风险 | 接受率/一致性未知 | 误差累积、人工作监瓶颈、预算、供应商 |

---

## 常见问题

**Q：为什么不让视频模型直接生成整段动画？**
A：视频模型容易线条 boil、不按指定帧数/律表走、跨镜角色漂移；本管线用「稀疏关键姿态 + 确定性合成 + 律表约束」把时间与一致性握在代码和设定手里。视频模型最多作为中割候选/特效辅助（可选）。

**Q：为什么“原画”要带律表？**
A：原画 = 关键姿态 + 表演设计 + 时间。没有律表，原画只是插画；律表把“停几帧、哪里快哪里慢”变成可执行、可验证的帧级数据。

**Q：多角色同框怎么办？**
A：分镜 `characters[]` 与 layout `subjects[]` 已支持多角色；当前合成器只有单个角色层 `A`（multi-layer 预留）。整集前把 C3/C4/C6 扩为按角色分层（A/B/C 层）。

**Q：兼用カット/背景复用？**
A：`reuse_of` 目前用于**背景复用**（C5 复用来源 cut 的图层；`Storyboard` 校验 `reuse_of` 必须指向更早的 cut；来源背景不存在时显式报错，不再静默重画）。用 AI 助手重画源 cut 的背景时会联动兼用 cut：若兼用 cut 已通过成片审 / 已锁定则拒绝（先打回该 cut）；否则把兼用 cut 标记为需要重做（`background=rework`、`composite=pending`、待审的 Gate E 降为 `changes_requested`），下次运行时自动重新拷贝新背景并重合成。整 cut 兼用（继承 layout/genga/douga/finish）与 BANK 资产未实现，列为 M2 TODO（见 06 §11 / 08）。

**Q：声音呢？**
A：本轮不做声音。台词侧已备：`dialogue.kind`（dialogue/monologue/narration/sfx）+ `on_screen` + 帧区间，`edit/dialogue_timing.json` 给出全集绝对帧台词表；但带帧时机的 SE/BGM、口型轨、字幕轨尚未建模——音声阶段需要新增这些字段/产物（M2/M3 TODO）。

**Q：离线 demo 能代表真实效果吗？**
A：不能。demo 用 mock provider 的模板 JSON 与 Pillow 占位图，只证明**流程、契约、状态机、渲染与 QA 通路**是通的；真实效果取决于接入模型的出图质量、接受率与你的设定/提示工程（见 08 路线图 M1）。

**Q：这个框架现在能直接产出一集动画吗？**
A：框架层面可以搭（这是它的目的）；工程上还差真实模型接入验证、真实中割/上色/合成后端、并行调度与人工关口工具。M0 已完成“单 cut 离线闭环”，M1 是下一道门（07/08 文档）。
