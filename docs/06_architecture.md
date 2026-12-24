# 06 · 框架架构与实现

> 本文对应 `src/sakuga/` 的真实代码：状态机、引擎、Provider、渲染器、QA、账本与 CLI。
> 流程本身（为什么要这些阶段）见 [02_full_pipeline.md](02_full_pipeline.md)；产物字段见 [04_data_contracts.md](04_data_contracts.md)。

## 1. 设计原则

1. **结构化中间表示是唯一真相源**。每个阶段的交接物都是带 JSON Schema 的产物（`schemas/*.schema.json`，由 `src/sakuga/models.py` 的 pydantic 模型导出）。LLM 只负责产出结构化 JSON，图像模型只负责出图，代码只依赖契约，不依赖任何模型的"记忆"。
2. **确定性优先**。时间轴（律表展开）、帧计数、相机运动、图层合成、转场、编码、校验全部由代码完成（`timesheet.py` / `render.py` / `qa.py`），可复现、零成本、可测试。模型只用于"创作性/识别性"环节。
3. **人在关口（Human-in-the-loop）**。状态机只能通过人工评审（`approve` / `request-changes`）跨过关口；`--auto-approve` 仅用于离线演示与测试，产生的评审记录会标 `auto_simulated: true`。
4. **一切可追溯**。每件产物带 `provenance`（生成器/模型/时间/尝试次数）；每次评审写入 `reviews/reviews.jsonl`；每次模型/渲染调用写入 `logs/ledger.jsonl`；每次运行写入 `logs/runs.jsonl`；重跑时版本号递增（`v1 → v2 → …`），旧文件保留。
5. **Provider 可替换**。`Provider` 抽象封装三类能力：`llm_json`（结构化文本）、`generate_image`、`inspect`（视觉预检）。`mock` 离线 provider 让整条管线零成本跑通；`openai` 是接真实模型的参考适配器。换模型/换供应商只改 provider 与配置。
6. **变更是状态机事件**。打回不是"删文件重来"，而是 `request_changes`：指定目标阶段 → 目标阶段置 `rework`、所有下游阶段按依赖图自动失效 → 重新跑 → 再过关口。版本与重做次数自动累积。

## 2. 模块地图

```
src/sakuga/
├── __init__.py            # 版本号、SCHEMA_VERSION
├── models.py              # ★ 所有产物的 pydantic 数据契约（22 个模型）
├── state.py               # ★ 剧集级/ cut 级状态机（纯函数迁移 + 派生查询）
├── engine.py              # ★ 引擎：驱动状态机、调用阶段、写评审/运行日志
├── context.py             # StageContext：ledger / prompt / LLM / 图像预检封装
├── stages_episode.py      # 前期 + 后期阶段：source_analysis, adaptation, screenplay,
│                          #   storyboard, design, assembly；lock_assets
├── stages_cut.py          # cut 阶段：layout, genga(+timesheet), douga, finish,
│                          #   background, composite
├── timesheet.py           # 律表纯函数：expand_layer / expand_character / camera_at / frame_context
├── render.py              # 本地确定性渲染器：Pillow 逐帧 + ffmpeg 编码/拼接
├── qa.py                  # 代码级 QA 检查与 AutoQAReport 构造
├── project.py             # 项目目录布局、IO、sha256、init_project、add_source
├── prompts.py             # prompt 模板加载（prompts/*.md，{{var}} 占位）
├── config.py              # 读取 config/pipeline.yaml
├── schemas.py             # pydantic → JSON Schema 导出（schemas/）
├── report.py              # 指标与成本报表（sakuga report）
├── validate.py            # 全量产物按契约校验（sakuga validate）
├── editing.py             # ★ 在线编辑窗口（分镜 / 设定）+ 校验 + AI 修图 / 设定补丁原语
├── assistant.py           # ★ AI 对话端口：chat.json、提案 apply/dismiss、工具执行、mock 规划、LLM 协议
├── websearch.py           # ★ 无 Key 联网搜索（DuckDuckGo HTML → 360 回退，永不抛异常）
├── demo.py                # 内置离线 demo 场景《风铃与旧车站》数据
├── cli.py                 # argparse CLI：init/intake/status/run/review/report/validate/demo/web
├── web/                   # ★ Web 工作台后端（docs/09）
│   ├── app.py             #   FastAPI 路由、请求体模型、错误处理、SPA 托管
│   └── service.py         #   Workspace：项目发现/锁/后台 job/文档/分镜在线编辑/cut 详情/context/评审
├── __main__.py            # python -m sakuga
└── providers/
    ├── base.py            # Provider ABC + Request/Result dataclasses
    ├── mock.py            # 离线 provider：模板 JSON + 调用 mock_art 出占位图 + 伪视觉预检
    ├── mock_art.py        # Pillow 占位图绘制（layout/genga/douga/finish/bg/character sheet/art board）
    ├── settings.py        # 「API 接入」：本地 config/providers.local.json + env/.env + pipeline.yaml 解析 / 校验 / 测试连接
    └── openai_astra.py    # 参考适配器：Responses API（文本/视觉）+ Images API（图像）
```

配套文件：

| 路径 | 作用 |
|---|---|
| `config/pipeline.yaml` | provider/模型名/单价/重试与 QA 阈值（初始值） |
| `checklists/gates.yaml` | 9 个关口的检查清单（red/yellow lines） |
| `prompts/*.md` | 10 个提示词模板：9 个阶段 / 预检 + `assistant.md`（对话助手的 JSON 协议与工具说明） |
| `schemas/*.schema.json` | 22 个产物 JSON Schema（由 `scripts/export_schemas.py` 生成，测试保证同步） |
| `scripts/export_schemas.py` | 重新导出 schema |
| `examples/demo-short/` | `sakuga demo` 生成的三 cut、12 秒离线样例项目（含占位 mp4、氛围与 BGM/SE 帧线索） |
| `web/` | Web 工作台前端（React 19 + Vite + TypeScript，无 UI 库/无 CDN；构建产物 `web/dist/` 由 FastAPI 托管） |
| `research/` | 5 份调研原始报告 + 完整性批评（docs/01/03/05/07/99 的底稿） |
| `tests/` | 103 个测试：状态机、律表、schema 同步、端到端、返修回路/reopen、视觉预检、素材提取、CLI、Web API、AI 助手、联网搜索、Provider 设置 |

## 3. 引擎的一步（`Engine.run`）

引擎是确定性循环：每次迭代按顺序尝试四类动作，任何一个成功就进入下一轮；全部失败说明管线停在人工关口/已完成，退出循环并写 `logs/runs.jsonl`。

```
loop:
  1. _step_episode()         # 运行一个可运行的剧集级自动阶段（见 state.episode_runnable）
  2. _ensure_instantiated()  # Gate A + Gate B 都通过后，按分镜创建 cut 状态
  3. _step_auto_approve()    # 仅 --auto-approve：自动通过待评审关口（记录 auto_simulated）
  4. _step_cut()             # 按 cut 顺序，运行一个可运行的 cut 阶段
  none of the above -> break
```

阶段函数执行前后：`episode_start/cut_start`（校验"可运行"并置 `running`）→ 执行 → `episode_finish`（置 `done`，若该阶段有关口则置 `awaiting_review`；不记 attempts）/ `cut_finish`（置 `done`、`attempts+1`、关口 `awaiting_review`）。若阶段抛异常，状态回滚为 `pending/rework`，异常继续抛出（不吞错）。

**调度顺序**：当前实现按「剧集前期 → 实例化 cuts → 逐 cut 顺序走完 C1–C6」执行（确定性、便于演示与测试）。阶段之间的真实依赖关系（如 C5 背景只需 Gate C）已在 `cut_runnable` 中建模，可无改动地替换为 cut 间并行调度器（见 §9）。

## 4. 状态机（`state.py`）

### 4.1 剧集级

阶段（`EPISODE_STAGES`）：`source_analysis → adaptation → screenplay → storyboard / design → assembly`
关口（`EPISODE_GATES`）：`source`、`script`、`storyboard`（Gate A）、`design`（Gate B）、`final`（Gate F）

| 阶段 | 可运行条件 | 完成后 |
|---|---|---|
| `source_analysis` | `pending/rework` | 阶段 `done`；`gates.source = awaiting_review` |
| `adaptation` | `gates.source == approved` | `done` |
| `screenplay` | `stages.adaptation == done` | `done`；`gates.script = awaiting_review` |
| `storyboard` | `gates.script == approved` | `done`；`gates.storyboard = awaiting_review` |
| `design` | `gates.script == approved` | `done`；`gates.design = awaiting_review` |
| `assembly` | cuts 已实例化且全部 `approved` | `done`；`gates.final = awaiting_review` |

- `approve(gate)`：仅当 `awaiting_review`；`design` 通过时 `lock_assets()` 把所有资产置 `locked`；`final` 通过时所有 cut 置 `locked`。
- `request_changes(gate)`：

| 关口 | 目标 | 重置效果 |
|---|---|---|
| `source` | `source_analysis` | 其下游全部 `pending`；`script/storyboard/design/final` 重置；清空 cuts |
| `script`（默认） | `screenplay` | `storyboard/design/assembly` 重置；`storyboard/design/final` 重置；清空 cuts |
| `script` + `target_stage=adaptation` | `adaptation` | 同上，`adaptation=rework`、`screenplay=pending` |
| `storyboard` | `storyboard` | `assembly`、`final` 重置；清空 cuts（design 保留） |
| `design` | `design` | `assembly`、`final` 重置；清空 cuts（storyboard 保留） |
| `final` | `assembly` | `assembly=rework`、`final=none`（cuts 保持 approved） |

### 4.2 Cut 级（DAG）

阶段（`CUT_STAGES`，也是调度顺序）：`layout → genga → background → douga → finish → composite`
关口（`CUT_GATES`）：`layout`（Gate C）、`genga`（Gate D）、`cut`（Gate E）

依赖（触发条件）：

```
layout      : 无
genga       : layout done 且 gates.layout == approved
background  : layout done 且 gates.layout == approved
douga       : genga done 且 gates.genga == approved
finish      : douga done
composite   : finish done 且 background done
```

关口映射：`layout→Gate C`、`genga→Gate D`、`composite→Gate E`；阶段完成时对应关口自动变 `awaiting_review`。

**打回与失效**（`cut_request_changes`）：

| 评审关口 | `target_stage` | 置 `rework` | 置 `pending`（下游） | 关口变化 |
|---|---|---|---|---|
| `layout` | `layout` | layout | genga, background, douga, finish, composite | `layout=changes_requested`；`genga=none`；`cut=none` |
| `genga` | `genga`（默认） | genga | douga, finish, composite | `genga=changes_requested`；`cut=none`（background 保留） |
| `genga` | `layout` | layout | 其余全部 | `layout=changes_requested`；`genga=none`；`cut=none` |
| `cut` | 默认 `composite` | composite | — | `cut=changes_requested` |
| `cut` | `finish` | finish | composite | `cut=changes_requested` |
| `cut` | `background` | background | composite | `cut=changes_requested` |
| `cut` | `douga` | douga | finish, composite | `cut=changes_requested` |
| `cut` | `genga` | genga | douga, finish, composite | `genga=changes_requested`；`cut=changes_requested` |
| `cut` | `layout` | layout | 其余全部 | `layout=changes_requested`；`genga=none`；`cut=changes_requested` |

- 当 `layout`/`genga` 因下游打回而重跑后，对应关口重新变 `awaiting_review`（需要再次通过 Gate C/D 才能流向后续阶段）。
- `reworks[gate] += 1`；`attempts[stage]` 记录该阶段总执行次数；cut 级产物版本号 `version = next_version(path)`（即旧版本+1），并同时写 `<stem>_v{n}.json` 不可变副本与 `v{n}_*.png`，旧版本可解析、便于对比。剧集级前期产物没有 `version` 字段，重跑原地更新，只有 `episode.reworks[gate]` 计数。
- **重新打开已通过关口**：`episode_request_changes` / `cut_request_changes` 接受 `reopen=True`（CLI `--reopen`）：允许在关口为 `approved` 时走同一套失效逻辑；`final` 被打回时会把所有 cut 解锁（`locked=False`），`cut.locked=True` 仍拒绝任何变更。
- **cut 打回使全片剪辑作废**（`Engine.request_changes_cut_gate`）：若 `assembly` 为 `done` / `running` 或 `gates.final == awaiting_review`，同时把 `assembly` 置 `rework`、`final` 归零（`none`）——Gate F 不能用旧的 `episode.mp4` 通过；该 cut 修好并通过 Gate E 后，下一次 `Engine.run` 会重新执行 `assembly`（重新剪辑 + 全片 QC + 台词时间表）并回到 Gate F 待审。
- **`target_stage` 校验**：`episode_request_changes` 中 `script` 只接受 `adaptation` / `screenplay`，其它剧集关口不接受 `target_stage`；`cut_request_changes` 中 `layout` 只接受空 / `layout`，`genga` 接受空 / `genga` / `layout`，`cut` 接受空或任意 `CUT_STAGES`；非法值在修改任何状态之前抛 `InvalidTransition`（Web → 409）。
- `cut.locked == True` 后任何 `start/approve/request_changes` 都会抛 `InvalidTransition`。

### 4.3 查询函数

- `episode_runnable(ep)` / `cut_runnable(cut)`：当前可自动运行的阶段（按规范顺序）。
- `episode_awaiting_gates(ep)` / `cut_awaiting_gates(cut)`：等人工评审的关口。
- `cuts_can_run(state)`：Gate A 与 Gate B 均通过且 cuts 已实例化。
- `next_pending_action(state)`：给 CLI/看板的人话提示（"等待人工评审: Gate D 原画审 (gate=genga)" 等）。
- `episode_is_complete(state)`：`assembly done` + `gates.final == approved` + 所有 cut `locked`。

## 5. Provider 层

### 5.1 接口（`providers/base.py`）

```python
class Provider(ABC):
    def llm_json(self, req: LLMRequest) -> LLMResult          # 结构化 JSON 任务
    def generate_image(self, req: ImageRequest) -> ImageResult  # 写入 req.out_path
    def inspect(self, req: VisionRequest) -> VisionResult     # 视觉预检（checks → passed）
```

`LLMRequest(task, payload, prompt, schema_name)`；`LLMResult(data, provider, model, usage, cost_usd)`；`ImageRequest(kind, label, prompt, out_path, width, height, refs, seed, meta)`；`ImageResult(files, provider, model, usage, cost_usd)`。阶段函数只依赖这些 dataclass，不 import 具体实现。

Provider 选择：`--provider mock|openai` 或环境变量 `SAKUGA_PROVIDER`（默认 `mock`）。

### 5.2 MockProvider（离线，`providers/mock.py` + `mock_art.py`）

- 识别内置 demo（`project_id == "demo-short"` 或标题《风铃与旧车站》）时返回 `demo.py` 中手写的完整场景数据（原作解读、故事圣经、剧本、3 cut 分镜、角色设定、美术设定、关键姿态）。
- 其他项目返回**模板化占位结构**（从 project/logline/已有产物推导），足以走完整个状态机，但不代表质量。
- `generate_image` 按 kind 画占位图（Pillow）：layout（纸面+蓝线+透视+人物框）、genga/douga（线稿式人物）、finish（纯色角色 RGBA 透明层）、background（far 天空/山、mid 月台与屋檐、fg 风铃三图层）、character_sheet（三视图/表情）、art_board（场景概念板）。
- `inspect` 永远返回通过（`"mock provider：离线占位检查（未真正看图）"`）。
- 所有调用 ledger `cost_usd=0`、`usage` 里记录次数（images/input_tokens=0 等）。

### 5.3 OpenAIAstraProvider（参考适配器，`providers/openai_astra.py`）

> ⚠️ 未在离线测试中调用，也未对真实 API 回归验证；参数名/响应结构以你账号对应的官方 API 文档为准。

- 配置（`providers/settings.py::resolve_openai`，读取顺序高 → 低）：① 网页「API 接入」保存的本机 `config/providers.local.json`（已 gitignore，只由 `PUT /api/providers/openai` 写入，接口只回显掩码）→ ② 环境变量 `OPENAI_API_KEY`（必需）/ `OPENAI_BASE_URL` / `SAKUGA_LLM_MODEL` / `SAKUGA_VISION_MODEL` / `SAKUGA_IMAGE_MODEL`，仓库根目录 `.env` 会在首次解析时自动读入（`setdefault`，不覆盖真实环境变量）→ ③ `config/pipeline.yaml` 的 `providers.openai`（`base_url`、`api_key_env`、`gpt-6.3-astra` / `gpt-image-2.6`）。`视觉模型` 未显式设置时跟随 LLM 模型（保存值或 env 的 `SAKUGA_LLM_MODEL`）。`get_provider("openai")`、`OpenAIAstraProvider(...)` 的显式参数优先于以上全部；Web/CLI/引擎/助手共用同一解析。
- `llm_json`：POST `/responses`，把 `req.prompt` + `payload` JSON 作为 `input_text`，解析返回文本为 JSON（兼容 `output_text` 便捷字段与 `output[].content[].text`）。
- `generate_image`：POST `/images/generations`，按宽高比映射到 API 尺寸（1024²/1536×1024/1024×1536），下载 b64/url 后用 Pillow 归一化到请求分辨率；`finish` 保留 RGBA。
- `inspect`：POST `/responses`，`input_image` 以 data URL 传入图像 + 检查问题，解析 JSON。**注意**：当前实现中 `req.images` 需为绝对路径才会被内联（阶段里传的是绝对路径）。
- 成本：按 `config/pipeline.yaml` 的单价与返回的 `usage` 估算；无 usage 时为 0（账单以官方为准）。
- 产物完全一致：阶段函数不知道用的是 mock 还是 openai。

**新增 Provider**：实现 `Provider` 三个方法；在 `providers/__init__.py::get_provider` 注册名字；即可被 `--provider` 使用。若任务/模型协议不同，在 provider 内部做映射即可。

## 6. 阶段实现要点

### 6.1 前期（`stages_episode.py`）

| 阶段 | 主要动作 | 写出的文件 |
|---|---|---|
| `source_analysis` | `llm_json("source_analysis")`，传入项目规格 + 原作预览（`read_source_preview` 拼接文本类源文件） | `analysis/source_analysis.json` |
| `adaptation` | `llm_json("adaptation")` → 同时构造 `StoryBible` + `SeriesPlan` | `bible/story_bible.json`、`bible/series_plan.json` |
| `screenplay` | `llm_json("screenplay")` | `episodes/ep01/screenplay.json` |
| `storyboard` | `llm_json("storyboard")`，`fps` 取项目规格；模型校验 cut 时长之和 | `episodes/ep01/storyboard.json` |
| `design` | 每个角色一次 `llm_json("character_design")` → 生成 3 张三面图 + 3 张表情（`character_sheet`）；`llm_json("art_bible")` → 每个 location 一张美术板（`art_board`）；登记 registry（character/location/style 资产） | `assets/registry.json`、`assets/characters/<id>/sheet.json` + `v{n}_*.png`、`assets/art/art_bible.json` + `artboard_<loc>.png` |
| `assembly` | 读分镜与每个 cut 的 `composite.json` → `EditList` → `ffmpeg concat`（若可用）→ `episode.mp4`；代码 QA（cut 数、总帧数、全部 approved、视频编码、ffprobe 帧数/分辨率） | `episodes/ep01/edit/edit_list.json`、`episode.mp4`、`episode_qc.json` |

`lock_assets()` 在 Gate B `approve` 时由引擎调用：把 registry 中所有资产状态置 `locked`。

### 6.2 Cut 阶段（`stages_cut.py`）

| 阶段 | 主要动作 | 产物 |
|---|---|---|
| **C1 Layout** | `llm_json("layout")` → `LayoutPlan`（camera/subjects/**render_subjects**/background_notes/prompt）→ `checked_image(kind="layout")` → `layout.json` + `layout_qa.json` | `cuts/C001/layout/layout.json`, `layout_v{n}.png`, `layout_qa.json` |
| **C2 Genga** | `llm_json("genga")` → `cadence` + `key_poses`（at_sec→帧网格规范化）→ 每个关键帧生成 `v{n}_G{i}.png`；**`_build_timesheet` 生成覆盖全时长的简化律表**（见下；高级 timing 记号未支持）→ `genga.json` + `timesheet.json` + `genga_qa.json` | `cuts/C001/genga/…` |
| **C3 Douga** | 读律表 character 层：`G*` 复用原画文件；其余 in-between 占位引用（`I000-024-01` …）逐张生成 `v{n}_I….png`（占位=确定性插值；真实部署换插值/模型/人）；图像请求带 `genga.refs`（含 layout 图/设定图）；`douga.json`（每张 drawing 的 frames/source）+ `douga_qa.json`；失败记 `interp_failures` | `cuts/C001/douga/…` |
| **C4 Finish** | 为 `douga.drawings` 每张生成彩色合成层（`finish`）：角色 `palette`+`line_color`、`art_bible.style_guide` 注入 prompt/metadata，refs=设定图；`finish.json`（`LayerFile(role="combined")`）+ `finish_qa.json` | `cuts/C001/finish/…` |
| **C5 Background** | 读 `art_bible` 的 location 调色板（若提供 `palette_by_time[cut.time_of_day]` 则用色変え palette）与已通过 layout（`background_notes`、`version`、layout PNG 作 refs）；为 `far/mid/fg` 三层各生成一张背景（`checked_image` 预检，refs=layout+美术板）；`reuse_of` 时复用指定 cut 的背景（来源缺失则显式报错）；`background.json` 含 `layout_version` | `cuts/C001/background/background.json` + `v{n}_{far,mid,fg}.png` + `background_qa.json` |
| **C6 Composite** | 组 `RenderPlan`（fps/分辨率/时长/character layer/camera_keys/转场/`subtitle_mode`）→ `render.render_cut`：展开律表逐帧合成 → `frames/f0000.png…` → ffmpeg 编码 `cut.mp4` → `composite.json` + `composite_qa.json` | `cuts/C001/composite/…` |

> 版本化：上述 cut 阶段的 JSON 通过 `write_versioned_json` 同时写 latest 与 `<stem>_v{n}.json`；`design` 的 `sheet.json`、`artboard_<loc>_v{n}.png` 同样版本化。`assembly` 额外写 `edit/dialogue_timing.json`（按 EditList 换算的全集绝对帧台词表）。

#### 律表构造（`_build_timesheet`）

- **character 层（layer_id `A`）**：设关键帧序列 `k0 < k1 < … < kn`（帧号）、コマ打ち `cadence`：
  - 对第 i 个关键帧 `k_i`，段终点 `seg_end = k_{i+1}`（最后一个为 cut 末帧）：
    - 中间段 `seg = seg_end - k_i`，`n_cells = ceil(seg / cadence)`；
    - 第 1 格 `G{i+1}` 从 `k_i` 起 `hold = cadence`（若整段仅 1 格则 `hold = seg`）；
    - 其余格为中割占位引用 `I{k_i:03d}-{seg_end:03d}-{j:02d}`，每格 `hold = cadence`，最后一格吸收余数；
    - 最后一个关键帧之后：`G{last}` 一格拉满到 cut 末尾。
  - 因此律表在 C2 就**完整覆盖整段时长**（`Timesheet._check_layer_coverage` 强制每层无缝隙/无重叠覆盖 `duration_frames`），C3 只需按引用补齐中割文件。
- **background 层**：`[drawing_ref="BG", start=0, hold=duration]`。
- **dialogue[]**：`timing_hint` 形如 `2.5s–4.0s` → 帧号区间；无 hint 则按字数估时并顺序排布；保留 `kind`（dialogue/monologue/narration/sfx）与 `on_screen`；**超出 cut 帧数/起点非法直接抛错**（不静默截断）。
- **camera_keys[]**：由 `cut.camera_move` 生成：`TU`(1.00→1.10)、`TB`(1.10→1.00)、`PAN`(zoom 1.06, x ±3% 画宽)、`TILT`(zoom 1.06, y ±2% 画高)、其他静止（1.0）。
- `exposure_summary`：`summarise_cadence` 给出主体 hold 长度（如 “3-frame hold (3コマ打ち相当), 24 fps”）。
- **限制**：当前每 cut 只有一个角色层 `A` 与单一 `cadence`，中割等间隔铺满；不支持 タメ・ツメ、逆シート、空セル、Re、混拍、多角色层（M2 TODO）。

#### 自动预检（`StageContext.checked_image`）

1. `provider.generate_image(req)` → 记录 ledger；
2. `provider.inspect(VisionRequest(images=生成图, reference_images=req.refs 解析后的绝对路径, checks=[...]))` → 记录 ledger；
3. **fail-closed**：请求的每个 check 必须由 VLM 返回且通过；缺失/不通过（error 级）则 `seed += attempt` 重试（重试上限 `project.budget.max_image_attempts_per_asset`，默认 4）；
4. 返回最终 `ImageResult` 与 `AutoQAReport`（`passed` + `checks[]`）。最终仍失败也不阻断状态机，报告随产物落盘，由人工关口决定。

使用 `checked_image` 的阶段：`layout`（3 项：分镜服从/透视地平线/人物比例站位）、`genga`（3 项：服从 layout/on-model/线稿可中割；refs=layout 图+设定图）、`background`（2 项：符合美术设定/图层分离；refs=layout 图+美术板）。`douga`/`finish`/`character_sheet`/`art_board` 直接 `ctx.image` + 代码 QA（文件可读、覆盖完整）；`design` 的三面图以 front 为首张、后续视图/表情把 front 作为 `refs`（链式参考）。

> 参考图接线现状：`ImageRequest.refs` 已贯穿阶段请求、`checked_image` → `VisionRequest.reference_images`；mock 忽略 refs。`OpenAIAstraProvider` 目前只把 refs 文件名写进 prompt metadata，**尚未用图像输入/编辑接口真正条件生成**（M1 TODO），因此一致性仍主要靠文本 prompt + 人审。

## 7. 本地渲染器（`render.py`）

`render_cut(project, cut_id, plan, episode_id, encode=True)`：

1. 读 `timesheet.json`、`finish.json`、`background.json`；`expand_character(ts, plan.character_layer_id)` 得到逐帧 drawing_ref。
2. 背景层按 `far → mid → fg` 叠放（RGBA），每层用 `camera_at(keys, frame)` 线性插值 `(zoom, x, y)`，位移倍率 = **1 + parallax**（far 0 → 1.0×；mid 0.25 → 1.25×；fg 0.60 → 1.6×）。`_camera_view` 实现：按 zoom 放大后居中裁剪 W×H 窗口，再平移 `dx, dy`（钳制在画面内；zoom≤1 时无法平移，所以 PAN/TILT 的 camera_keys 带 1.06 余量）。
3. 角色层：`finish` 的 combined 图层（RGBA）同样做 camera 变换后 alpha 合成。
4. 台词字幕：仅当 `RenderPlan.subtitle_mode == "burn_in"`（默认：样片/预览）时，`ts.dialogue` 生效帧在画面底部居中绘制（白字黑描边，字体自动找 `C:/Windows/Fonts/msyh.ttc` 等）；正式母版应设 `"none"`，把台词交字幕/音声轨（当前 CLI 尚未暴露切换参数，属 M2 TODO）。
5. 转场：`transition_in/out` 为 `fade_in`/`fade_out` 时首/尾 `min(12, duration//4)` 帧做黑场渐入渐出；`dissolve`/`wipe` 等当前不做（文档中为预留）。
6. 逐帧写 `composite/frames/f{frame:04d}.png`（先清掉旧的 `f*.png`）。
7. `encode=True` 且存在 `ffmpeg` 时：先删除旧的 `composite/cut.mp4`，再 `ffmpeg -y -framerate {fps} -i frames/f%04d.png -c:v libx264 -pix_fmt yuv420p -crf 20 cut.mp4`；成功后复制为 `cut_v{n}.mp4`（`CompositeArtifact.output_video` 指向版本化副本）；编码失败/缺 ffmpeg 时 `output_video=""`，帧序列保留；`run_composite` 把编码失败记为 error 级 check（仅无 ffmpeg 时为 warning）。
8. `assembly` 用 `concat_videos`（`-f concat -safe 0`，libx264 重编码）生成 `episode.mp4`；只接受 `comp.output_video`（不回退到计划路径，避免旧视频）；`probe_video` 用 `ffprobe` 回读帧数/分辨率做 QC。

**当前限制**：不做溶解/划像/叠化、运动模糊、2.5D 深度视差、多角色独立图层（角色层只有单层 `A`）；相机变换仅 zoom+平移；渲染速度由 Pillow 逐帧决定（demo 288 帧 1280×720 约 20 秒，含 3 次 cut 编码与全部阶段）。这些在真实整集部署时应换为 Blender/After Effects/Remotion/Nuke 类后端——`RenderPlan` 与帧序列契约不变。

## 8. 账本 · 评审 · 运行日志

- `logs/ledger.jsonl`（`LedgerEntry`）：`created_at, episode_id, target_id, stage, provider, model, kind∈{llm,image,vision,render,human}, units{}, cost_usd, note`。`report.py` 按 kind/stage 汇总成本、调用数、images/inbetweens/frames 等 units。
- `reviews/reviews.jsonl`（`ReviewRecord`）：`review_id`（R0001… 顺序）、`gate`、`target_type`（episode/cut）、`target_id`、`decision`（approve / request_changes）、`reviewer`、`reviewer_role`、`notes`、`corrections[]`（severity/region/drawing_ref/instruction/target_stage）、`target_stage`、`artifact_version`（cut 关口自动记录所审的 layout/genga/composite 版本）、`auto_simulated`、`created_at`。
- `logs/runs.jsonl`：每次 `Engine.run` 的摘要（`finished_at`、`steps_this_run`、`complete`、`next`、`stage_actions`、`gate_actions`、`cuts_created`）。
- `report.py` 指标：`targets_reviewed`（被评审的 gate×target 去重数）、`first_pass_approvals`（首次决策即 approve 的对象数）、`first_pass_rate`、`changes_requested`（总打回次数）、每 cut 的 attempts/reworks、`stage_attempts`。

## 8.1 Web 工作台与 AI 对话端口（`src/sakuga/web/` + `editing.py` + `assistant.py` + `web/`）

**分层**：`web/app.py`（FastAPI 路由 + pydantic 请求体 + 统一错误格式 + `web/dist` SPA 回退）→ `web/service.py::Workspace`（项目发现、锁、job、读接口）→ **`editing.py`**（在线编辑窗口与 AI 修图 / 设定补丁原语，Web 与助手共用）→ 原有 `Engine` / `state.py` / `project.py` / `validate.py` / `report.py`。**没有任何状态迁移或产物逻辑在 web 层重复实现。**

```
浏览器 (React SPA · 左侧「工作顺序」1→6 · 右上 AI 助手)
   │  fetch /api/*
   ▼
FastAPI app.py ── WebError → {"detail"} ；422 / 409 / 404 / 403 / 413
   ▼
Workspace (service.py)  ──────────────┐
   ├── discover()    examples/ + projects/                │
   ├── 每项目 Lock    upload / patch 分镜·设定·制作信息 /   │
   │                 review / chat / apply / submit / run  │
   ├── ThreadPoolExecutor(2)  run job → /api/jobs/{id}     │
   ├── 读接口        overview / cuts / cut_detail / docs / design / frame_context / reviews / ledger / runs / report / validate
   ├── 在线编辑      → editing: storyboard_editable / patch_storyboard_cut / submit_storyboard
   │                          design_editable / patch_character_sheet / patch_art_bible / submit_design
   ├── 对话端口      → assistant.respond / apply_proposal / dismiss_proposal
   │                   ├── 工具：web_search（websearch.py：DuckDuckGo HTML → 360）
   │                   ├── 提案：patch_storyboard_cut / patch_character_sheet / patch_art_bible（base_sha 过期保护）
   │                   └── 修图：retouch_genga / regenerate_layout / retouch_finish / regenerate_background / rerender_composite / retouch_character_images
   └── 文件          仅项目根内相对路径（resolve + relative_to 校验）
```

**工顺模型（前端 `workorder.ts`）**：把状态机翻译成人干活的顺序——`读原作 (G1)` → `定改编、写剧本 (G2)` → `画分镜 (Gate A)` → `定设定 (Gate B)` → `作画 (逐 cut Gate C/D/E)` → `編集・终审 (Gate F)`。步骤状态由 `episode.stages/gates + cut.stages/gates` 推导（`ready / awaiting / changes / done / locked / blocked`）；`currentStepId()` 决定打开项目落在哪一步（有待审 → 第一处待审；否则已打回 → 可生成）；`nextActionableStep()` 给「下一步」按钮；`episodeRunnable` / `cutRunnable` 复刻 `state.py` 的门槛判断用于「下一步：生成…」提示。`WorkView.tsx` 每一步一页（步骤头 + 内联 `GateDock` 审稿条 + 该步产物），`CutWorkspace.tsx` 的 `CutNowBar` 显示当前 cut 该做什么；`App.tsx` 的「通过并进入下一步」= `POST /reviews(approve)` → `POST /run` → 轮询 job → 跳到新的 `currentStepId`。

**AI 对话端口（`assistant.py`）**：对话与提案持久化在 `<project>/logs/chat.json`（`write_json` 原子写，不进入 `state.json`）。`respond(project, message, context, provider)`：
1. 组装上下文包（项目规格、待审清单、cut 列表、编辑窗口、当前分镜 / 所选 cut 的产物与设定摘要）；
2. **mock** → `_mock_plan` 中文模式解析；**openai** → `Provider.llm_json(task="assistant")` + `prompts/assistant.md` 的 `{reply, actions, suggestions}` 协议（≤2 轮，工具结果回传后总结；LLM 用量记 `assistant/llm` 账本；失败自动降级到 mock 并注明）；
3. `_execute_tool` 执行：`web_search`（真实联网，失败降级为错误事件）；三个修改类工具只生成**提案**（含 diff 与目标文件 `base_sha`），用户 `apply` 时才真正调用 `editing.patch_*`；`retouch_image` 立即调用 `editing.retouch_*` 并返回改前 / 改后文件、版本与 QA；
4. 修图 / 打回后重审：若目标 gate 是 `changes_requested`，`editing` 会把对应 stage 置回 `done`、gate 置回 `awaiting_review`（下一次 `Engine.run` 不会重跑覆盖）；若重新合成失败，则把 `composite` 置 `rework` 并把待审的 `cut` gate 降为 `changes_requested`；
5. 校验边界：已通过 / 已锁定不能改；Gate E 打回时只放行被打回对象对应的修图；`_dialogue_timings` 预检台词时机；角色 id 正则防路径穿越；`style_guide` 部分合并。

**前端**（`web/src/`）：无路由库、无状态库、无 UI 库；`App.tsx` 管壳 / 工顺路由 / 作业轮询 / 助手状态，`workorder.ts` 工顺推导，`WorkView.tsx` 步骤页与内联审稿，`CutWorkspace.tsx` + `TimesheetGrid.tsx` 逐帧工作台，`AssistantPanel.tsx` 聊天面板（修图卡 / 方案卡 / 搜索卡），`PreprodView.tsx`（`DocPanel`）文档面板 + 上传承接 + 分镜编辑，`FlowGraph.tsx` 手写 SVG 节点图（全局流程图，次要视图），`LogsView.tsx` 汇总校验与日志；主题 token 全在 `styles.css`（浅色暖纸 / 深色墨蓝，跟随系统或手动切换并存 `localStorage`）。

**并发与一致性**：单进程内存 job 表 + 每项目非阻塞锁；写操作（含 chat 一次对话内的搜索 / 修图）串行，读操作不加锁；`write_json` 原子替换；`run` 失败由引擎回滚 stage 并在结果里返回错误文本。**边界**：无鉴权、无多用户、无 WebSocket（轮询）、单 worker；详见 [`docs/09_web_tool.md`](09_web_tool.md) §11。

## 9. 扩展到真正的并发/整集生产

骨架刻意保持单进程、按 cut 串行，以便确定性测试。真实整集（约 300 cuts）时，建议在**不改状态机与阶段函数**的前提下替换/包裹 `Engine`：

- **并行**：`cut_runnable(cut)` 已给出每个 cut 的可运行阶段集合；可把 `(cut, stage)` 塞进任务队列（Celery/RQ/云函数），按 cut 并发 fan-out；`Engine` 的 `_step_cut` 替换为队列派发 + 回调推进状态机。Gate C/D/E 的 `wait_condition` 可用 Temporal 的 signal 或 DB 轮询实现。
- **持久化**：`state/state.json` 原子写（当前直接写；生产可改临时文件 + `os.replace`）；`ProjectState` 本身可序列化，天然支持断点续跑（重启后 `Engine(project)` 从状态文件继续）。
- **资产库**：当前资产=项目目录内的文件 + registry；生产可换内容寻址存储（sha256→对象存储）+ manifest（provenance/prompt/seed/refs 的 hash）。
- **并发写**：`ledger.jsonl`/`reviews.jsonl` 为 append-only；并发 worker 时应改为每事件独立文件或中心 DB。
- **真实插值/上色/合成**：把 `run_douga` 的占位生成替换为插值/生成模型服务（失败帧进 `interp_failures`，触发 C2 补关键帧或人工回退）；`run_finish` 换为分割/铺色流水线；`render.py` 换为 Blender/AE/Nuke 脚本后端（`RenderPlan → 渲染后端`）。
- **预算**：`ctx.checked_image` 已有重试循环；生产可在 `Engine` 增加每 cut/每阶段预算上限与降级策略（低质量预览→定稿，先跑 512 预览再 1080 定稿）。

## 10. 测试与验证

```powershell
cd D:\Projects\sakuga
.\.venv\Scripts\python.exe -m pytest -q          # 103 passed
.\.venv\Scripts\sakuga.exe demo --force          # 离线 demo：24 阶段动作 + 14 关口动作，产出 12s mp4
.\.venv\Scripts\sakuga.exe validate examples\demo-short
.\.venv\Scripts\sakuga.exe report examples\demo-short
```

| 测试文件 | 覆盖 |
|---|---|
| `tests/test_state_machine.py` | 剧集/ cut 状态机全部迁移、依赖门槛、各 target_stage 打回失效、genga 关口回溯 layout、`reopen`、locked、Gate F 锁片/解锁 |
| `tests/test_timesheet.py` | コマ打ち展开、余数吸收、单关键帧、律表缺口/覆盖校验、相机插值（PAN ±3%）、台词时间/类型/溢出 |
| `tests/test_models_validation.py` | Storyboard `reuse_of` 顺序/存在性、总帧数=Σcuts、fps 枚举、CutDialogue/panel 默认值 |
| `tests/test_checked_image.py` | refs→reference_images 透传、fail-closed（缺 check 判失败）、重试 seed 递增、账本记录 |
| `tests/test_sources.py` | docx/txt 文本提取、预览截断提示、二进制素材标注 |
| `tests/test_schemas.py` | `schemas/` 与 `models.py` 完全同步、schema 为合法 JSON Schema |
| `tests/test_pipeline_e2e.py` | 手工评审全流程产物齐备、layout 打回重跑（版本/JSON 副本/attempts/指标）、Gate E 打回 `finish`、genga 反馈注入、design 回滚版本化、storyboard 打回重建 cuts、`reopen` 全链路、目标时长校验、validate 媒体检查、GBK 控制台、CLI init/status/run/report/validate |
| `tests/test_web_api.py` | Web 后端（FastAPI TestClient，临时工作区）：健康/关口元数据、项目创建校验（含 4K 3840×2160 通过与越界 422）、项目锁 409、评审必填与错误码、`target_stage` 校验、打回 + corrections、在线分镜编辑白名单/总帧数/cue 越界/台词时机、打回后编辑 + 提交复审（幂等）、Gate A 锁定后 409、重新打开再编辑、素材上传、文档与设定读取、cut 实例化、制作信息、帧上下文（氛围/SE/BGM；未知 cut 与穿越式 id → 404）、Gate C/D/E 评审/打回/重跑/重新打开、Gate F 待审时打回 cut 使 assembly/final 作废并在修好后重跑 assembly、Gate F 锁定与解锁、报表/账本/评审列表、validate 失败上报、文件越界、SPA 回退 |
| `tests/test_assistant.py` | 13 项，AI 对话端口：对话持久化/校验/清空；分镜（单 cut + 带 `also` 的多 cut 时长补偿，`PATCH /storyboard/cuts` 原子性）、角色、美术设定提案（生成、应用、放弃、重复应用 409、`base_sha` 过期 409、Gate 关闭后 409、`style_guide` 部分合并、registry prompt 同步）；原画单张 / Layout / 背景（含 `reuse_of` 兼用联动：已通过 409、打回后标记兼用 cut 并刷新重合成）/ 仕上（G 引用在仕上阶段路由到仕上；上下文 `drawing_ref` 只用于原画）/ 合成 / 角色设定图修图（`_ai{k}` 文件、QA 按原画替换且可在 QA 文件空白时重建、打回后自动重审且引擎不重跑、Gate 打回对象匹配、合成失败保护）；mock 规划器（空白宽容、BGM ≠ 氛围、中文景别别名、无修改意图 / 文字字段不误触发修图、多 cut 反问）；联网搜索工具（桩）；真实 provider 降级（**不执行修图**）与 LLM JSON 工具协议 + 账本 |
| `tests/test_websearch.py` | DuckDuckGo HTML / 360 搜索结果解析（丢弃 `javascript:` 等非 http(s) 链接）、DDG 被拦截时回退 360、查询清洗与永不抛异常 |
| `tests/test_provider_settings.py` | 「API 接入」：`GET/PUT/DELETE /api/providers/openai` + `/test`；本地文件 > env/.env > pipeline.yaml 优先级；Key 只回显掩码不回传明文；字段校验与不落盘；测试连接的表单覆盖 / 错误打码 / 无 Key 提示；`.env` 加载不覆盖真实环境变量；`parse_dotenv` / `mask_secret` |

## 11. 当前实现边界（诚实清单）

| 能力 | 现状 |
|---|---|
| 离线全流程（P1→Post） | ✅ 可跑，`sakuga demo` 产出 3 cut / 12s 占位 mp4 |
| 状态机 + 关口 + 打回失效 + `--reopen` + 版本/attempts | ✅ 实现并有测试（cut 级 JSON/PNG 版本化；剧集级前期产物无 version、原地更新） |
| 真实模型接入 | ⚠️ `OpenAIAstraProvider` 为参考实现，未对线上 API 回归；**refs 尚未作为图像输入真正发送**（只写进 prompt metadata）；prompt 模板已备 |
| 原作素材接入 | ⚠️ 离线仅提取 `.txt/.md/.docx`；PDF/漫画页/图片不自动读（preview 显式标注）；长文预览 12k 字符截断并标注。**页级 VLM/OCR 读取与长文 map-reduce 是 M1 TODO** |
| 占位图质量 | 仅示意（简单几何/色块人物），不代表成片美术；真实结果取决于接入的图像模型 |
| 中割（插值） | 占位为逐张生成；真实插值/失败回退仅预留 `interp_failures` 字段与协议 |
| 律表（タイムシート） | 简化模型：单角色层 `A`、每 cut 单一 cadence、等间隔中割；不支持 タメ・ツメ/逆シート/空セル/Re/混拍/多角色层（M2 TODO） |
| 上色/分层 | 占位 `finish` 为单层 combined；线/色/影分层字段已建（`LayerFile.role`），未自动拆分；`palette_checked` 仅表示文件可读；无分 cut 色指定表（`palette_by_time` 仅用于背景选色） |
| 分镜画面 | `CutSpec.panel_file` 字段预留，未生成絵コンテ面板/イメージボード（Gate A 目前只审结构化 cut 表；M2 TODO） |
| 设定补完 | 每角色固定 3 视图 + 3 表情（平静/微笑/惊讶）；`poses[]`、小物/服装变体/口型集/按分镜需求补设定未实现（M2 TODO） |
| 角色一致性 | 设定图作为 refs 已进入请求与视觉预检参数（见上）；真实适配器尚未用参考图条件生成；无 LoRA/身份相似度自动指标 |
| 局部返修 | `corrections` + `review_feedback` 注入布局/原画 LLM payload 与 douga/finish/background 图像 prompt；**整阶段重跑**，无按 drawing/region 局部重绘、未改原画复用、mask/inpaint（M1/M2 TODO）；`--correction` CLI 仅解析 `severity|drawing_ref|instruction` |
| 多角色同框 | 数据（`characters[]`/`subjects[]`）可多角色；**渲染仍按单角色层 A**，finish 用首个角色 palette（未分层） |
| 背景复用（兼用） | `reuse_of` 仅支持背景复用（校验指向更早 cut；源缺失报错）；整 cut 兼用/BANK 资产未实现 |
| 色変え | 可选 `LocationDesign.palette_by_time` 按 `time_of_day` 选背景 palette；角色侧无分 cut 色指定表 |
| 转场/字幕 | 仅 `fade_in`/`fade_out`；`dissolve/wipe/match_cut` 只进数据；`subtitle_mode` 默认 `burn_in`（样片预览），正式母版需设 `none`（暂无 CLI 开关） |
| 音声（配音/音效/BGM/口型） | 声音引擎未实现；`dialogue.kind/on_screen` + 帧区间 + `edit/dialogue_timing.json` 已备；分镜 `sfx_cues` / `bgm_cues`（帧区间、cue_id 跨 cut 连续、mood）已建模并进入律表与逐帧信息；口型轨、字幕轨、真实音频合成/混音未做 |
| 演出检查 / 原撮（animatic） | 未实现：Gate D 只有静帧+律表，首次看到节奏要等 Gate E；用 layout/genga+律表合成低清预览是 M2 TODO |
| 编排并发 | 单进程串行；`cut_runnable` 已就绪可替换调度；state 文件无并发锁 |
| 预算/重试限制 | 图像预检重试上限已接线；`max_rework_rounds_per_gate`、`candidates_per_asset`、`qa_thresholds` 仅统计/参考，不阻断 |
| 自动 QA 阻断 | 自动 QA 失败不阻断状态机（随产物落盘、由下一个关口人审）；`douga`/`finish` 无独立关口；`design` 不走 VLM 预检 |
| OTIO/EDL 导出 | 未实现；`EditList` 结构可映射 |
| Web 工作台 | ✅ 本机单机：FastAPI 后端 + React SPA，**按工作顺序 1→6 组织**（读原作 → 定改编、写剧本 → 画分镜 → 定设定 → 作画 → 編集・终审），每步内联审稿 + 下一步自动生成；Cut 逐帧工作台；在线编辑分镜（Gate A 窗口）与设定（Gate B 窗口）；「API 接入」弹窗（网页保存 API Key / Base URL / 模型 + 测试连接）；全局流程图；评审签章；记录校验；4K 预设；见 `docs/09_web_tool.md`。无鉴权、无数据库、无 WebSocket、无多用户协同；默认仅监听 `127.0.0.1` |
| AI 对话端口 | ✅ `logs/chat.json` + `/chat` 接口：离线规则助手（mock）与真实 LLM JSON 协议（openai 参考路径，失败自动降级）；工具 = 联网搜索（DuckDuckGo→360）+ 分镜 / 角色 / 美术设定提案 + 原画单张 / Layout / 背景 / 仕上 / 合成 / 设定图修图；全部受人工编辑窗口与「提案 → 应用」约束。⚠️ 真实模型修图在参考适配器下仍是文本 prompt 重新生成（refs 未作为图像输入发送，不支持按原图像素 edit）；设定补丁只写 sheet / art_bible（重跑 `run_design` 会以 story_bible 为源覆盖）；`chat` 请求期间持有项目锁 |
| 真实数据库/多机部署 | 未实现；JSON/JSONL 文件即数据源；job 表在内存 |
| 合规（AI 标识/C2PA） | 未内建；上线前需按发布地区要求补齐（见 08_roadmap） |
