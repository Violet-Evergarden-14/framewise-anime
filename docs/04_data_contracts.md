# 04 · 产物与数据契约（Artifacts & Schemas）

> 单一事实来源：`src/sakuga/models.py`（pydantic v2）。`schemas/<name>.schema.json` 由 `scripts/export_schemas.py` 导出，
> 测试 `tests/test_schemas.py` 保证文件与模型同步（改模型后必须重新导出）。
> 每个阶段函数写出产物后都会用对应模型校验；`sakuga validate <project>` 会重新校验项目里所有已存在的产物 JSON，并检查产物引用的媒体文件是否存在（含 `episode.mp4`、合成帧数）。

## 1. 通用约定

- **ID**：`project_id`（slug）、`episode_id`（`ep01`）、`cut_id`（`C001`，正则 `^C\d{3,}$`）、`scene_id`（`S01`）、`character_id`（`CH-001`）、`location_id`（`LOC-001`）、`asset_id`（角色=character_id；风格=`STYLE-001`）、`source_id`（`SRC-001`）、`review_id`（`R0001`）。
- **帧**：所有 `*_frames` 为整数，0-based，位于 `project.format.fps`（24/25/30，TV 动画标准 24）网格上。`duration_frames` 为总帧数。
- **颜色**：`#RRGGBB`（大写入库）。
- **时间戳**：UTC ISO-8601（`2026-12-22T16:00:00Z`）。
- **路径**：产物里引用的文件路径一律为**项目相对路径**（POSIX `/`），如 `episodes/ep01/cuts/C001/layout/layout_v1.png`。
- **Provenance**：生成类产物带 `provenance: {generator, provider, created_at, attempt, notes}`；代码生成的产物 `generator="code"/"renderer"`。
- **版本**：**cut 级阶段**（layout/genga/douga/finish/background/composite）与**角色设定/美术板**重跑（打回后）时 `version` 递增（`next_version` = 旧版本+1），文件名带 `v{n}`，并写 `<stem>_v{n}.json` 不可变副本，旧版本可解析；`CutState.attempts[stage]` 记录执行次数。**剧集级前期产物**（source_analysis/story_bible/series_plan/screenplay/storyboard/art_bible）没有 `version` 字段，重跑原地更新，只有 `EpisodeState.reworks[gate]` 计数。
- **扩展策略**：所有模型 `extra="forbid"`——多写字段会校验失败，这是有意的契约严格性。
- **QA 报告**：每个 stage 目录下 `*_qa.json` 为 `AutoQAReport`：`{target, passed, checks:[{name, passed, detail, severity}], provenance}`；`passed = 所有 severity=error 的 check 通过`。

导出命令：

```powershell
.\.venv\Scripts\python.exe scripts\export_schemas.py   # 写 schemas/*.schema.json（22 个）
```

## 2. 剧集级产物

### 2.1 `project.yaml` → `ProjectSpec`（schema `project`）

| 字段 | 说明 |
|---|---|
| `project_id`, `title`, `kind` | `kind ∈ original / novel_adaptation / manga_adaptation / game_adaptation / other` |
| `logline`, `target_audience`, `language`, `style_refs[]` | 一句话简介、目标受众（`init --audience`，Gate G0 项）、语言、风格参考 |
| `format` | `fps`（24/25/30）、`width`（16–3840，默认 1920）、`height`（16–2160，默认 1080；**4K UHD 3840×2160 为模型层上限**）、`aspect`（默认 `16:9`，不随自定义宽高自动重算）、`animation_tier ∈ limited/standard/full`、`target_runtime_sec`（单集目标秒数）、`episode_count`。Web `POST /api/projects` 另要求 64–3840 × 64–2160 |
| `budget` | `max_image_attempts_per_asset`（默认 4）、`max_rework_rounds_per_gate`（2）、`max_douga_interp_retries`（2） |
| `created_at` | 创建时间 |

### 2.2 `sources/index.json` → `SourceIndex`（`source_index`）

`sources[]: SourceEntry{source_id, kind ∈ novel/manga/script/notes/reference/other, filename（`sources/<sid>__<name>`）, sha256, bytes, added_at, notes}`。
`intake` 会把文件复制进 `sources/` 并登记 sha256。**文本提取现状**：`extract_text` 支持 `.txt/.md` 与 `.docx`（读 `word/document.xml`）；PDF/漫画页图片返回 `None`（P1 preview 标 `[binary source ... 需页级 OCR/VLM 预处理]`）；文本预览默认 12000 字符，超出显式标注 `[truncated: N chars omitted]`。页级读取契约是 M1 TODO。

### 2.3 `analysis/source_analysis.json` → `SourceAnalysis`（`source_analysis`）

**P1 原作理解**的交付物。核心字段：

| 字段 | 说明 |
|---|---|
| `sources_used[]` | 用到的 source_id |
| `logline`, `synopsis_short`, `synopsis_long` | 简介 |
| `chapter_index[]` | `ChapterSummary{ref_id, title, locator, summary, characters[], key_events[]}` |
| `characters[]` | `CharacterAnalysis{character_id, name, aliases[], role, summary, appearance, personality, speech_style, motivation, arc, relationships[], iconic_lines[], visual_cues[], evidence[]}` |
| `world` | `WorldAnalysis{setting, rules[], locations[LocationEntry], terminology[]}`；`LocationEntry{location_id, name, description, time_variants[], visual_cues[], evidence[]}` |
| `themes[]`, `motifs[]` | 主题/母题 |
| `timeline[]` | `TimelineEvent{order, event, source_refs[]}` |
| `iconic_scenes[]` | `IconicScene{scene_id, name, source_refs[], why_it_matters, adaptation_priority ∈ must_keep/should_keep/optional}` |
| `canon_constraints[]` | `CanonConstraint{constraint_id, statement, severity ∈ hard/soft, source_refs[]}` |
| `adaptation_risks[]` | `AdaptationRisk{risk, severity ∈ high/medium/low, mitigation}` |
| `open_questions[]` | 待确认的问题 |

`EvidenceRef{source_id, locator, quote}` 是所有“可回查”结论的锚点：`locator` 可为 `ch.1` / `p.12 panel 3` / `paragraph 2` / `SRC-001#1`，`quote` 为原文逐字引用（≤60 字为宜）。

### 2.4 `bible/story_bible.json` → `StoryBible`（`story_bible`）

| 字段 | 说明 |
|---|---|
| `adaptation_policy` | `faithfulness ∈ faithful/balanced/loose`、`tone`、`target_audience`、`must_keep[]`、`may_change[]`、`forbidden[]`、`adaptation_notes` |
| `characters[]` | `CharacterBibleEntry{character_id, name, role, identity_notes, personality_notes, speech_style, relationships[], arc, must_match_features[], design_notes}` |
| `world` | `WorldBible{setting_summary, rules[], locations[], glossary[]}` |
| `themes[]`, `motifs[]` | 主题/母题 |
| `continuity_rules[]` | 跨镜头连续性规则（光源方向、发夹位置、车票样式…） |
| `style_guide` | `StyleGuide{art_style, line_weight, shading, color_mood, camera_language, reference_notes}` |
| `do_not_change[]` | 不可改的 canon_constraint id |

### 2.5 `bible/series_plan.json` → `SeriesPlan`（`series_plan`）

`total_episodes`、`arc_summary`、`episodes[EpisodePlan{episode_id, title, logline, source_refs[], target_duration_sec, beats[], characters[], cliffhanger}]`。

### 2.6 `episodes/ep01/screenplay.json` → `Screenplay`（`screenplay`）

```
Screenplay{ episode_id, title, logline, est_duration_sec, scenes[] }
  Scene{ scene_id, slug, int_ext(INT|EXT|INT/EXT), location_id, time_of_day, summary,
         source_refs[], est_duration_sec, beats[] }
    Beat{ beat_id, type(action|dialogue|monologue|narration|sfx|transition),
          description, character_id, line, emotion, est_duration_sec }
```
- 脚本格式遵循日本动画惯例：柱書き（场景头）→ ト書き（只写可见动作，不写心理）→ セリフ；心の声/旁白/音效用各自类型。

### 2.7 `episodes/ep01/storyboard.json` → `Storyboard`（`storyboard`）

**全片主键与施工图**。`cuts[]: CutSpec`：

| 字段 | 说明 |
|---|---|
| `cut_id` | `C001`（正则校验）、`order`、`scene_id` |
| `duration_frames` | >0 的整数帧；模型校验 `total_duration_frames == sum(cuts)` |
| `shot_size` | ECU / CU / MCU / MS / MLS / WS / EWS / INSERT / OTS / POV |
| `camera_angle` | eye_level / high / low / dutch / overhead / worm |
| `camera_move`, `camera_notes` | LOCKED / PAN / TILT / TU / TB / TRACK / FOLLOW / ZOOM …；幅度写在 `camera_notes` |
| `action` | 画面可见动作（不写心理） |
| `characters[]` | `CutCharacter{character_id, expression, action, note}` |
| `background_location_id`, `time_of_day`, `props[]` | 背景与道具 |
| `dialogue[]` | `CutDialogue{character_id, line, emotion, timing_hint, kind∈dialogue/monologue/narration/sfx, on_screen}`（`timing_hint` 如 `2.5s–4.0s`） |
| `atmosphere` | 镜头整体氛围（如 `夏日午后 · 安静 · 怀旧`）；注入 Layout / 原画 / 背景 / 仕上的提示词与元数据，并随律表进入逐帧信息 |
| `sfx[]` | 音效提示（名称列表，兼容旧字段） |
| `sfx_cues[]` | `SfxCue{name, start_frame, end_frame, note}`：帧级效果音区间；校验 `end_frame > start_frame` 且 `end_frame ≤ duration_frames` |
| `bgm_cues[]` | `BgmCue{cue_id, name, mood, start_frame, end_frame, intensity, note}`：帧级音乐线索；**同一 `cue_id` 跨 cut 表示同一段连续音乐**；`mood` 进入提示词与逐帧信息；同样校验区间不越界 |
| `transition_in` / `transition_out` | cut / dissolve / wipe / fade_in / fade_out / match_cut / iris |
| `layout_notes`, `performance_notes` | 构图要点；演出メモ（コマ打ち：`3 コマ打ち`/`2 コマ打ち`/`一拍二` 等） |
| `reuse_of` | 兼用カット：复用哪一 cut（`C001` 或 null）；模型校验必须指向**更早**的 cut（不能自引用/前向/成环） |
| `panel_file` | 可选：分镜面板草图路径（当前骨架不生成，预留） |
| `source_refs[]`, `notes` | 原作/脚本对应与备注 |

`Storyboard{project_id, episode_id, title, fps, provenance, total_duration_frames, cuts[], continuity_notes[]}`。
**校验**：`fps ∈ {24,25,30}`；`total_duration_frames == Σ duration_frames`；`reuse_of` 顺序校验；`run_storyboard` 写盘前另强制 `total_duration_frames == round(project.format.target_runtime_sec × fps)`（不等抛错回滚）。Web 工作台的在线编辑（`PATCH /api/projects/{pid}/storyboard/cuts/{cut_id}` 单 cut；`PATCH /api/projects/{pid}/storyboard/cuts` 以 `{"patches": {cut_id: patch}}` 原子修改多个 cut，改时长时用来补偿总帧数）复用同一组模型校验与总帧数约束，且仅允许 Gate A 通过前（待审或打回状态）修改白名单字段（见 `docs/09_web_tool.md` §5）。

## 3. 设定产物（P5）

### 3.1 `assets/registry.json` → `AssetRegistry`（`asset_registry`）

```
AssetRegistry{ assets[]: Asset }
Asset{ asset_id, type(character|prop|location|style|bank), name,
       status(draft|approved|locked), current_version,
       versions[]: AssetVersion{ version, files[]: AssetFile{file, kind, note},
                                 prompt, refs[], created_by, created_at, notes } }
```
Gate B 通过时，引擎调用 `lock_assets()` 把所有资产 `status` 置 `locked`。资产按 `asset_id` 索引：角色 `CH-001`、场景 `LOC-001`、风格 `STYLE-001`。

### 3.2 `assets/characters/<id>/sheet.json` → `CharacterSheet`（`character_sheet`）

| 字段 | 说明 |
|---|---|
| `asset_id`, `character_id`, `name`, `role`, `version`, `provenance` | 标识与版本 |
| `proportions` | `dict[str,str]`，如 `{"height":"158cm","head_body_ratio":"6.5 头身","age":"16"}` |
| `features[]` | 不可变视觉识别特征（must-match） |
| `palette[]` | `PaletteColor{slot, name, hex, usage}`；槽位 `skin/hair/eye/outfit_main/outfit_secondary/line` 等；`hex` 正则校验 |
| `line_color` | 主线条色 `#RRGGBB` |
| `turnaround[]` | `SheetImage{label(front/side/back), file, note}` |
| `expressions[]` | `SheetImage{label(平静/微笑/惊讶…), file, note}` |
| `poses[]` | 预留（基本动作集/ポーズ集） |
| `consistency_anchors[]` | 作画/生成必查锚点（与 features 呼应） |
| `avoid[]` | 禁止元素 |
| `prompt_positive`, `prompt_negative` | 固定提示词（英文优先，逐字复用） |

图像文件：`assets/characters/<id>/v{n}_front.png`、`v{n}_side.png`、`v{n}_back.png`、`v{n}_expr_{0..2}.png`。

### 3.3 `assets/art/art_bible.json` → `ArtBible`（`art_bible`）

`style_guide`、`color_script[]: ColorScriptEntry{scene_id, mood, palette[], notes}`、`locations[]: LocationDesign{location_id, name, description, time_of_day, palette[], palette_by_time{time_of_day→palette[]}, reference_files[], notes}`、`art_board_files[]`、`notes`。
美术板文件：`assets/art/artboard_<location_id>_v{n}.png`（`design` 重跑时版本递增，旧版保留）。`palette_by_time` 可选：C5 背景按 `cut.time_of_day` 选 palette（色変え），未提供则用 `palette`。

## 4. Cut 级产物（`episodes/ep01/cuts/C001/…`）

### 4.1 C1 `layout/layout.json` → `LayoutArtifact`（`layout`）

```
LayoutArtifact{ cut_id, episode_id, version, provenance,
                files[]（layout_v{n}.png）, prompt, refs[]（设定图）,
                camera{frame, horizon, perspective, move…},
                subjects[]: LayoutSubject{character_id, position, scale, facing, pose_note},
                background_notes }
```
配套：`layout/layout_v{n}.png`（项目分辨率）、`layout/layout_v{n}.json`（不可变版本副本；`layout.json` 为 latest 指针）、`layout/layout_qa.json`（`AutoQAReport`；自动预检 checks：`layout_follows_storyboard_camera_and_composition`、`perspective_and_horizon_consistent`、`character_scale_and_placement_reasonable`；refs=角色设定图经 `VisionRequest.reference_images` 送 VLM）。

LLM 的 `LayoutPlan` 还包含 `render_subjects[{character_id,x,y,height_ratio}]`——仅用于图像生成的落位提示，不写入 `LayoutArtifact`。

### 4.2 C2 `genga/genga.json` → `GengaArtifact`（`genga`） + `genga/timesheet.json` → `Timesheet`（`timesheet`）

```
GengaArtifact{ cut_id, episode_id, version, provenance, layout_version,
               drawings[]: GengaDrawing{drawing_ref:"G1", drawing_no, file, pose, expression, notes},
               timesheet_file, prompt, refs[], review_feedback }
```
文件：`genga/v{n}_G{i}.png`、`genga/timesheet.json`（+ `timesheet_v{n}.json`、`genga_v{n}.json`）、`genga/genga_qa.json`。`refs[]` 含已通过 layout 图 + 角色设定图（传给图像生成与视觉预检）。

**律表 `Timesheet`（タイムシート）**：

```
Timesheet{ cut_id, episode_id, version, provenance, fps, duration_frames,
           layers[]: TimesheetLayer{ layer_id:"A", name:"character", kind:character|background|prop|fx|other,
                                     cells[]: TimesheetCell{drawing_ref, start, hold, note} },
           dialogue[]: DialogueTiming{character_id, line, start_frame, end_frame, note,
                                      kind∈dialogue/monologue/narration/sfx, on_screen},
           sfx_cues[]: SfxCue{name, start_frame, end_frame, note},
           bgm_cues[]: BgmCue{cue_id, name, mood, start_frame, end_frame, intensity, note},
           camera_keys[]: CameraKey{frame, zoom, x, y, note},
           notes[], exposure_summary }
```

- `sfx_cues` / `bgm_cues` 由 `_build_timesheet` 从 `CutSpec` 原样拷贝；`Timesheet` 校验同样要求 `end_frame ≤ duration_frames`。
- **`timesheet.frame_context(ts, frame)`**（纯函数，Web API `GET /api/projects/{pid}/cuts/{cut_id}/context?frame=N` 与前端 `web/src/timesheet.ts` 同一算法）返回该帧一切有效信息：`{frame, drawing_ref, camera{zoom,x,y}, dialogue[], sfx[], bgm[], atmosphere}`，其中 cue 区间语义为左闭右开 `[start_frame, end_frame)`。律表是切帧数据的唯一来源，界面不把文字复制到每张图上。

- **模型级校验**：每个 layer 的 cells 必须从 0 开始、无缝隙无重叠、总和恰为 `duration_frames`。
- `drawing_ref`：`G1..Gn` 为关键原画（`genga.drawings`）；`I<a>-<b>-<j>` 为中割占位（a=左侧关键帧帧号，b=右侧关键帧帧号，j=段内序号，3 位/3 位/2 位零填充）；背景层固定 `BG`。
- `camera_keys`：`TU` 1.00→1.10；`TB` 1.10→1.00；`PAN` zoom 1.06 + x ±3% 画宽；`TILT` zoom 1.06 + y ±2% 画高；静止 1.0；帧间线性插值（`timesheet.camera_at`）。
- 示例（48 帧 cut，关键帧 0/24，3 コマ打ち）：

```json
{
  "cut_id": "C001", "fps": 24, "duration_frames": 48,
  "layers": [
    {"layer_id": "A", "kind": "character", "cells": [
      {"drawing_ref": "G1", "start": 0, "hold": 3, "note": "key"},
      {"drawing_ref": "I000-024-01", "start": 3, "hold": 3, "note": "in-between"},
      {"drawing_ref": "I000-024-07", "start": 21, "hold": 3, "note": "in-between"},
      {"drawing_ref": "G2", "start": 24, "hold": 24, "note": "key hold"}
    ]},
    {"layer_id": "BG", "kind": "background", "cells": [{"drawing_ref": "BG", "start": 0, "hold": 48}]}
  ],
  "dialogue": [], "camera_keys": [{"frame": 0, "zoom": 1.0}, {"frame": 47, "zoom": 1.1}],
  "exposure_summary": "3-frame hold (3コマ打ち相当), 24 fps"
}
```

**与工业律表（纸律表 / XDTS / TDTS）的对应与差距**：工业律表本质是“稀疏时间线”（变化点 + 延续）；本框架的 `layers[].cells[]` 采用相同的 `start`+`hold` 展开思路——`drawing_ref` 对应 ACTION/CELL 栏编号（`G*`=原画，`I*`=中割占位），`camera_keys` 对应 CAMERA 栏，`dialogue` 对应セリフ栏（含 `kind`/情绪 note）。
**差距**：本框架的律表是**简化模型**——每 cut 只有一个角色层 `A`、单一 `cadence`、中割等间隔铺满；不能表达工业律表的 タメ・ツメ（不等间隔）、逆シート（●）、空セル（×/～）、Re 循环、混拍（1/2/3 コマ混用）与多角色层（A–F）。这些是 M2 TODO，不能把本模型当作 XDTS 等价物。`interp_failures`、`version`、`provenance` 等字段是工业数据模型缺少的返修/版本信息补充。另：工业律表 1 张 = 6 秒（144 格），本框架 `duration_frames` 直接给整段时长（>6 秒相当于多张表）。

### 4.3 C3 `douga/douga.json` → `DougaArtifact`（`douga`）

```
DougaArtifact{ cut_id, episode_id, version, provenance, timesheet_version,
               drawings[]: DougaDrawing{drawing_ref, file, source: genga|inbetween_interp|inbetween_model|inbetween_human,
                                         frames[]（该 drawing 占据的帧号列表）, qa_passed, note},
               interp_failures[] }
```
`drawings` 覆盖律表 character 层出现的全部 ref：`G*` 直接引用原画文件（source=genga）；占位 `I*` 由中割环节产出（mock 为占位图；真实部署为插值/模型补画/人手；图像请求带 `genga.refs`）。配套 `douga_qa.json`（每帧有 drawing、文件可读、每张被使用、无 interp_failures）。

### 4.4 C4 `finish/finish.json` → `FinishArtifact`（`finish`）

```
FinishArtifact{ ..., color_design_ref（角色 sheet.json 相对路径）,
                drawings[]: FinishDrawing{drawing_ref, files[]: LayerFile{role: line|color|shadow|fx|combined, file}, palette_checked} }
```
文件：`finish/v{n}_{ref}_color.png`（mock 为 RGBA 角色占位；`role="combined"`）。未来分层时可写 line/color/shadow 多文件。生成时角色 `palette` / `line_color` 与 `art_bible.style_guide` 注入 prompt/metadata，refs=角色设定图。`palette_checked` 目前仅表示文件可读（真实色板 ΔE 校验是 M2 TODO）。配套 `finish_qa.json`。

### 4.5 C5 `background/background.json` → `BackgroundArtifact`（`background`）

```
BackgroundArtifact{ cut_id, episode_id, version, provenance, location_id, time_of_day,
                    layers[]: BgLayer{name: far|mid|fg, file, parallax}, reuse_of, layout_version }
```
文件：`background/v{n}_{far,mid,fg}.png`；`parallax`：far 0.0 / mid 0.25 / fg 0.60 → 合成时**位移倍率 = 1 + parallax**（far 1.0× / mid 1.25× / fg 1.6×）。`layout_version` 记录所依据的已通过 layout 版本；`refs` = layout 图 + 该 location 的美术板。`cut.reuse_of` 存在时复用来源 cut 的 background 图层（来源缺失则报错）。`palette` 取 `location.palette_by_time[cut.time_of_day]`（若提供）否则 `location.palette`。配套 `background_qa.json`。

### 4.6 C6 `composite/composite.json` → `CompositeArtifact`（`composite`）

```
CompositeArtifact{ cut_id, episode_id, version, provenance,
                   timesheet_version, finish_version, background_version,
                   render_plan: RenderPlan{ fps, width, height, duration_frames, character_layer_id,
                                            camera_keys[], transition_in, transition_out, effects[],
                                            subtitle_mode(none|burn_in), output_video, frames_dir },
                   output_video（版本化 cut_v{n}.mp4 相对路径；未编码成功则 ""）, qc: AutoQAReport }
```
文件：`composite/frames/f0000.png…`（最新版帧；旧版帧会被覆盖）、`composite/cut.mp4`（最新编码结果）、`composite/cut_v{n}.mp4`（版本化副本；`CompositeArtifact.output_video` 指向它）、`composite/composite_qa.json`。
`cut_video_encoded` / `cut_video_exists` 在 ffmpeg 可用时是 **error 级**（编码失败会使 `qc.passed=false`，并由 `assembly` 拒绝拼片）；无 ffmpeg 时为 warning。`assembly` 只使用 `composite.output_video`（不回退到计划路径），避免误用上一次的旧视频。
`composite_qa` 检查：`frames_rendered`、`frame_files_written`、`cut_video_encoded`、`cut_video_exists`（后两项：有 ffmpeg 时 error，无 ffmpeg 时 warning）。

## 5. 后期与日志

### 5.1 `episodes/ep01/edit/edit_list.json` → `EditList`（`edit_list`）

```
EditList{ project_id, episode_id, fps, cuts[]: EditEntry{cut_id, order, source_file, duration_frames, transition},
          total_duration_frames, output_video }
```
`episode_qc.json` → `AutoQAReport`（target `episode:ep01`）：checks 含 `cut_count_matches_storyboard`、`total_duration_matches_storyboard`、`episode_duration_matches_target`、`all_cuts_approved`、`episode_video_encoded`、`episode_frame_count`（ffprobe）、`episode_resolution`（ffprobe）。成片：`episodes/ep01/episode.mp4`。
`edit/dialogue_timing.json`：`{episode_id, fps, items[]: {cut_id, episode_start_frame, episode_end_frame, character_id, line, kind, on_screen, note}}`——按 `EditList` 顺序换算的全集绝对帧台词表（供未来音声/口型阶段）。

### 5.2 `reviews/reviews.jsonl` → `ReviewRecord`（`review_record`）

```
ReviewRecord{ review_id:"R0001", gate(source|script|storyboard|design|layout|genga|cut|final),
              target_type(episode|cut), target_id(ep01|C001), episode_id, decision(approve|request_changes),
              reviewer, reviewer_role, notes,
              corrections[]: Correction{severity(red|yellow), region, drawing_ref, instruction, target_stage},
              target_stage, artifact_version, auto_simulated, created_at }
```
每次 `sakuga review` 追加一行；`artifact_version` 对 cut 关口自动记录所审产物版本（layout/genga/composite）；`auto_simulated=true` 仅来自 `--auto-approve`。

### 5.3 `logs/ledger.jsonl` → `LedgerEntry`（`ledger_entry`）

```
LedgerEntry{ created_at, episode_id, target_id, stage, provider, model,
             kind(llm|image|vision|render|human), units{}, cost_usd, note }
```
`units` 键示例：`images`、`input_tokens`、`output_tokens`、`inbetweens`、`frames`。成本汇总见 `sakuga report`。

### 5.4 `state/state.json` → `ProjectState`（`project_state`）

```
ProjectState{ schema_version, project_id, updated_at,
  episode: EpisodeState{ episode_id, stages{6}, gates{5}, reworks{gate→int},
                         cuts{cut_id→CutState}, cuts_instantiated } }
CutState{ cut_id, stages{layout,genga,background,douga,finish,composite},
          gates{layout,genga,cut}, attempts{stage→int}, reworks{gate→int},
          approved, locked,
          assignee, due_date, production_notes }   # 制作管理字段（香盤表），不属于状态机
```
取值：`StageStatus ∈ pending/running/done/rework/skipped`；`GateStatus ∈ none/awaiting_review/approved/changes_requested`。状态迁移规则见 `docs/06_architecture.md` §4（实现：`state.py`）。

## 6. 共享模型

- **`AutoQAReport`**（`auto_qa_report`）：`{schema_version, target, passed, checks:[QACheck{name, passed, detail, severity∈error|warning}], provenance}`。
- **`Provenance`**：`{generator, provider, created_at, attempt, notes}`。
- **`SheetImage`**、**`PaletteColor`**、**`LayerFile`**、**`CameraKey`** 等内嵌模型见上文各节。

## 7. 产物—阶段对照速查

| 文件（相对项目根） | 模型 | 写出阶段 |
|---|---|---|
| `project.yaml` | ProjectSpec | `sakuga init` |
| `sources/index.json` | SourceIndex | `sakuga intake` |
| `analysis/source_analysis.json` | SourceAnalysis | P1 `source_analysis` |
| `bible/story_bible.json` | StoryBible | P2 `adaptation` |
| `bible/series_plan.json` | SeriesPlan | P2 `adaptation` |
| `episodes/ep01/screenplay.json` | Screenplay | P3 `screenplay` |
| `episodes/ep01/storyboard.json` | Storyboard | P4 `storyboard` |
| `assets/registry.json` | AssetRegistry | P5 `design` |
| `assets/characters/CH-001/sheet.json` | CharacterSheet | P5 `design` |
| `assets/art/art_bible.json` | ArtBible | P5 `design` |
| `episodes/ep01/cuts/C001/layout/layout.json` | LayoutArtifact | C1 `layout` |
| `episodes/ep01/cuts/C001/genga/genga.json` | GengaArtifact | C2 `genga` |
| `episodes/ep01/cuts/C001/genga/timesheet.json` | Timesheet | C2 `genga` |
| `episodes/ep01/cuts/C001/douga/douga.json` | DougaArtifact | C3 `douga` |
| `episodes/ep01/cuts/C001/finish/finish.json` | FinishArtifact | C4 `finish` |
| `episodes/ep01/cuts/C001/background/background.json` | BackgroundArtifact | C5 `background` |
| `episodes/ep01/cuts/C001/composite/composite.json` | CompositeArtifact | C6 `composite` |
| `episodes/ep01/edit/edit_list.json` | EditList | `assembly` |
| `episodes/ep01/edit/dialogue_timing.json` | （plain JSON，见 §5.1） | `assembly` |
| `episodes/ep01/episode_qc.json` | AutoQAReport | `assembly` |
| `reviews/reviews.jsonl` | ReviewRecord（逐行） | `sakuga review` / engine |
| `logs/ledger.jsonl` | LedgerEntry（逐行） | 各阶段 `StageContext` |
| `state/state.json` | ProjectState | `Engine` |
