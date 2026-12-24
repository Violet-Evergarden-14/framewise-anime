# 03 · 原作理解与设定设计（从原作到「设定圣经」）

> 用户最关心的问题之一：全流程里有没有「读懂原文 / 原漫画」「人物形象设定」？——有，而且是整条管线的**地基**：
> 没有可回查的原作解读，改编就无从谈起；没有锁定的人物/美术/色彩设定，后面每一张图都会漂。
> 本文对应阶段 **P1 原作解读 → P2 改编/故事圣经 → P3 剧本 → P4 分镜 → P5 设定**，代码见 `stages_episode.py`、`prompts/source_analysis.md` 等，契约见 [04_data_contracts.md](04_data_contracts.md)。

## 0. 一图看懂信息流

```
原作素材（sources/）
  小说 .txt/.md       漫画 页图/PDF       剧本/大纲/笔记      参考图/设定
        │                     │                   │                 │
        └───────────────┬─────┴───────────────────┴─────────────────┘
                        ▼
          [P1 原作解读 source_analysis.json]
             证据引用 EvidenceRef{source_id, locator, quote}
             角色档案 / 世界 / 时间线 / 名场面 / 不可改约束 / 改编风险
                        │  ← Gate G1（导演/编剧/设定确认）
                        ▼
          [P2 改编与系列构成]
             story_bible.json  ← 改编方针、角色圣经（must_match_features）、连续性规则、风格指南
             series_plan.json  ← 集数、每集主线/节拍/原作对应
                        │
                        ▼
          [P3 剧本 screenplay.json]
                        │  ← Gate G2（剧本，--gate script；覆盖 P2+P3）
              ┌─────────┴──────────┐   （通过后 P4 与 P5 并行启动）
              ▼                    ▼
 [P4 分镜 storyboard.json]   [P5 设定 design]
   │ ← Gate A                 │ 角色设定：character_sheet（三面图/表情集/色指定/一致性锚点/固定提示词）
   │                          │ 美术设定：art_bible（风格指南/色彩脚本/场景调色板/美术板）
   │                          │ 资产登记：asset_registry（版本 · 文件 · prompt · refs）
   │                          │ ← Gate B（导演/角色设计/美术监督/色彩设计）→ 锁定资产
   └─────────┬────────────────┘
             ▼  （Gate A 与 Gate B 都通过后，引擎按分镜实例化 cuts）
          下游：C1 Layout → C2 原画 → … 全部引用锁定后的设定与 reference 图
```

**可追溯链**：`source_analysis` 的每条结论带 `EvidenceRef` → `story_bible.do_not_change` 引用 `canon_constraints` → `screenplay` 的 scene/beat 带 `source_refs` → `storyboard` 的 cut 带 `source_refs` → 产物 `provenance` 记录模型与输入。任何一环都能回答“这是从原作哪一段来的 / 谁定的”。

---

## 1. 原作素材接入（intake）

```powershell
sakuga init D:\Projects\my-anime --title "标题" --kind novel_adaptation --runtime 60
sakuga intake D:\Projects\my-anime D:\path\to\novel.txt --kind novel
sakuga intake D:\Projects\my-anime D:\path\to\manga_p01.png --kind manga
```

- 支持的类型：`novel`（小说/文本）、`manga`（漫画页/PDF）、`script`（剧本/大纲）、`notes`（设定笔记/世界观）、`reference`（参考图）、`other`。
- `intake` 把文件复制进 `sources/<source_id>__<原文件名>`，在 `sources/index.json` 登记 `source_id / kind / sha256 / bytes / notes`。
- `sources_preview`（`project.read_source_preview`）把可提取的文本拼接后放进 LLM payload：离线 `extract_text` 支持 `.txt/.md` 与 `.docx`（读 `word/document.xml`）；默认预算 **12000 字符**，超出会显式写 `[truncated: N chars omitted]`。**PDF / 漫画页图片**目前只登记、不自动读取（preview 标 `[binary source ... 需页级 OCR/VLM 预处理]`）——页级 VLM/OCR 读取契约与长文分块（map-reduce）是 **M1 TODO**（见 08）。`payload.sources_manifest` 记录每个 source 的 `text_chars`（`None` = 未提取）。
- 为什么先 intake 而不是直接喂文件：**内容寻址 + 版本可回查**；重跑 `source_analysis` 时输入 hash 可复现。

> 素材准备建议：
> - 小说：按章节切分（每章一个 `.txt` 或一个章节标记），保留原文；
> - 漫画：按页导图（建议 150–300 dpi），保留页码/阅读顺序；必要时先跑一遍 OCR/分格；
> - 原创：把大纲/设定笔记当 `notes` 或 `script` 导入，再补一个 `--kind original` 的 project。

## 2. P1 原作解读（`source_analysis.json`）

### 2.1 目标：产出“可回查的事实底座”，而不是读后感

`SourceAnalysis` 的每一项都服务于下游某个决定：

| 字段 | 服务于 | 要求 |
|---|---|---|
| `logline` / `synopsis_*` | 企划/提案、后续改编 | 1 句 / 1 段 / 长梗概 |
| `chapter_index[]` | 系列构成、分集映射、查找 | 章节/场次索引：ref_id、locator、summary、人物、关键事件 |
| `characters[]` | 角色设定、剧本、表演 | 每人：外貌、性格、说话方式、动机、弧光、关系、名台词、**视觉线索**、证据 |
| `world` | 美术设定、一致性 | 设定、规则、地点（名称/描述/时间变体/视觉线索）、术语 |
| `themes[]` / `motifs[]` | 主题表达、道具/视觉母题 | 如“时间与记忆”“风铃/车票/蝉鸣” |
| `timeline[]` | 改编顺序、时间线 | 带 source_refs |
| `iconic_scenes[]` | 不可删的名场面 | `must_keep / should_keep / optional` |
| `canon_constraints[]` | 改编红线 | `hard`（绝不可改）/ `soft`（尽量保留），带出处 |
| `adaptation_risks[]` | 风险预判 | 压缩/删改/角色崩坏风险 + 缓解 |
| `open_questions[]` | 人工决策 | 原作模糊/歧义/需拍板处 |

### 2.2 按素材类型读

**小说 / 文本**
1. 章节切分 → 逐章摘要（`chapter_index`）与时间线（`timeline`）。
2. 角色抽取：名字/称呼/关系 → `characters`；**外貌只写原文能支撑的视觉线索**（`appearance` / `visual_cues`），不足的写进 `open_questions`。
3. **心理描写 → 视觉化映射**：在地の文/心理描写旁标注“需转为动作/表情/构图/少量モノローグ”；这直接指导 P3 剧本。
4. 名台词逐字引用到 `iconic_lines` / `quote`；不可改约束（如“全片只有一句台词”）进 `canon_constraints`。
5. 长篇小说：当前骨架把 `sources_preview`（上限 12000 字符，超出显式标注截断）传给 provider；分章 map-reduce（按章提取 → 全局合并去重）与页级/章节级中间产物是 M1 TODO。

**漫画**
1. 按页/格读：**阅读顺序**（日漫从右到左、从上到下）、`コマ割り`、气泡类型（对话 / 独白 / 旁白 / 拟音）。
2. 映射表（与工业读法一致）：

| 漫画要素 | → 原作解读 / 后续 |
|---|---|
| 格（コマ） | `chapter_index` 的 ref_id（如 `p.3 panel 2`）、场景/镜头候选 |
| 气泡台词 | `iconic_lines` / dialogue 候选（角色名 + 台词）；画外/心声/旁白分别标注 |
| 表情/动作/拟音 | `visual_cues`、`appearance`；拟音 → 后续 `sfx` |
| 页数/格大小 | 节奏参考（漫画无时间，动画要赋时） |

3. 本框架的 `source_analysis` 提示词已写明漫画读法；但**离线骨架尚未接入页级 VLM/OCR 读取**（漫画页/PDF 只登记，preview 明确标注未提取）。页级读取（每页结构化摘要+引用 → 合并为最终 JSON）是 M1 第一优先 TODO。
4. 注意：**漫画里画出来的表情也要文字化**（“悲伤”与“不甘”的脸会让演出完全不同）；复杂表情列为 open_question 交原作者/导演确认。

**剧本 / 大纲 / 设定笔记**：直接提取场景、节拍、台词；世界规则从 `notes` 归纳。

**原创企划**：没有“原作”时，把梗概/设定笔记作为 source；`kind: original` 的项目同样走 P1（自我解读），保证后续有事实底座。

### 2.3 证据规则（EvidenceRef）

```json
{"source_id": "SRC-001", "locator": "paragraph 2", "quote": "她穿着浅蓝色的连衣裙，短发被风吹得微微扬起。"}
```

- `locator`：章节号、页码+格、段落号、场次号都可；只要人能据此回查。
- `quote`：原文逐字引用（短），不要改写；找不到支撑的结论必须进 `open_questions` 而不是编造。
- Gate G1 的核心检查就是：**主要角色/世界/约束/名场面能否顺着 evidence 找到原文**。

### 2.4 本框架的实现

- 阶段函数 `stages_episode.run_source_analysis(ctx)`：`ctx.llm("source_analysis", payload={project, sources_preview, source_ids, sources_manifest}, prompt=prompts/source_analysis.md)` → 校验并写 `analysis/source_analysis.json`。
- `prompts/source_analysis.md` 规定了字段、证据要求、按素材类型的读法。
- 离线 mock：内置 demo 返回手写的《风铃与旧车站》解读；其他项目返回占位结构（提醒接入真实 LLM）。
- Gate G1：`sakuga review <project> --gate source --decision approve|request-changes`；打回时 source_analysis 重跑并重置所有下游。

### 2.5 示例（demo《风铃与旧车站》节选）

```json
{
  "characters": [{
    "character_id": "CH-001", "name": "阿澈", "role": "protagonist",
    "appearance": "深蓝色齐耳短发，左眼下一颗小泪痣；浅蓝色连衣裙、白色圆领、腰间浅蓝缎带，白色帆布鞋。",
    "speech_style": "轻声、简短、留白多；全片仅一句台词。",
    "iconic_lines": ["……还在啊。"],
    "visual_cues": ["深蓝短发", "浅蓝连衣裙", "白色发夹", "旧车票", "风铃"],
    "evidence": [{"source_id": "SRC-001", "locator": "paragraph 2", "quote": "她穿着浅蓝色的连衣裙，短发被风吹得微微扬起。"}]
  }],
  "canon_constraints": [
    {"constraint_id": "CANON-01", "statement": "阿澈是深蓝短发、浅蓝连衣裙的十六岁少女。", "severity": "hard"},
    {"constraint_id": "CANON-02", "statement": "阿澈全片只有一句台词：“……还在啊。”", "severity": "hard"}
  ],
  "iconic_scenes": [
    {"scene_id": "SC-001", "name": "接住旧车票", "adaptation_priority": "must_keep"}
  ]
}
```

---

## 3. P2 改编与系列构成（`story_bible.json` ＋ `series_plan.json`）

### 3.1 改编方针（AdaptationPolicy）

| 字段 | 说明 |
|---|---|
| `faithfulness` | `faithful`（尽量贴原作）/ `balanced` / `loose`（借设定重写） |
| `tone` / `target_audience` | 基调 / 目标受众 |
| `must_keep[]` | 必须保留的名场面、台词、母题 |
| `may_change[]` | 可以改的（心理外化、顺序、合并） |
| `forbidden[]` | 禁止事项（不得新增角色、不得让某物入画…） |
| `adaptation_notes` | 改编方针说明 |

工业界的常见取舍（对应到这些字段的写法）：
- **削减/压缩**：1 集约容纳原作 60–70 页量级（周刊 3–4 话；月刊 1–2 话；浮动大）→ `may_change` 写“合并次要场景”；
- **合流/再构成**：每话选一个最高波峰、必要时调整顺序 → `may_change`；
- **前倒し/追加**：角色提前登场、追加台词（需原作确认）→ 写明限制；
- **原创展开/结局**：追上原作或未完结时 → `faithfulness=loose` + guidelines；
- **原作台词尽量保留**：可删可压、不随意换词 → `must_keep` 写名台词。

### 3.2 系列构成（SeriesPlan）

- `total_episodes`、`arc_summary`、`episodes[{episode_id, title, logline, source_refs, target_duration_sec, beats[], characters[], cliffhanger}]`。
- 每集用 `source_refs` 指明对应原作的章节/段落；`beats` 是 3–6 个节拍（开端—发展—转折—收束）；`target_duration_sec` 必须与 `project.format.target_runtime_sec` 一致。
- 短片（单集样片）同样写清节拍，避免“内容撑不满/塞太满”。

### 3.3 故事圣经（StoryBible）

| 字段 | 作用 |
|---|---|
| `characters[].must_match_features[]` | **角色一致性的源头**：3–6 条不可变视觉特征，后续写进 `CharacterSheet.consistency_anchors` 与图像 prompt |
| `world` | 设定摘要、规则、locations（供美术设定）、术语 |
| `continuity_rules[]` | 跨镜头规则：光线方向、发夹位置、道具样式、色彩 |
| `style_guide` | 画风、线条、阴影、色彩氛围、镜头语言、参考（供美术设定与所有图像提示） |
| `do_not_change[]` | 不可改约束的 id（来自 `canon_constraints(hard)`） |
| `themes` / `motifs` | 主题与视觉母题 |

Gate G2（`script`）通过后，分镜（storyboard）与设定（design）并行启动。改 `story_bible` 需在 `script` 关口打回（`--target-stage adaptation`）；Gate B 已通过后要修订设定，可 `--gate design --decision request-changes --reopen`（cuts 清空并重新实例化）。

---

## 4. P3 剧本（`screenplay.json`）

- 遵循日本动画脚本惯例：
  - **柱書き**（场景头）：`slug`（`EXT. 旧车站月台 - 盛夏午后`）、`int_ext`、`location_id`、`time_of_day`；
  - **ト書き**（`action`）：现在时，只写可见/可听的动作；心理转成动作、表情、构图、道具；
  - **セリフ**（`dialogue`）：`character_id`、`line`、`emotion`；心声 `monologue`（闭口配音）、旁白 `narration`、音效 `sfx`、转场 `transition`。
- 原作关键台词保留原文；台词/心理/旁白比例要克制（不然会变成有声书）。
- 每个 beat 给 `est_duration_sec`，场景/全集给 `est_duration_sec`，全集估计接近目标时长（±15% 内通常可由分镜调节）。
- 示例（demo）：

```json
{"scene_id": "S01", "slug": "EXT. 旧车站月台 - 盛夏午后", "location_id": "LOC-001",
 "beats": [
   {"beat_id": "B01", "type": "action", "description": "盛夏午后，旧车站月台全景。阿澈站在站台一端，仰望屋檐下的风铃。蝉鸣。", "est_duration_sec": 4.0},
   {"beat_id": "B04", "type": "dialogue", "character_id": "CH-001", "line": "……还在啊。", "emotion": "轻声、怀念", "est_duration_sec": 1.0}
 ]}
```

---

## 5. P4 分镜（`storyboard.json`）

- 从剧本 → **cut 表**：`cut_id`（`C001`…）、`duration_frames`（24fps 整数帧）、景别/机位/运镜、动作、角色与表情、背景、道具、台词（`timing_hint`）、音效、转场、`layout_notes`、`performance_notes`（コマ打ち倾向）、`source_refs`、`reuse_of`。
- 时长估算目安：
  - TV 平均 3–4 秒/cut（250–400 cut/集）；短片同样建议 2–6 秒/cut；**总帧数必须等于 `target_runtime_sec × fps`**。
  - 对白、动作、留白分别给足时间；一句台词的时长可按字数/语速估，再用 `timing_hint`（如 `2.5s–4.0s`）落到律表。
- 运镜与演出字段会被下游直接消费：`camera_move` → 律表 `camera_keys`（TU/TB/PAN/TILT）；`performance_notes` 中的“3 コマ打ち/2 コマ打ち/一拍二”会被 genga 解析为 `cadence`；`transition_in/out` 的 fade 在合成时实现。
- `continuity_notes[]`：轴线、视线、道具与服装连续性、光源方向、转场匹配。
- `reuse_of`：兼用カット（复用已有镜头）——在 AI 管线里可省一张图/一段作画。
- Gate A 通过 + Gate B 通过后，引擎按 cut 列表创建每个 cut 的状态。

---

## 6. P5 设定：人物形象设定（`character_sheet.json`）

> 用户问的“人物形象的设定”——工业上叫 **キャラクターデザイン**：不是画一张好看的插画，而是设计一套**可动画、可记号化、可跨镜头复现**的设定。

### 6.1 从原作到设定：四步

```
source_analysis.characters（外貌/视觉线索/证据） + story_bible.characters（must_match_features）
        │
        ▼ ① design brief（LLM：character_design）
CharacterSheet：proportions / features / palette(hex) / consistency_anchors / avoid /
                prompt_positive / prompt_negative
        │
        ▼ ② 图像生成（三面图 + 表情集）
turnaround: front / side / back      expressions: 平静 / 微笑 / 惊讶（可扩展）
        │
        ▼ ③ 登记资产（registry：版本、文件、prompt、refs）
        │
        ▼ ④ Gate B 人工评审 → lock_assets() → 下游所有 cut 引用
```

1. **设定 brief（`prompts/character_design.md`）**：LLM 输入 `story_bible` 的角色条目 + `source_analysis` 的角色 + `style_guide`，产出：
   - `proportions`：身高、头身比、年龄；
   - `features[]`：3–6 条不可变视觉识别特征（发型/发色/瞳色/标志性配饰/泪痣/服装结构），必须覆盖 `must_match_features`；
   - `palette[]`：`skin / hair / eye / outfit_main / outfit_secondary / line` 等槽位 + `hex` + 用途；
   - `line_color`；`consistency_anchors[]`（作画/生成必查）；`avoid[]`（禁止元素）；
   - `prompt_positive` / `prompt_negative`：**固定英文提示词**，后续所有该角色的生成逐字复用（只追加姿态/镜头/表情）。
2. **三面图 + 表情集生成**：`design` 阶段为每个角色生成 `front / side / back` 三视图与表情集（默认 3 个）；文件在 `assets/characters/<character_id>/v{n}_*.png`，写入 `sheet.json` 的 `turnaround[] / expressions[]`。真实模型应把 `prompt_positive` 与参考图（前一张设定/三视图）一起喂入，保证同一角色跨视图一致。
3. **资产登记**：`assets/registry.json` 的 `Asset(type=character)` 记录版本、文件清单、prompt、refs、created_by/at；location 与 style 资产同理。
4. **Gate B 评审**（`--gate design`）：检查三面图/表情/色指定/特征对应/avoid；通过时 `lock_assets()` 把全部资产置 `locked`；随后 cuts 实例化。

### 6.2 设定该包含什么（工业清单 → 本框架字段）

| 工业设定项目 | 本框架字段 | 说明 |
|---|---|---|
| 三面図 / 設定画 | `turnaround[]`（front/side/back） | 水平 guide：头顶、下巴、肩、腰、膝、脚底；头身比写入 `proportions` |
| 表情集 | `expressions[]` | 当前骨架每角色固定生成 平静/微笑/惊讶 3 张；按分镜需求补表情集为 M2 TODO |
| 基本動作集 / ポーズ集 | `poses[]`（预留，未生成） | 站立、行走、跑、回头等；M2 TODO |
| 手 / 小物 / 衣装 | `features[]` / `avoid[]` / `notes` | 小物可建独立 prop 资产（`Asset.type` 有 `prop`，当前 design 尚未生成）；服装层次写清 |
| 口パク（口型） | 未实现 | 无嘴型字段；当前只有 `dialogue` 的帧区间/kind（M2/M3 接 TTS 时补口型轨与嘴型集） |
| 身長表 / 比例 | `proportions` | 多角色可加 `height_ratio` 槽位（字符串） |
| カラーモデル / 色指定 | `palette[]`、`line_color` | 每角色 5–10 色；阴影/高光/线色槽位 |
| 文字設定 | `story_bible.characters`（personality/speech/relationships/arc） | 设定集文字部分 |

### 6.3 一致性怎么保证（本框架的机制 + 真实部署建议）

| 层级 | 机制 |
|---|---|
| **源头** | `source_analysis`（外貌/视觉线索）→ `story_bible.must_match_features` → `CharacterSheet.features/consistency_anchors/avoid` → 所有 prompt 逐字复用 + reference 图（`refs`） |
| **生成** | 图像请求带 `refs`（设定图；design 的 side/back/表情以 front 为首张参考）与固定 `prompt_positive/negative`。**现状**：mock 忽略 refs；`OpenAIAstraProvider` 只把 refs 文件名写进 prompt metadata，**尚未用图像输入/编辑接口真正发送参考图**（M1 TODO）；真实部署需多参考图（reference/edit）能力、必要时 LoRA（15–30 张）或固定 seed |
| **自动预检** | `genga` 的 `character_on_model`（VLM 对照 consistency_anchors；reference_images 收到 layout 图+设定图）；可扩展身份相似度（ArcFace/CLIP cosine，阈值 0.65/0.70 量级）；`design` 的三面图/表情不走 VLM 预检（Gate B 人审） |
| **人工关口** | Gate B（设定定稿）、Gate C/D/E（作监逐 cut 审 off-model） |
| **版本化** | 设定重做 `version+1`（`sheet_v{n}.json`、`v{n}_*.png`、`artboard_*_v{n}.png` 保留旧版）；资产 `locked` 后被引用；改设定走 Gate B 打回（已通过时 `--reopen`，清空 cuts 重新实例化） |

要点（来自 2026 的角色一致性工程共识）：**不要指望靠 prompt 稳定身份**——identity 要当作“合成资产”：设定圣经 + 参考图/LoRA + 固定提示词 + 相似度门限 + 人审，五件套一起上。

### 6.4 角色设计原则（给 LLM/设计师的约束）

- **面向有限动画**：线条简洁、轮廓/剪影可辨识；避免无法稳定重绘的繁复花纹。
- **可动、可拆件**：正面/侧面少遮挡，头发、脸、身体、衣装、配件尽量完整分层（方便 C3/C4 分层与中割）。
- **记号化**：标志性配件/发型/配色是辨识度来源（白色发夹、泪痣、浅蓝连衣裙）。
- **三面可画**：背面发型、服装背面必须明确（背面不靠猜）。
- **避免 off-model 的高风险元素**：过度复杂的配饰、渐变/花纹、随角度剧变的结构。
- **色彩**：主色板 5–10 色；线色单独定义；场景光变用“色変え”思路（夕景/夜景另给调色板而非重画角色）。本框架可选在 `ArtBible.locations[].palette_by_time` 中按 `time_of_day` 给背景调色板（C5 会按 `cut.time_of_day` 选用）；角色侧分 cut 色指定表尚未建模。

### 6.5 示例（demo `CH-001 阿澈`）

```json
{
  "asset_id": "CH-001", "character_id": "CH-001", "name": "阿澈", "role": "protagonist",
  "proportions": {"height": "158cm", "head_body_ratio": "6.5 头身", "age": "16"},
  "features": ["深蓝色齐耳短发，左侧别一枚白色发夹", "左眼下方有一颗小泪痣",
               "浅蓝色连衣裙，白色圆领，腰间浅蓝缎带", "白色帆布鞋"],
  "palette": [
    {"slot": "skin", "hex": "#F3D7C2"}, {"slot": "hair", "hex": "#2F4B7C"},
    {"slot": "eye", "hex": "#35506E"}, {"slot": "outfit_main", "hex": "#E9F1F8"},
    {"slot": "outfit_secondary", "hex": "#7FA9D4"}, {"slot": "line", "hex": "#1A1A1A"}
  ],
  "consistency_anchors": ["深蓝色齐耳短发（发梢内扣）", "白色发夹固定在角色左耳上方",
                          "浅蓝色连衣裙 + 白色圆领 + 浅蓝腰间缎带", "左眼下小泪痣"],
  "avoid": ["长发", "双马尾", "红色系服装", "眼镜", "改变发色"],
  "prompt_positive": "16-year-old anime girl, dark blue chin-length bob hair, ... cel-shaded anime style",
  "prompt_negative": "long hair, twin tails, red dress, glasses, ...",
  "turnaround": [{"label": "front", "file": "assets/characters/CH-001/v1_front.png"}, "..."],
  "expressions": [{"label": "平静", "file": "..."}, "..."],
  "version": 1
}
```

---

## 7. 美术设定与色彩设计（`art_bible.json`）

| 字段 | 对应工业 | 说明 |
|---|---|---|
| `style_guide` | 美术风格 | 画风、线宽、上色、色彩氛围、镜头语言、参考 |
| `color_script[]` | カラースクリプト（可选） | 按场景给出情绪 + 调色板（`sky_top/sky_bottom/ground/roof/wood/accent` 等槽位） |
| `locations[]` | 美術設定 / 美術ボード | 每个 location：描述、时间带、调色板、美术板文件 `artboard_<loc>.png`、构图/光源笔记 |
| `art_board_files[]` | 美術ボード | 产出后回填 |
| `notes` | 统一规则 | 亮度曲线、对比度、色温、禁止元素 |

- `design` 阶段为每个 location 生成一张美术板（`kind="art_board"`），并把 location/style 资产登记进 registry。
- 下游 **C5 背景** 按 `art_bible.locations[location_id].palette` 生成 far/mid/fg 三层；**C4 仕上** 用角色 `palette`；**C6** 用连续规则（光源方向等）做 QC。
- 色彩设计要点（工业）：基本色按太阳光 6000K 设；场景变化用“色変え”（夕景/夜景/高对比）；色指定要检查“色パカ”（1 帧错色导致明灭）与漏涂；色彩统一还依赖美术板的统一。

---

## 8. 常见坑（来自工业实践，写进 prompt/清单的避免项）

1. **名场面被删 / 台词被改写** → `must_keep`、`iconic_lines`、`canon_constraints` 要具体。
2. **心理直白旁白化** → 剧本规定ト書き只写可见动作；心理最多用 `monologue`/`narration` 或画面化。
3. **表情没被“文字化”** → 角色设定与分镜的 `expression` 字段要写具体（“不甘”而非只写“难过”）。
4. **设定画不可动/太复杂** → Gate B 清单；有限动画 tier 下强调可拆件、少遮挡。
5. **画风/角色跨镜漂移** → 固定 prompt + refs + 锚点 + 自动预检 + 作监；不要只靠“文字风格描述”。
6. **分镜时长与目标不符** → `run_storyboard` 写盘前强制校验 `total_duration_frames == round(target_runtime_sec × fps)`（不等抛错回滚；`Storyboard` 模型层只校验 `total == Σ duration_frames`）；分镜阶段就对齐目标时长。
7. **改设定未传播** → 设定变更走 Gate B 打回（已通过则加 `--reopen`），cuts 清空重来；不要在 cut 层偷偷改人设（会破坏一致性）。
8. **原作素材不足/歧义** → `open_questions` 必须显式列出并交人工确认，不要自行脑补。

## 9. 参考来源（节选）

- 日本アニメーター・演出協会（AJA）制作进行手册 / 文化庁 各工序交接清单 / 文化庁メディア芸術カレンダー 用語解説
- Wikipedia「キャラクターデザイン」「絵コンテ」「ネーム (漫画)」「シリーズ構成」「アニメ制作工程」「傍白」
- MANTANWEB 赤尾でこ インタビュー（漫画原作アニメの構成・脚本）https://mantan-web.jp/article/20250816dog00m200012000c.html
- TVアニメ『ノケモノたちの夜』星野真×山下憲一 対談 https://nokemono-anime.com/special/taidan_2/
- ViVi『攻殻機動隊 THE GHOST IN THE SHELL』半田修平インタビュー（角色设定点数）https://www.vivi.tv/post490765/
- 映画『小林さんちのメイドラゴン』スタッフトーク（キャラデザ×色彩設計）https://maidragon.jp/movie/special/20250724_butaiaisatsu/
- MANTANWEB『さよならララ』美術監督 藤野真里インタビュー（全話数分カラースクリプト）https://mantan-web.jp/article/20260918dog00m200108000a.html
- IMG.LY GenAI Benchmarks: character consistency https://img.ly/ai-benchmarks/findings/consistency/
- Oki, T. (2026) *Engineering the Japanese Anime Production Pipeline: A Survey* https://zenodo.org/records/22507063
- 详表见 [01_industry_workflow.md](01_industry_workflow.md) 与 [99_glossary.md](99_glossary.md)。
