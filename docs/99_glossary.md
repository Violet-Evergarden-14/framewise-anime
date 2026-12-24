# 99 · 术语表与参考来源

> 日文/英文原词 → 中文 → 在 SAKUGA 里对应什么。工业口径见 [01_industry_workflow.md](01_industry_workflow.md)。

## 1. 管线 ID 速查

| ID | 名称 | 类型 | 产物 |
|---|---|---|---|
| P0 | 立项与规格 | 前期 | `project.yaml` |
| P1 | 原作理解（原作読み込み） | 前期 | `analysis/source_analysis.json` |
| P2 | 改编・故事圣经・系列构成 | 前期 | `bible/story_bible.json`、`bible/series_plan.json` |
| P3 | 剧本（脚本） | 前期 | `episodes/ep01/screenplay.json` |
| P4 | 分镜（絵コンテ / cut 表） | 前期 | `episodes/ep01/storyboard.json` |
| P5 | 设定（キャラデザ・美術設定・色彩設計） | 前期 | `assets/…` |
| C1 | Layout（レイアウト） | cut | `cuts/C001/layout/…` |
| C2 | 原画＋律表（原画・タイムシート） | cut | `cuts/C001/genga/…` |
| C3 | 動画（中割・清线） | cut | `cuts/C001/douga/…` |
| C4 | 仕上（上色・分层） | cut | `cuts/C001/finish/…` |
| C5 | 背景（美術） | cut | `cuts/C001/background/…` |
| C6 | 撮影（合成） | cut | `cuts/C001/composite/…` |
| Post | 編集・全片 QC・母版 | 后期 | `edit/edit_list.json`、`episode.mp4`、`episode_qc.json` |
| Gate G0 | 立项规格 | 关口 | （`init` 前确认） |
| Gate G1 | 原作解读（`--gate source`） | 关口 | `source_analysis` |
| Gate G2 | 剧本（`--gate script`） | 关口 | P2+P3 |
| Gate A | 分镜定稿（`--gate storyboard`） | 关口 | 分镜 |
| Gate B | 设定定稿（`--gate design`） | 关口 | 设定 + 锁资产 |
| Gate C | Layout 审（`--gate layout --cut C001`） | 关口 | layout |
| Gate D | 原画审（`--gate genga --cut C001`） | 关口 | genga + 律表 |
| Gate E | Cut 成片审（`--gate cut --cut C001`） | 关口 | composite + cut.mp4 |
| Gate F | 全片审（`--gate final`） | 关口 | edit + episode.mp4 → 锁片 |

## 2. 岗位 / 角色

| 日文 | 英文 | 中文 | 职责（一句话） |
|---|---|---|---|
| 監督 | Director | 导演 | 全片创作总负责，各主要关口最终定稿 |
| 演出 | Episode Director / Unit Director | 演出（单集导演） | 单集演出设计、分镜落实、cut 成片审 |
| シリーズ構成 | Series Composition | 系列构成 | 动画化范围、分集结构、节拍与高潮位置 |
| 脚本家 | Screenwriter | 编剧 | 脚本（柱書き・ト書き・セリフ） |
| キャラクターデザイン | Character Designer | 角色设计 | 动画用设定画：三面图、表情集、色指定等 |
| 総作画監督 | Chief Animation Director | 总作画监督 | 全系列画风统一，关键镜修正 |
| 作画監督 | Animation Director | 作画监督 | 逐话/逐 cut 修正原画、审 layout |
| 原画マン | Key Animator | 原画师 | 关键姿态 + 律表（表演与时间） |
| 第二原画 | Second Key Animation | 二原 | 分担/清稿原画 |
| 動画マン | In-between Animator | 动画师（中割） | 中割、清线 |
| 動画検査 | Animation Check | 动画检查 | 检查中割/线/编号/律表一致性 |
| 色彩設計 | Color Designer | 色彩设计 | 全片色彩体系、色指定表、カラーモデル |
| 色指定 | Color Specification | 色指定 | 逐话/逐 cut 具体颜色指定 |
| 仕上げ | Finishing / Paint | 上色 | 按色指定平涂、色トレス、阴影、特效 |
| 仕上検査（セル検） | Paint Check | 上色检查 | 查色パカ、漏涂、色指定符合 |
| 美術監督 | Art Director | 美术监督 | 美术风格、美术设定/美术板、背景质量 |
| 美術設定 | Art Settings | 美术设定 | 线稿层面的世界观设计 |
| 背景 | Background Art | 背景 | 按レイアウト原图绘制背景 |
| 撮影監督 | Director of Photography (Compositing) | 摄影监督 | 合成、运镜、特效 |
| 撮影 | Compositing | 摄影/合成 | 图层合成、摄影效果 |
| 編集 | Editor | 剪辑 | 按分镜连接 cut、调尺；产出編集尺/カット順/修正台本/編集映像（編集リスト/EDL 作为 TV 动画标准成果物未证实） |
| 音響監督 | Sound Director | 音响监督 | 配音、音效、音乐、整音 |
| 制作進行 | Production Coordinator | 制作进行 | cut 进度、发注、カット袋、香盤表 |
| アニメーションプロデューサー | Animation Producer | 动画制片人 | 制作体制、预算、排期 |
| プロデューサー | Producer | 制片人 | 企划、资金、委员会 |

## 3. 流程 / 产物 / 表格

| 日文 | 中文 / 说明 | SAKUGA 对应 |
|---|---|---|
| 企画書 | 企划书（logline、角色、世界观、目标、话数×尺、视觉） | `project.yaml`（规格）+ `source_analysis`（内容）；视觉概念由 `art_bible` 美术板近似承接（无独立企画書产物） |
| イメージボード | 进入制作前的世界/氛围构想画（常为监督亲绘）——≠ 美術ボード（制作中的色彩/光影定稿板） | 概念由 `art_bible` 的风格/地点设定承接；`art_board_files` 对应美術ボード |
| 原作読み込み | 读原作、做原作研究 | P1 `source_analysis` |
| シリーズ構成案 | 系列构成方案 | `series_plan.json` |
| 脚本 | 脚本：柱書き（场景头）・ト書き（可见动作）・セリフ（台词） | `screenplay.json` |
| 絵コンテ | 分镜：cut 号、画面、内容、台词/音、秒数 | `storyboard.json`（`CutSpec`） |
| カット / カット番号 | 镜头 / cut 编号（全工程主键） | `cut_id`（`C001`…） |
| カット袋 | 每个 cut 的资料袋（表纸+设定+画+律表），按工序流转 | `episodes/ep01/cuts/C001/` 目录 |
| 香盤表 / シーン割表 / カット表 | 按场景/cut 的元数据表（场所、时间带、角色、服装、小物、尺…） | `storyboard.cuts[]` + `assets/registry.json` |
| 設定画 / 設定資料 | 设定画/设定资料 | `character_sheet.json` 等 |
| 三面図 | 三视图（正面/侧面/背面 + 水平 guide） | `CharacterSheet.turnaround[front/side/back]` |
| 表情集 | 表情集 | `CharacterSheet.expressions[]` |
| 基本動作集 / ポーズ集 | 基本动作集/姿势集 | `CharacterSheet.poses[]`（预留） |
| カラーモデル / 色指定表 / 色見本 | 色彩模型/色指定表/色样本 | `CharacterSheet.palette[]`、`art_bible.color_script[]` |
| 美術設定 / 美術ボード | 美术设定（线稿层）/美术板（含色彩光影的完成印象） | `art_bible.locations[]`、`artboard_<loc>.png` |
| レイアウト (LO) | 构图设计：画框、透视、机位、人物站位、背景原图 | `layout.json` + `layout_v*.png` |
| 原画 | 关键姿态 + 表演 + 律表 | `genga.json` + `timeline` → `timesheet.json` |
| タイムシート（律表） | 帧级时间表（1 张≈6 秒=144 格；ACTION/セリフ/セル/CAM） | `timesheet.json` |
| コマ打ち | 一张画保持几帧：1 コマ=24 张/秒、2 コマ=12 张/秒、3 コマ=8 张/秒 | `Timesheet.exposure_summary`、`genga` 的 `cadence` |
| タメ / ツメ | 慢/快（中割间距不均制造缓急） | 简化律表暂未实现（当前中割等间隔单一 cadence；M2 TODO） |
| 動画 / 中割り / クリンナップ | 中割/清线 | `douga.json`、`I…` 占位引用 |
| 動画検査（動検） | 动画检查 | `douga_qa.json` + 人工抽查 |
| 作画監督修正 / リテイク | 作监修正/返修 | `reviews.corrections` + `request_changes` |
| 仕上げ / 色トレス / 色パカ / 塗り漏れ | 上色/改线色/单帧错色闪/漏涂 | `finish.json` + `finish_qa.json` |
| 撮影 / 撮影上がり | 合成/合成成片 | `composite.json` + `cut.mp4` |
| ラッシュ（TAKE0/TAKE1/TAKE2） | 试映检查：TAKE0 演出/作监/进行看作画与节奏（不看色）；TAKE1 各部门看色与处理；TAKE2+ 确认返修 | Gate E 对应 TAKE1 性质（含色与节奏） |
| 編集 / 本編集 / V編 | 剪辑 / 本編集（离线主剪辑：按分镜连接 cut、调尺）/ V編（在线编辑：字幕・テロップ・考査；V 编后尺不可改） | `assembly`（EditList + episode.mp4）、Gate F |
| 糊代 | 絵コンテ 预多写的余量（60–90 秒），剪辑时削 | 分镜总尺可略超目标，但本框架模型强制总帧数=目标 |
| 音響（アフレコ・効果・音楽・整音） | 配音/音效/音乐/混音 | 本轮不包含；`dialogue[]` 留接口 |
| オープニング/エンディング（OP/ED） | 片头/片尾 | 未单独建模（可作普通 cuts） |

## 4. 镜头运动与摄影记号

| 记号 | 含义 | SAKUGA |
|---|---|---|
| LOCKED / 固定 | 静止镜头 | `camera_move="LOCKED"`；`camera_keys` 恒定 |
| PAN | 水平摇镜 | `PAN`（zoom 1.06，x ±3% 画宽） |
| TILT | 垂直摇镜 | `TILT` |
| T.U. (Track Up) | 推近（放大） | `TU`（1.00→1.10） |
| T.B. (Track Back) | 拉远 | `TB`（1.10→1.00） |
| FOLLOW / TRACK | 跟随移动 | `FOLLOW`/`TRACK`（同 PAN 方向） |
| O.L. (Overlap) | 叠化/重合 | 数据可写；渲染未实现 |
| F.I. / F.O. | 淡入/淡出 | `transition_in/out = fade_in/fade_out`（黑场渐入渐出） |
| 透過光 / 色トレス / 実光 / フィルター | 摄影特效/线色/实光/滤镜 | 预留（`RenderPlan.effects`）；`passthrough` 未实现 |
| 兼用カット / BANK | 兼用镜头/素材库 | `CutSpec.reuse_of`（背景复用已实现；整 cut 预留在数据层） |
| 止め絵 | 静止画（长时间 hold） | 律表单 key 长 hold |
| 原撮 | 按律表把原画/动画临时拍成 animatic（用于アフレコ/节奏确认） | 未实现（M2 TODO：用 layout/genga + 律表 把静帧按 hold 合成低清预览） |
| 原トレ | 動画番号里对原画等价帧加 ○ | `DougaDrawing.source="genga"` |
| クリンナップ | 原画→成片线的清书 | C3 動画阶段（清线部分） |
| 動仕 | 動画与仕上一并外包（跳过動画检查，风险高） | —（工业概念） |
| 撮入れ表 | 摄影交付日程表（哪个 cut 何时进摄影） | 调度层面（未单独建模） |
| 撮打ち | 摄影打合（演出/摄影监督/设定制作/制作进行） | `camera_keys`/`camera_notes` |
| 密着マルチ | 多层同面移动（近快远慢制造纵深） | 视差分层（far/mid/fg + parallax） |
| S.L. | 滑移（背景或层平移） | `PAN`/`TRACK`（近似） |
| 口パク | 口型（閉じ口・中口・開き口 等） | 未实现（M2：嘴型集/口型轨；当前仅有 `dialogue{kind, on_screen}` 帧级时间轴 + `dialogue_timing.json`） |
| ゲージ | 原画上标 spacing 的尺状标记 | 律表 hold/中割间距 |
| BOOK | 从背景切出的前景层（BOOK①、②） | `background.layers[].name="fg"` |
| 色トレス | 改主線颜色（线色） | `PaletteColor.slot="line"`、`CharacterSheet.line_color` |
| ウラスリ / ヌキ | 原画背面涂影 / 空白指示（传统用纸记号） | 工业概念；数字流程由色指定/图层表达 |

## 5. AI / 工程术语

| 术语 | 说明 |
|---|---|
| Provider | 模型能力抽象：`llm_json` / `generate_image` / `inspect`（`providers/base.py`） |
| Stage / 阶段 | 产出某类 artifact 的步骤（`stages_episode.py` / `stages_cut.py`） |
| Artifact / 产物 | 带 schema 的 JSON + 文件（`models.py`） |
| Gate / 关口 | 人工评审节点（`review` 命令） |
| `request_changes` / 打回 | 状态机事件：目标阶段 `rework` + 下游失效（`target_stage` 指定范围） |
| Provenance | 产物溯源（generator/provider/created_at/attempt） |
| Ledger / 账本 | `logs/ledger.jsonl`：每次 llm/image/vision/render 调用的用量与成本 |
| `AutoQAReport` | 自动质检报告（code 或 vision），`checks[]` + `passed` |
| `checked_image` | 生成 → 视觉预检 → 失败重试（seed 递增，最多 `max_image_attempts_per_asset`） |
| MockProvider | 离线占位 provider（内置 demo 场景 + Pillow 占位图 + 伪预检） |
| VLM / VLM-as-judge | 视觉语言模型评审；仅作 triage，需 gold set 校准 |
| LoRA / ControlNet / IP-Adapter / reference | 角色一致性/可控生成的技术手段（真实部署可选） |
| AniDoc / AniDepth / ToonCrafter | 学习型动画中割/上色方法（可作 C3 候选实现） |
| OTIO (OpenTimelineIO) | 时间线交换 JSON（`EditList` 可映射；未导出） |
| OpenRaster (.ora) / PSD | 分层图像格式（`LayerFile` 预留 line/color/shadow 分层） |
| ProRes 422 HQ / IMF / Rec.709 | 交付母版标准；本骨架输出 h264 mp4 |
| ARIB TR-B32 | 日本广播响度（−24 LKFS ±1，TP ≤ −1 dBTP）；声音阶段接入时用 |
| C2PA / AI 生成标识 | 内容凭证与合规标识（未内建，上线前按地区补齐） |
| FPY / 首轮通过率 | First-pass yield；本框架 `report.gates.first_pass_rate` |
| Cohen's κ / Krippendorff's α | 评审一致性统计（>0.80 近乎完美；α≥0.80 可靠） |
| Gold set | 校准/回归用的小规模标注样本集（建议 20–50 cut） |

## 6. 常见缩写

| 缩写 | 全称 / 含义 |
|---|---|
| LO | Layout（レイアウト） |
| G / D | 原画（Genga）/ 動画（Douga） |
| BG | Background（背景） |
| CU / MCU / MS / MLS / WS / EWS / ECU | 景别：特写/中特写/中景/中远景/全景/大远景/大特写 |
| OTS / POV / INSERT | 过肩镜头/主观镜头/插入镜头 |
| TU / TB | Track Up / Track Back（推/拉） |
| PAN / TILT | 水平/垂直摇镜 |
| F.I. / F.O. | Fade In / Fade Out |
| O.L. | Overlap（叠化重合） |
| SE | Sound Effect（效果音） |
| M / N / OFF | モノローグ（心声）/ ナレーション（旁白）/ 画外音 |
| TV / OVA / 剧场 | 电视动画 / OVA / 剧场版 |
| 1クール | 一季（12–13 集） |
| A/B パート | 一集分前后两段（各约 10–12 分钟） |
| 律表 | タイムシート（exposure sheet / x-sheet）的中文常称 |
| CAS | Content-Addressed Storage（内容寻址存储） |
| HITL | Human-in-the-loop（人在环） |
| IR | Intermediate Representation（结构化中间表示） |

## 7. 参考来源汇总

**工业流程 / 原作与设定 / 表格**

- Oki, T. (2026) *Engineering the Japanese Anime Production Pipeline: A Survey of Tools, Data Formats, Timesheets, Production Management, and Open Problems* — Zenodo, DOI 10.5281/zenodo.22507063 — https://zenodo.org/records/22507063
- 日本アニメーター・演出協会（AJA）『TVアニメシリーズ制作における制作進行のマニュアル』 https://aja.gr.jp/
- 文化庁 アニメーション制作者・制作会社向け研修会資料（発注・納品・契約） https://www.bunka.go.jp/
- 文化庁メディア芸術カレンダー アニメーション用語解説 https://macc.bunka.go.jp/
- 経済産業省「アニメーション制作工程」 https://www.meti.go.jp/
- 公正取引委員会「アニメーション産業の取引実態に関する調査報告書」(2025-12) https://www.jftc.go.jp/
- Wikipedia（ja）「アニメ制作工程」「絵コンテ」「シリーズ構成」「キャラクターデザイン」「美術監督」「色彩設定」「ネーム (漫画)」「脚本」「コマ打ち」
- JAniCA「24k_stopwatch」 https://janica.jp/products/24k_stopwatch/motivation.html
- 日本アニメーション学会誌 2015 Vol.17 No.1 https://www.jstage.jst.go.jp/article/jjas/17/1/17_25/_pdf/-char/en
- 玄光社『アニメーションの色彩設計【基礎編】』 https://genkosha.pictures/movie/19100328493
- MANTANWEB 赤尾でこ インタビュー https://mantan-web.jp/article/20250816dog00m200012000c.html
- TVアニメ『ノケモノたちの夜』星野真×山下憲一 対談 https://nokemono-anime.com/special/taidan_2/
- ViVi『攻殻機動隊 THE GHOST IN THE SHELL』半田修平インタビュー https://www.vivi.tv/post490765/
- 映画『小林さんちのメイドラゴン』スタッフトーク https://maidragon.jp/movie/special/20250724_butaiaisatsu/
- MANTANWEB『さよならララ』美術監督 藤野真里インタビュー https://mantan-web.jp/article/20260918dog00m200108000a.html
- 静岡市美術館 スタジオジブリ・レイアウト展 https://shizubi.jp/blog/1521/
- スタジオジブリ『ゲド戦記』制作日誌（動画・動画検査） https://www.ghibli.jp/ged_01/30special/000595.html

**AI 辅助管线 / 一致性 / 中割 / 架构**

- AiTeller「AIアニメの現在地まとめ【2026】」 https://aiteller.jp/blog/ai-anime-hub
- IMG.LY GenAI Benchmarks: Character consistency https://img.ly/ai-benchmarks/findings/consistency/
- AniDoc: Animation Creation Made Easier (arXiv 2412.14173) https://arxiv.org/html/2412.14173v2
- AniDepth: Anime In-between Diffusion using Depth-guided Warped Line-art (SIGGRAPH 2025 Talks) https://dl.acm.org/doi/10.1145/3721239.3734091
- Workflow-friendly Anime In-betweening Using Video Generation Models (SIGGRAPH 2026 Talks) https://dl.acm.org/doi/10.1145/3799818.3812070
- Generative AI for Cel-Animation: A Survey (arXiv 2501.06250) https://arxiv.org/html/2501.06250v2
- Manga2Animate: An Agentic Framework for Faithful Manga Animation (arXiv 2610.26851) https://arxiv.org/html/2610.26851v1
- AniME: Adaptive Multi-Agent Planning for Long Animation Generation (arXiv 2508.18781) https://arxiv.org/abs/2508.18781
- DACoN: DINO for Anime Paint Bucket Colorization (ICCV 2025) https://openaccess.thecvf.com/content/ICCV2025/papers/Nagata_DACoN_DINO_for_Anime_Paint_Bucket_Colorization_with_Any_Number_ICCV_2025_paper.pdf
- 腾讯云 AI 漫剧全流程技术解析（重试/降级/成本工程样本） https://cloud.tencent.com.cn/developer/article/2721251
- Temporal + LangGraph + Google ADK Durable HITL Agents demo https://github.com/temporal-community/temporal-ai-hitl-adk-langgraph
- OpenTimelineIO https://opentimelineio.readthedocs.io/
- OpenRaster File Layout Specification https://openraster.org/baseline/file-layout-spec.html
- sg-comfyui + Flow Production Tracking（溯源字段） https://digitalproduction.com/2026/11/12/comfyui-meets-shotgrid-now-keep-the-receipts/
- GPT-6.3 Astra — Amazon Bedrock model card https://docs.aws.amazon.com/bedrock/latest/userguide/model-card-openai-gpt-6-3-astra.html
- GPT Image 2.6 pricing — ofox.ai https://ofox.ai/blog/gpt-image-2-6-api-pricing/

**QA / 指标 / 标准**

- VBench: Comprehensive Benchmark Suite for Video Generative Models (CVPR 2024) https://arxiv.org/pdf/2311.17982v1
- BlazeBVD: Blind Video Deflickering (ECCV 2024) https://arxiv.org/html/2403.06243v1
- GapFill: Filling Gaps in Anime Colorization (CHI 2026) https://dl.acm.org/doi/10.1145/3772318.3790968
- iCartoonFace: Cartoon Face Recognition Benchmark (ACM MM 2020)
- Koo & Li (2016) Computing Inter-Rater Reliability https://pmc.ncbi.nlm.nih.gov/articles/PMC3402032/
- Apple ProRes White Paper / SMPTE ST 2067-21 (IMF App 2E) / SMPTE RDD 45 (IMF ProRes)
- ARIB TR-B32 デジタルテレビ放送番組におけるラウドネス運用規定 https://www.arib.or.jp/kikaku/kikaku_hoso/desc/tr-b32.html
- 文化庁 アニメ人材育成レポート（作画チェック観点） https://www.bunka.go.jp/animepf/assets/files/report.pdf
- TransNetV2（shot boundary detection） https://pypi.org/pypi/transnetv2-pytorch/json

> 说明：以上来源为 2026-12 调研整理；互联网资料与价格会变化，落地前请以官方最新信息核对。
