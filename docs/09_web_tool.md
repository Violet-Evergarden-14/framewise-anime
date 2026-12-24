# 09 · Web 工作台（SAKUGA 作画工程台）

> 一套跑在本机的全栈工具：**FastAPI 后端** + **React/Vite 前端**。它按 STAFF 真正干活的顺序组织——
> **读原作 → 定改编、写剧本 → 画分镜 → 定设定 → 作画（逐 cut）→ 編集・终审**——
> 每一步页面里直接看产物、直接审、通过就进入下一步；右上角随时可以打开 **AI 助手（对话端口）**：
> 让它修图、改分镜 / 设定、或者上网查参考资料。

启动：`sakuga web`（默认 `http://127.0.0.1:8000`，自动开浏览器）。后端**不重写任何管线逻辑**：
所有状态迁移、校验、评审、生成都调用与 CLI 相同的 `Engine` / `state.py` / `validate.py`，产物仍是项目目录里的 JSON / PNG / MP4。

---

## 1. 设计原则与视觉

| 原则 | 落地 |
|---|---|
| **工顺优先**，而不是系统结构优先 | 左侧固定「工作顺序」1–6 步（带状态：未开始 / 待生成 / 待审 / 已打回 / 已完成 / 已锁定；全片完成时第 6 步显示已锁定），打开项目直接落在**当前该做的那一步**；每一步一页，页首写清「谁看、做什么」，页内直接看产物 + 内联审稿（检查清单 / 通过 / 通过并进入下一步 / 打回）。节点图退到「其他视图 → 全局流程图」 |
| 一个动作 = 看完 → 通过 → 下一步 | 「通过，并进入下一步」= 签章 + 自动生成下一步能做的工序 + 自动跳到新的当前步骤；「仅通过」只签章；「打回并写修改意见…」带检查清单、`target_stage`、逐条 `corrections` |
| 后端薄适配，管线唯一真相 | `Workspace` 只做「找项目、读产物、调 Engine / editing、转发 job」；写操作在项目锁内完成；不引入数据库 |
| 给 STAFF 看，不像通用 SaaS | 纸面 / 夜间工作室两套主题：暖纸 + 墨 + 朱印 + 蓝铅笔（浅色）与墨蓝夜间（深色）；衬线标题 + 等宽编号 + 仿宋台词 / AI 回复；小圆角、细线、印章式关口、点阵制图纸；无外部字体 / CDN，离线可用 |
| 每张图不只保留「图」 | cut 带 `atmosphere`、`sfx_cues`、`bgm_cues`（帧区间，同 `cue_id` 跨 cut 连续）；进入律表并贯穿 Layout / 原画 / 背景 / 仕上提示词；界面上任意一帧都能看到当下台词、SE、BGM 与氛围 |
| AI 是对话端口，不是黑箱按钮 | 一个可收起的助手面板：能看到当前上下文（第几步 / 哪个 cut / 在审哪张图），改分镜 / 设定先出「修改方案」卡片（差异 + 应用 / 放弃），修图直接重画并给出改前 / 改后对比；只能在人工编辑窗口内动手 |
| 克制的动效 | 只有加载、弹窗、关口脉冲与逐帧播放；尊重 `prefers-reduced-motion` |

---

## 2. 启动与开发

```powershell
# 生产用法：构建前端一次，之后只需 sakuga web
cd D:\Projects\sakuga\web
npm install
npm run build                # tsc --noEmit && vite build → web/dist（由 FastAPI 托管）

cd D:\Projects\sakuga
.\.venv\Scripts\sakuga.exe web                    # http://127.0.0.1:8000 并打开浏览器
.\.venv\Scripts\sakuga.exe web --port 8123 --no-browser
.\.venv\Scripts\sakuga.exe web --project-root D:\other\projects   # 追加扫描根
```

- **项目来源**：`examples/` 与 `projects/` 下所有含 `project.yaml` 的目录（`demo-short` 排最前）。界面里「新建」的作品创建在 `projects/<id>/`。
- **开发模式**（前端热更新）：终端 A `sakuga web --no-browser --port 8000`；终端 B `cd web; npm run dev` → `http://localhost:5173`（`/api` 代理到 8000）。
- **深链参数**：`?pid=demo-short&theme=dark&step=cuts&cut=C003&assistant=1`；`step=source|script|storyboard|design|cuts|final`、`view=flow|logs`（缺省为工顺 `work`）、`cut=C001`、`assistant=1`（强制打开 AI 助手）、`dialog=review&gate=source&mode=reopen`、`dialog=new`、`dialog=provider`（打开「API 接入」弹窗，无需项目）、`cut=C001&edit=C001`（打开分镜编辑弹窗）。旧链接 `view=cuts`、`view=preprod&tab=…` 仍兼容，会映射到对应工顺步骤。
- 评审人署名保存在浏览器 `localStorage["sakuga-reviewer"]`，写入 `reviews/reviews.jsonl` 的 `reviewer / reviewer_role`。AI 助手的开关状态存 `localStorage["sakuga-assistant-open"]`（默认收起，右下角有「AI 助手」浮动入口）。顶栏 Provider 选择存 `localStorage["sakuga-provider"]`。

### 模型 API 接入（Provider 与「API 接入」窗口）

网页里有**两套「API」**，别混淆：

| | 是什么 | 需要配置吗 |
|---|---|---|
| 网页后端 API（`/api/...`） | 本机 FastAPI（`127.0.0.1:8000`），前端 `web/src/api.ts` 直接 `fetch`：项目、评审、生成、助手、Provider 设置都是这些路由 | 不需要，随 `sakuga web` 启动 |
| 模型 Provider API | 「生成」与「AI 助手」真正调用的模型后端：`mock`（离线占位）或 `openai`（真实模型，参考适配器：`/responses` 文本 + 视觉、`/images/generations` 出图） | 只有 `openai` 需要：API Key（+ 可选 Base URL / 模型名） |

**在哪里接入 API Key（两种方式，任选其一，也可同时用）**

1. **在网页里填（推荐）**：顶栏 Provider 下拉旁边的 **钥匙图标**（没有打开项目时也能点；深链 `?dialog=provider`）→「API 接入 · 模型 Provider 设置」弹窗：
   - 状态条：`已配置 · sk-…7890（来源：网页保存 / 环境变量 OPENAI_API_KEY）` 或 `未配置 —— 需要 API Key`；
   - 表单：`API Key`（密码框，保存后只回显掩码；已保存时出现「清除已保存的 Key」）、`Base URL`、`LLM 模型（文本 / 视觉预检 / AI 助手）`、`视觉模型 · 可选`（留空 = 跟随 LLM 模型）、`图像模型`；每个字段下方写着「当前生效值 + 来源 + 默认值」；
   - 「测试连接」：用当前表单的值（未保存也能测）发一个极小的 `{"ok": true}` JSON 请求，显示 `连接成功 · 模型 · 延迟 ms` 或具体 HTTP / 网络错误（错误里的 Key 会被打码）；
   - 「保存」→ 写入本机 `config/providers.local.json`（**已 gitignore**，`0600` 权限），勾选「保存后启用 openai」时会把顶栏 Provider 切过去；「清除本地设置」删除网页保存的全部 openai 项（环境变量不受影响）。
   - 顶栏把 Provider 选到 `openai` 而还没配置 Key 时，会自动弹出这个窗口，并且先不切过去——保存成功后（勾选了启用）才切。
   - 顶栏下拉里 `openai` 选项会显示 `✓`（已配置）或 `未配置 Key`；钥匙按钮上的圆点：灰 = 未配置，绿 = 已配置，红 = 当前选了 openai 但未配置。
2. **环境变量 / `.env`**（适合脚本、CLI、CI）：`OPENAI_API_KEY`（必填）、`OPENAI_BASE_URL`、`SAKUGA_LLM_MODEL` / `SAKUGA_VISION_MODEL` / `SAKUGA_IMAGE_MODEL`；也可以把 `KEY=VALUE` 写进仓库根目录 `.env`（模板见 `.env.example`），后端首次解析 Provider 时自动读入（`setdefault`，不覆盖已有的真实环境变量）。改了环境变量需要重启 `sakuga web`；网页里保存的设置立即生效、不用重启。

**优先级（高 → 低）**：网页保存的值（`config/providers.local.json`）→ 进程环境变量 / `.env` → `config/pipeline.yaml` 的 `providers.openai`（`base_url`、`api_key_env`、默认模型名）。`视觉模型` 留空时跟随 LLM 模型（网页保存或 `SAKUGA_LLM_MODEL`），否则用 `pipeline.yaml` 的 `vision_model`。CLI（`sakuga run --provider openai`）、引擎、AI 助手与 Web 共用 `providers/settings.py::resolve_openai()`，所以网页里保存一次，CLI 也能直接用。

**相关接口**：`GET /api/providers`（provider 列表 + 掩码后的配置状态，永不返回明文 Key）、`PUT /api/providers/openai`（`{api_key?, clear_api_key?, base_url?, llm_model?, vision_model?, image_model?}`；省略 = 不改，空字符串 = 清除该覆盖值；全部字段先校验再落盘，失败 422 且不写文件）、`DELETE /api/providers/openai`（清除网页保存的全部 openai 设置）、`POST /api/providers/openai/test`（`{api_key?, base_url?, llm_model?}` 可选覆盖，仅用于本次探测、不保存；超时 25s）。

**边界**：`openai` 适配器是**参考实现**（OpenAI Responses API + Images API 协议），不对真实线上 API 做回归保证；Base URL 可改成兼容该协议的网关 / 代理；其它厂商协议（如只支持 Chat Completions）需要按 `docs/06` §5.3 自己加 Provider 适配器。`mock` 不可配置也不需要 Key；「自动演示」仅 mock 可用。网页保存的 Key 是**本机明文文件**（`config/providers.local.json`，已 gitignore），用于单机本地工具；Key 会以 `Authorization: Bearer` 头发给你填的 Base URL，请只填可信地址。

---

## 3. 界面结构

### 顶栏与「工作顺序」侧栏

- **顶栏**：品牌印（朱印「作」）、项目切换（`标题 · id · 待审数 / ✓`）、「新建」、规格条；右侧：Provider（`mock · 离线` / `openai · 实模 ✓`；未配置时显示「未配置 Key」并引导打开「API 接入」）+ 钥匙按钮（**API 接入**：填 API Key / Base URL / 模型名，见 §2「模型 API 接入」）、评审人署名、**AI 助手**开关、主题切换、`自动演示`（`auto_approve`，仅 mock）、`继续生成`（不用一步步点：做完所有能做的工序，直到下一个要审的地方）。
- **左侧「工作顺序 WORK ORDER」**：6 步编号清单 + 状态徽标（当前步骤朱色左边条）：

  | # | 步骤 | 副题 | 审核点（Gate） | 这一步产出 |
  |---|---|---|---|---|
  | 1 | 读原作 | 原作理解 | G1 原作解读 | 原作素材登记 + 原作解读 |
  | 2 | 定改编、写剧本 | 故事圣经 · 系列构成 · 脚本 | G2 剧本 | 故事圣经 / 系列构成 + 剧本 |
  | 3 | 画分镜 | 分镜表（絵コンテ）· 全片施工图 | Gate A 分镜定稿 | storyboard.json（可在线编辑） |
  | 4 | 定设定 | 角色设定 · 美术设定 · 色彩设计 | Gate B 设定定稿 | 角色设定 + 美术设定（可在线编辑 / 让 AI 改） |
  | 5 | 作画 | 逐个 cut：Layout → 原画・律表 → 動画 → 仕上 → 背景 → 成片 | 逐 cut：Gate C Layout 审 / Gate D 原画审 / Gate E 成片审 | 每个 cut 的六阶段产物与 QA |
  | 6 | 編集・终审 | 全片剪辑 · 全片 QC · 交付 | Gate F 全片审 | episode.mp4、EditList、台词时间表、全片 QC |

  - 下方「其他视图」：**全局流程图**（节点图，见下）与 **记录与校验**。底部是一小段使用说明。
  - 窄屏（≤1100px）侧栏变成顶部的横向步骤条（可横向滚动）。

### 每一步页面长什么样

每步一页，结构一致：

1. **步骤头**（`STEP n / 6`）：大标题（中文 + 日文小字）、副题、「谁来看」、一段「这一步在做什么」，右侧状态徽标 + 当前情境下的主按钮（待生成 → 一颗朱色主按钮「生成…」；未开始 → 「先去『上一步』」；问 AI）。
2. **内联审稿条**（审核点处于待审 / 已打回 / 已通过时出现）：
   - **待审**：检查清单（通过前确认这几件事）+ 红线（出现这些情况必须打回）+ 按钮 **`通过，并进入下一步`**（朱色主按钮）/ `仅通过` / `打回并写修改意见…`（红描边，打开评审弹窗，预置为打回，含 `target_stage` 与逐条 `corrections`）+ 当前评审人。
   - **已打回**：显示上一次打回的评审人、意见与逐条修正；按钮「重新生成（带评审意见）」；分镜 / 设定步骤还有「让 AI 帮我改」。
   - **已通过**：绿色确认条 + 「下一步：… →」+ 「重新打开…」。
3. **产物区**（各步不同）：
   - **读原作**：A 原作素材（列表、文本预览、拖拽 / 点击上传登记）；B 原作解读（角色卡 + 原文引用证据、世界、时间线、名场面、不可改约束、改编风险、章节索引）。素材为空时给出「生成原作解读」的行内 CTA（也可先上传）。
   - **定改编、写剧本**：分段切换 `① 故事圣经・系列构成` / `② 剧本（脚本）`——前者是改编方针、风格指南、连续性规则、角色圣经、世界、系列构成；后者是一张带横线的脚本纸（柱書き → ト書き → セリフ，仿宋）。
   - **画分镜**：絵コンテ表（景别 / 机位 / 运镜、动作、角色、台词、氛围、SE / BGM 帧区间、连续性备注）；编辑窗口开启时每行带铅笔（打开分镜编辑弹窗），打回状态下右上角有「完成修订 · 提交复审」。
   - **定设定**：角色设定（三面图、表情集、色特征、色指定色板、一致性锚点、禁止出现、固定 prompt、负面 prompt）+ 美术设定（风格指南、色彩脚本、场景色板与美术板、备注）；待审时提示可以「让 AI 改设定 / 重画设定图」。
   - **作画**：见下。
   - **編集・终审**：成片视频（poster 取首 cut 代表帧）、全片 QC、剪辑表、全集绝对帧台词时间表。还有 cut 未通过时显示还差哪些 cut 并提供「去『作画』→」。

### 05 作画 — Cut 工作台

三栏（左 CUT 列表 / 中工作区 / 右信息栏）：

- **左 CUT 列表**：缩略图（成片 30% 帧 → 原画 → Layout）、**按人话显示当前进度**（`未开工` / `制作中：原画・背景` / `待审：Layout` / `待审：原画・律表` / `待审：成片` / `打回：原画・律表` / `已通过` / `已锁定`）、时长、景别、氛围。
- **工作区头部**：cut 编号、序号、时长 / 秒数、景别·机位·运镜·时间带·分辨率、`氛围`（仿宋）。（分镜的在线编辑只在第 3 步「画分镜」的分镜表里进行；进入作画后分镜已定稿，工作台只读展示分镜设定。）
- **「当前工序」条（NowBar）**——这个 cut 现在该做什么，直接给按钮：
  - `待审`（第 1/2/3 关）：`审阅 C001 的原画・律表 —— 看下面的产物，没问题就通过`，可展开检查清单 / 红线，按钮 **`通过，并继续下一步`** / `仅通过` / `打回并写修改意见…` / **`让 AI 修 C001 · G2`**（打开 AI 助手并预填「把 G2 改成：」）。
  - `已打回`：`重新生成（带评审意见）` + `让 AI 改 C001 · …`。
  - `下一步`（可运行阶段）：`下一步：生成 Layout（构图线稿）` / `生成原画・律表（同时画背景）` / `合成成片（撮影）` + `开始生成`。
  - `已通过`：`下一个 cut：C002 →` 或 `全部 cut 已通过 → 去「編集・终审」`；`已锁定` / `还没开工` 也有对应说明。
- **工序链**（可点选切换下方产物面板）：`C1 Layout → (C) → C2 原画・律表 → (D) → C3 動画・中割 → C4 仕上・上色 → C6 撮影・合成 → (E)` + 并行 `C5 背景`；待审关口圆章可直接点开评审；已产出阶段带小三角。
- **帧查看器**：
  - 成片（C6）已渲染时显示该帧 PNG（`composite/frames/fNNNN.png`），叠加帧号、cut / 帧进度、当前原画编号；可切「成片」播放 `cut_v{n}.mp4`（当前帧做 poster）；可逐帧播放（按 fps）与 `◀ ▶` 单步；滑块 + 时间码 `mm:ss:ff`。
  - 未渲染成片时显示已通过 Layout / 原画静帧或占位。默认落在 30% 帧（跳过 `fade_in` 黑场），切换 cut 时重置。
- **此帧信息**：`氛围`、`原画・動画`（drawing_ref）、`カメラ`（zoom / x / y）、`セリフ`（角色、类型、画内/画外、情绪）、`SE`、`BGM`（cue_id、曲名、情绪、强度、帧区间）。律表未生成时退化为显示分镜里的静态设定。
- **律表（タイムシート）**：`FRAME` 标尺、`原画・動画` 格（`G*` 关键原画 / `I*` 中割；悬停显示完整 ref 与 hold）、`セリフ`、`効果音`、`音楽` 条（**重叠的 cue 自动分行**）、`カメラ` 关键帧与摘要；朱色播放头贯穿全部行；点击或拖动表体即 scrub。
- **阶段产物面板**（随工序链选中阶段切换）：Layout（线稿 + 画幅 / 视平线 / 透视 / 主体 + QA）、原画（关键姿态卡 + QA）、背景（far/mid/fg + 视差）、動画（统计 + 抽样帧）、仕上（上色抽样 + 色指定）、撮影·合成（带 poster 的视频 + RenderPlan + 成片 / 帧目录 + QA）。QA 检查名做了中文标题映射。
- **右栏**：`审核点与评审记录`（Gate C / D / E 状态，待审 → `评审` 打开完整评审弹窗，已通过 → `重新打开`；该 cut 的评审记录含逐条 corrections）、`制作管理 · 香盤`（`assignee` / `due_date` / `production_notes`，存在 `CutState` 上，**不属于状态机**）、`分镜设定`（动作、角色、台词、SE / BGM 线索、运镜 / Layout / 表演指示、道具、转场、兼用；只读）。

### 全局流程图（其他视图之一）

保留原有的 SVG 工序节点图，用于总览与讲解：前期 P1–P5 / G1·G2 / Gate A·B → 实例化 → C1–C6 与 Gate C–E（含 C5 并行分支）→ 編集 → Gate F；圆章 = 人工关口，方框 = 自动阶段，虚线 = 打回回路；可平移缩放，「实时状态 / 蓝图 · 无状态」切换，CUT 视图（全部 CUT 汇总 / 单 cut），待审关口朱色脉冲。点节点：右侧抽屉显示说明、检查清单、评审 / 重新打开，以及「在 Cut 工作台打开」。文案已统一为「继续生成 / 分镜定稿 / 设定定稿」等人话（`P1…C6` 只作小号角标）。

### 记录与校验（其他视图之二）

统计卡（一次通过率、打回次数、CUT 完成、接口 / 模型调用与费用、渲染帧数、校验结果）；校验（失败项置顶，全量检查折叠可展开，可「重新校验」）；账本汇总（按类型 / 阶段，最近 40 条可展开）；评审历史（全量，含 `target_stage`、`artifact_version`、`auto` 标记、corrections）；运行记录（每次生成的阶段 / 关口动作 chips）。

---

## 4. 每帧的信息模型（图 + 台词 + SE + BGM + 氛围）

```
storyboard.json  CutSpec{ atmosphere, sfx_cues[], bgm_cues[], dialogue[] }
        │  run_genga → _build_timesheet（原样拷贝 cues）
        ▼
genga/timesheet.json  Timesheet{ layers[], dialogue[], sfx_cues[], bgm_cues[], camera_keys[] }
        │  timesheet.frame_context(ts, frame)   ← 后端 / 前端同一算法
        ▼
FrameContext{ frame, drawing_ref, camera{zoom,x,y}, dialogue[], sfx[], bgm[], atmosphere }
```

- `SfxCue{name, start_frame, end_frame, note}`、`BgmCue{cue_id, name, mood, start_frame, end_frame, intensity, note}`：区间语义为左闭右开 `[start_frame, end_frame)`；校验 `end_frame > start_frame` 且 `end_frame ≤ duration_frames`。
- **同一 `cue_id` 出现在相邻 cut = 同一段连续音乐**（demo 的 `M-01「旧站台的夏天」` 贯穿三个 cut）。
- `atmosphere` 与 `bgm_cues[].mood` 写进 `run_layout` / `run_genga` 的 payload 与提示词、`run_background` 的 mood 块、`run_finish` 的 style_note，并进入各阶段产物 provenance / prompt。
- 接口：`GET /api/projects/{pid}/cuts/{cut_id}/context?frame=N`（越界 422；律表不存在 404）。前端本地计算（`web/src/timesheet.ts`）避免拖动时请求抖动。
- 律表能力边界与 `docs/02` 一致：单角色层、单一 cadence；cue 与台词条只影响数据与展示，尚无声音引擎（见 `docs/06` §11）。

---

## 5. 在线编辑窗口（分镜 & 设定）

### 5.1 分镜（Gate A 窗口）

**允许编辑的条件**（`editing.storyboard_editable`）：

1. 分镜存在，且 Gate A 尚未通过、cuts 尚未实例化；
2. 且处于任一状态：**待审**（`stages.storyboard == done` 且 `gates.storyboard == awaiting_review`）或 **打回 / 重新打开后**（`stages.storyboard == rework` 且 `gates.storyboard == changes_requested`）。

Gate A 通过即锁定；再改走打回 / 重新打开（`reopen=true` 把 Gate A 置 `changes_requested`、`storyboard` 置 `rework`、清空 cuts，编辑窗口重新打开）。都通过后 `storyboard_editable=false`，原因文案：`Gate A 已通过并锁定；如需改稿请先打回或重新打开 Gate A`。

**可编辑字段白名单**（`editing.EDITABLE_CUT_FIELDS`）：
`duration_frames, shot_size, camera_angle, camera_move, camera_notes, action, characters, atmosphere, dialogue, sfx, sfx_cues, bgm_cues, background_location_id, time_of_day, props, transition_in, transition_out, layout_notes, performance_notes, reuse_of, source_refs, notes`。`cut_id / order / scene_id / panel_file` 等不可在线改。

**保存时校验**（`PATCH /api/projects/{pid}/storyboard/cuts/{cut_id}`，body `{"patch": {...}}`）：

- 白名单外字段 → 422（列出可编辑字段）；
- 合并后按 `CutSpec` 校验（枚举、cue 区间、cue ≤ 时长等）；显式 `dialogue[].timing_hint` 帧区间必须落在 cut 时长内（与 `run_genga` 用同一 `_dialogue_timings` 校验，避免通过后原画阶段才炸）；
- 整份 `Storyboard` 校验（`reuse_of` 顺序等）；
- **分镜总帧数必须等于 `round(target_runtime_sec × fps)`**，否则 422 并给出差值（「还差 ±N 帧」）；弹窗底栏实时显示 `其他 cut + 本 cut = 总计 / 目标`；
- 失败不落盘；成功仅写 `episodes/ep01/storyboard.json`（不产生评审记录、不改变 state）；后续生成按新分镜重算。

**多 cut 同时修改（改时长用）**：`PATCH /api/projects/{pid}/storyboard/cuts`，body `{"patches": {"C001": {...}, "C002": {...}}}`。一次校验（每个 cut 同一套白名单 / `CutSpec` / 台词时机规则 + 整份 `Storyboard` + 总帧数）、一次落盘——任何一个 cut 不合法或不存在（404）则**全部不写**，保证原子性。用于把时长差值补给 / 挪给另一个 cut：分镜编辑弹窗（`CutEditDialog`）在时长变化时出现「**总帧数补偿**」下拉（只有一个其它 cut 时自动选中），列出 `C002：120f → 140f` 这样的补偿结果，保存时提交多 cut 补丁；没有可补偿的 cut（如只有 1 个 cut）或补偿后 ≤ 0 帧时仍给出「还差 / 超出 ±N 帧」的提示。后端由 `editing.plan_storyboard_patches` / `patch_storyboard_cuts` 提供（`plan_storyboard_patch` / `patch_storyboard_cut` 是单 cut 的薄包装）。

**打回后的闭环**：

- 直接改 cut → 「**完成修订 · 提交复审**」（`POST /storyboard/submit`）：把 `storyboard` 从 `rework → done`、Gate A 从 `changes_requested → awaiting_review`，**不重跑、不覆盖手改内容**；已在待审时提交是幂等 no-op。
- 若此时点「继续生成 / 重新生成」，引擎会把 `rework` 的 storyboard 阶段重新执行（mock / LLM 重写整份分镜），会覆盖在线修改——界面在分镜表顶部与工作台提示条都写明了这一点。

**入口**：`画分镜` 页每行的铅笔（及右上「完成修订 · 提交复审」）、深链 `?edit=C001`（直接落到「画分镜」并打开该 cut 的编辑弹窗，一次性生效）、AI 助手的分镜提案（应用后同样生效）。作画工作台不再提供分镜编辑（分镜已定稿，只读）。

### 5.2 设定（Gate B 窗口）

同样遵循「通过前可改、通过后锁定、打回后可改」：

- `editing.design_editable`：设定产物存在（`art_bible.json` 或任一 `assets/characters/*/sheet.json`）、cuts 未实例化、Gate B 未通过，且 `(design done + awaiting_review)` 或 `(design rework + changes_requested)`。否则返回原因（如 `Gate B 已通过并锁定；如需改设定请先打回或重新打开 Gate B`）。`GET /api/projects/{pid}` 的 `design_editable / design_edit_reason` 与 `GET /design` 同步给出。
- **角色设定** `PATCH /api/projects/{pid}/design/characters/{character_id}` `{"patch": {...}}`：可改字段 `role, proportions, features, palette, line_color, consistency_anchors, avoid, prompt_positive, prompt_negative`；按 `CharacterSheet` 校验；写 `sheet.json`；同步更新 `assets/registry.json` 对应版本的最新 `prompt`。`character_id` 必须是 `[A-Za-z0-9][A-Za-z0-9_-]{0,39}`（防止路径拼接）。
- **美术设定** `PATCH /api/projects/{pid}/design/art` `{"patch": {...}}`：可改字段 `style_guide, notes, color_script`；`style_guide` 支持**逐字段合并**（只传 `{"color_mood": "暖黄"}` 不会清空其它字段）；按 `ArtBible` 校验。
- **提交复审** `POST /api/projects/{pid}/design/submit`：打回状态下把 `design` 置回 `done / awaiting_review`（并重新校验 sheet / art bible）。
- **自动重送**：在 `changes_requested` 状态下应用任何设定修改（手动 PATCH 或 AI 提案）都会自动把 `design` 置回 `done / awaiting_review`，避免下一次生成重跑 `run_design` 把手改内容覆盖。
- 注意：设定修改只写 `sheet.json` / `art_bible.json`。若之后打回并重新生成设定（引擎重跑 `run_design`），会以 `story_bible.json` 为源重新生成并覆盖——这是现有管线「剧集级前期产物无 version、重跑原地更新」的语义。界面在设定待审时提示可让 AI 改设定 / 重画设定图。

---

## 6. AI 对话端口（AI 助手）

### 6.1 界面

- **入口**：顶栏 `AI 助手` 开关；右下角浮动入口「AI 助手 · 修图 · 改设定 · 上网搜」；各步骤头的「问 AI」；待审 / 打回时的「让 AI 修 C001 · G2」「让 AI 改 C001 · Layout」「让 AI 帮我改」等按钮（打开面板并预填以「：」或「「…」」结尾的半句，等用户补全，不会擅自发送）。
- **面板**（桌面 408px 悬浮在右下；窄屏变为底部抽屉）：标题栏显示 **当前上下文**（如 `第 3 步 · 画分镜`、`作画 · C001 · 原画・律表 G2 · f28`）、当前 Provider 徽标（`mock · 离线` / `openai · 实模`）、清空与收起按钮。
- 首次打开有欢迎卡：四类能力与示例句子。消息列表：用户气泡（墨色）与助手气泡（纸面、仿宋正文），助手消息下方显示元信息（`离线规则助手 · hh:mm` / provider）。
- **事件卡片**：
  - **修图卡**：`已重画 · 原画` + `C001 · G2 · v1` + 改前 / 改后缩略图并排（`fileUrl`，视频以链接呈现）+ 说明 + `已重新合成成片` / `QA 未通过` 标签；多张（如仕上多张、设定图 6 张）显示前 4 组并注明其余；重画源背景时如有兼用 cut 受影响，额外显示「兼用 C002 需要重做」说明。
  - **修改方案卡**：`修改方案` + 标题 + 状态（待确认 / 已应用 / 已放弃）+ 摘要 + 逐字段差异（旧值划线 → 新值高亮）+ `应用` / `放弃` 按钮与说明；应用后状态即时刷新，并刷新工作台。
  - **搜索结果卡**：`联网搜索 「查询」 + 引擎标签（DuckDuckGo / 360 搜索）`，逐条标题（新窗口打开）、域名、摘要；失败时显示错误原因。只有 `http(s)` 链接会被渲染成可点击的 `<a>`，其它协议（`javascript:` / `data:` 等）在解析阶段就被丢弃，前端再兜底一层。
  - **错误卡**：`没能完成：…`（编辑窗口已关闭、找不到 G9、成片合成失败等）。
- **快捷短语**（输入框上方，随步骤变化）：如作画步骤 `把背景改成黄昏`、`把人物颜色调暖一点`、`重新合成成片`、`搜一下 构图参考`；分镜 `把 C001 的氛围改成：`、`把 C001 的台词改成「……」`、`搜一下 分镜参考`；设定 `把角色的服装改成：`、`把美术色调改成：`、`把设定图重画得：`。以 `：` / `「……」` 结尾的填入输入框并定位光标，其余直接发送。
- 输入框：Enter 发送、Shift+Enter 换行（正确处理中文输入法 `isComposing`）；发送期间显示「正在处理（改分镜 / 修图 / 搜索）…」。
- 对话按项目持久化，切换项目自动加载对应历史。

### 6.2 存储与接口

- 文件：`<project>/logs/chat.json`（原子写），结构 `{schema_version, project_id, updated_at, messages[], proposals[]}`：
  - `message{id:"M0001", role:"user"|"assistant", text, created_at, provider?, context?, events[], suggestions[]}`；
  - `event` 种类：`image`（target / cut_id / drawing_ref / character_id / instruction / before_file / after_file / files[] / version / qa_passed / rerendered / dependent_cuts[]）、`proposal`（proposal_id）、`search`（query / results[] / provider / error）、`error`（tool / title / detail）。
  - `proposal{id:"P0001", message_id, kind:"storyboard_cut"|"character_sheet"|"art_bible", title, summary, payload, diff[{field,cut_id?,before,after}], base_sha, status:"pending"|"applied"|"dismissed", created_at, applied_at}`；单 cut 提案 `payload = {cut_id, patch}`，多 cut 提案 `payload = {patches: {cid: patch}}`（`diff` 每项带 `cut_id`）。
- 接口：
  - `GET /api/projects/{pid}/chat` → `{messages, proposals, updated_at}`；
  - `POST /api/projects/{pid}/chat` `{message, provider?, context?}` → 返回更新后的完整 chat state（`context = {step, cut_id?, stage?, drawing_ref?, frame?, character_id?}`）；空消息 / 超 2000 字 / 未知 provider → 422；
  - `POST /api/projects/{pid}/chat/proposals/{proposal_id}/apply` → `{chat, result}`；重复应用 / 已放弃 → 409；提案创建后目标文件被改动（`base_sha` 不符）→ 409「这条方案生成后，相关内容已被改动；请让 AI 按最新内容重新给出方案」；编辑窗口已关闭 → 409；不存在 → 404；
  - `POST /api/projects/{pid}/chat/proposals/{proposal_id}/dismiss` → `{chat}`；
  - `POST /api/projects/{pid}/chat/clear` → 清空。
- 所有 chat 请求与其它写操作共用项目锁（单机本地工具；生成 / 搜索 / 修图期间其它写操作会收到 409「有任务正在运行」风格的提示）。AI 的 LLM 用量记入账本：`stage="assistant", kind="llm"`；图像 / 渲染由 `StageContext` 记入各自阶段。

### 6.3 工具（两个大脑共用）

| 工具 | 类型 | 行为 | 前提（窗口） |
|---|---|---|---|
| `web_search {query}` | 读，立即执行 | 真实联网搜索：DuckDuckGo HTML → 解析失败 / 被限流时回退 360 搜索（`sakuga/websearch.py`，无 API Key，超时 8s/引擎，永不抛异常，返回 `{query, results[], provider, error}`）；解析器只保留 `http` / `https` 且带主机的链接（丢弃 `javascript:` / `data:` / 相对地址 / 含控制字符的 URL） | 无 |
| `patch_storyboard_cut {cut_id, patch, also?: [{cut_id, patch}], summary}` | **提案** | 用 `editing.plan_storyboard_patch`（单 cut）或 `editing.plan_storyboard_patches`（带 `also`）预检（白名单 / CutSpec / 台词时机 / 整份分镜 / 总帧数）；生成待确认方案与字段级 diff；应用时走 `editing.patch_storyboard_cut(s)`（一次原子落盘）。`also` 用于改时长时在同一提案里把差值补给另一个 cut | 分镜在线编辑窗口（见 §5.1） |
| `patch_character_sheet {character_id, patch, summary}` | **提案** | 预检 / 应用走 `editing.plan_character_patch` / `patch_character_sheet`；应用时同步 registry prompt；`changes_requested` 下自动重送审 | 设定在线编辑窗口（§5.2） |
| `patch_art_bible {patch, summary}` | **提案** | 预检 / 应用走 `editing.plan_art_bible_patch` / `patch_art_bible`（`style_guide` 逐字段合并）；自动重送审 | 设定在线编辑窗口（§5.2） |
| `retouch_image {target, cut_id?, drawing_ref?, character_id?, instruction}` | **立即执行** | 见下表 | 见下表 |

**修图目标一览**（每一条都检查编辑窗口，窗口不满足时返回错误事件并说明该先做什么）：

| target | 实现 | 产物变化 | 状态效果 |
|---|---|---|---|
| `genga` | `editing.retouch_genga`：只重画指定原画（默认第一张原画；界面 / 助手上下文会传入当前帧所在的关键原画 `G*`，回复里也会说明改的是哪一张）；`refs` = 旧图 + Layout + 设定图；`checked_image` + 复核 QA；新文件 `genga/v{ver}_{ref}_ai{k}.png`（旧文件保留用于改前 / 改后对比）；`genga.json` 中该 drawing 的 `file` 改为新文件、`notes` 记「AI 修图：…」；旧式 `genga_v{ver}.json` 不可变副本不动；律表不动（仍引用同一 `drawing_ref`）；`genga_qa.json` 中以 `[AI 修图 G2]` 前缀**替换**该原画上一次的视觉检查（精确匹配 `[G2]` / `[G2] …` / `[AI 修图 G2] …`，不会误删 `[G20]`；可恢复失败项）；若 QA 文件缺失或没有合法外壳（`target` / `checks`）会先用 `make_report("genga:C001", [])` 重建再合并；`passed` 按全部 error 级检查重算 | 要求 Gate D 为 `awaiting_review` / `changes_requested`；若为打回状态 → 置回 `awaiting_review` 且 `stages.genga=done`（下一次「继续生成」不会重跑原画覆盖修复） |
| `layout` | `editing.regenerate_layout` → `run_layout(ctx, cut_id, extra_instruction=…)`：新版本 `layout_v{n}.png`、`layout.json`、`layout_qa.json` | 要求 Gate C 为 `awaiting_review` / `changes_requested`；打回状态 → 置回 `awaiting_review` 且 `stages.layout=done` |
| `finish` | `editing.retouch_finish`：逐张重画指定 `drawing_ref`（不填 = 全部）：新文件 `finish/v{ver}_{ref}_ai{k}_color.png`，更新 `finish.json` 与 `finish_qa.json`；若成片已存在则**自动重新合成**（`run_composite` → 新 `composite` 版本 / 帧 / 视频） | 要求 Gate D 已通过、`finish` 已就绪、成片审未通过；Gate E 打回时仅当打回对象是仕上 / 合成才允许；完成后打回状态 → `awaiting_review` 且 `finish`、`composite` 置 `done`；若重新合成失败 → `stages.composite=rework` 并把待审的 Gate E 降为 `changes_requested`（避免旧视频被误通过） |
| `background` | `editing.regenerate_background` → `run_background(ctx, cut_id, extra_instruction=…)`（三层 + 新版本 + QA）；成片已存在时自动重新合成。**兼用联动**：找出分镜里 `reuse_of == cut_id` 的 cut——若其中某个已通过成片审 / 已锁定，直接 409 并提示先打回该 cut；否则重画成功后把它标记为需要重做（`stages.background=rework`、`stages.composite=pending`、待审的 Gate E 降为 `changes_requested`、`approved=false`），返回 `dependent_cuts[]`，下次运行会自动重新拷贝新背景并重合成 | 要求 Layout 审已通过、非兼用背景（`reuse_of` 拒绝并提示改源 cut）；Gate E 打回时仅当打回对象是背景 / 合成才允许；同上置回 / 合成失败保护 |
| `composite` | `editing.rerender_composite` → `run_composite`（不重新画图，仅重渲染 + 编码） | 要求 Layout 审、原画审已通过，`finish` 与 `background` 均为 `done`；Gate E 打回 → 置回 `awaiting_review` 且 `composite=done` |
| `character_sheet` | `editing.retouch_character_images`：重画该角色全部三面图 + 表情图：新文件 `assets/characters/CH-xxx/v{ver}_ai{k}_{view}.png`、`v{ver}_ai{k}_expr_{i}.png`；更新 `sheet.json`、`registry.json` 文件列表（保持 validate 的媒体检查通过）；打回状态自动重送 | 要求设定编辑窗口（§5.2） |

**安全护栏**：
- 已通过（未打回）的关口 / 已锁定的 cut 一律不改：返回错误事件（如「原画审（Gate D）已通过；如需修原画请先打回原画审」「全片已锁定…请先重新打开全片终审」）。
- Gate E 打回时按 `cut.stages` 判断打回对象（`finish` / `background` 为 rework、下游为 pending），**只放行对应工序**，防止把只重做合成误当成全部工序重来。
- `run_composite` 失败时降级 Gate E（旧视频不会被当作待审成片）。
- 提案 `base_sha` 失效保护；`character_id` 正则校验；目标路径始终经 `Project` 目录拼装。

### 6.4 两个大脑

- **离线规则助手（provider = mock，默认）**：`assistant._mock_plan` 按中文模式解析常见说法并产出同样的 actions，因此**无需任何 API Key 就能离线演示修图、改分镜、改设定、搜资料**（搜索本身是真联网，断网时返回错误卡）。当前规则覆盖：
  - 修图：带目标词（原画 / `G2` / Layout / 构图 / 背景 / 上色・仕上・颜色・配色・打光 / 成片・合成 / 设定图・三面图・表情图）或结合上下文（当前在看的阶段 + 强图像意图词 + 「修 / 改 / 重画 / 抬高 / 调暖…」动词）。**必须有修改意图动词**，且文本里不能是台词 / 氛围 / 服装 / 发型 / 时长 / 景别 / BGM / 分镜等文字字段——「原画好了吗？」「背景审核到哪了」「把 C001 的服装颜色改一下」都不会触发修图；「把背景颜色调暗一点」归背景、「把 G2 的颜色调暖」归仕上；
  - 上下文里的「当前选中原画」只作为 **原画（genga）** 的默认 `drawing_ref`；仕上阶段不带 `G*` 的说法默认改全部仕上；仕上阶段说「把 G2 改亮一点」按 `G2` 修仕上；
  - 分镜字段：「氛围改成 X」「台词改成 X / 「…」」「BGM 氛围改成 X」「时长改成 N 帧」「景别改成 WS / 全景 / 特写 / 大特写…」「动作改成 X」；正则对空白宽容（「氛围 改成 X」也能识别），且「BGM 氛围」优先于「氛围」；中文景别别名映射到枚举（大特写→ECU、特写→CU、中特写→MCU、中景→MS、中远景→MLS、全景→WS、大远景→EWS、插入镜→INSERT、过肩镜→OTS、主观镜→POV）；改时长时自动把差值补给时长最大的另一个 cut（同一提案 `also`，总帧数保持目标），只有 1 个 cut 或无法补偿时仍按单 cut 校验并给出目标帧数报错；对「台词改得口语一点」这类需要润色的说法会说明离线助手只做原文替换，建议切 openai；
  - 角色设定：「把{名字}的{服装/发型/发色/瞳色/饰…}改成 X」→ 替换或追加 `features` 项并把 X 追加到 `prompt_positive`；美术：「风格改成 X」→ `style_guide.art_style`；「色调 / 色彩氛围改成 X」→ `style_guide.color_mood`；
  - 搜索：含「搜 / 搜一下 / 查一下 / 上网查 / 百度一下 / 检索 / google…」→ `web_search`；
  - 帮助 / 谢谢 / 无法识别时的引导（列出它能听懂的句式）。
  - 只负责规划，**所有校验 / 窗口判断都走同一套工具执行代码**，与真实模型完全一致。
- **真实模型（provider = openai，参考路径）**：`Provider.llm_json(task="assistant")` + `prompts/assistant.md` 的 JSON 协议：返回 `{reply, actions:[{tool,args}], suggestions[]}`；后端执行 actions 后把工具结果（`tool_results`，搜索摘要视为不可信外部文本）回传做第二轮总结（最多 2 轮）；LLM 用量记入账本。`get_provider` 失败（如未设 `OPENAI_API_KEY`）或调用异常时自动降级为离线规则助手并在回复前注明原因（`（未能连接 openai：…；已改用离线规则助手）`）。**降级时只执行文本提案与联网搜索；`retouch_image` 不会用 mock 占位图执行**，而是返回「未执行修图」错误卡（避免真实修图失败时把项目原图覆盖成占位图）——只有用户明确选 mock provider 时才会用 mock 修图。
  - 边界：参考适配器 `OpenAIAstraProvider.generate_image` 目前只发 `/images/generations` 文本提示（参照图只写进 prompt metadata，尺寸被归一化），所以「真实模型修图」在参考适配器下还不能按原图做像素级 edit——这是 `docs/06` §11 已列的「refs 未作为图像输入发送」同一限制；接真实修图需改用 images/edits 或 Responses `image_generation` 带输入图。

---

## 7. 评审、生成与后台作业

- **通过流程**：
  - 内联审稿条 / 工作台 NowBar 的「通过，并进入下一步 / 继续下一步」→ `POST /reviews {decision:"approve"}` → 立即 `POST /run`（后台 job）→ 等 job 结束 → 重新读取总览 → 跳到 `currentStepId(新状态)`（例如 G1 通过 → 自动生成改编 + 剧本 → 落到第 2 步；G2 通过 → 生成分镜 + 设定 → 落到第 3 步；Gate A 通过而设定仍待审 → 落到第 4 步；Gate B 通过 → 创建 cut + 生成 Layout → 落到第 5 步；最后一个 cut 通过 Gate E → 生成全片 → 落到第 6 步；Gate F 通过 → 全片完成锁定）。
  - 「仅通过」只签章并刷新，不自动生成，停留在当前步骤（审稿条变为已通过，可点「下一步：… →」）。
  - 「打回并写修改意见…」与「重新打开…」打开完整评审弹窗（`ReviewDialog`）：检查清单、红线 / 黄线、评审人、结论、打回目标阶段、打回说明、逐条 `corrections`（赤 / 黄 + 原画编号 + 内容）。
- **`POST /api/projects/{pid}/run`** `{provider, auto_approve, reviewer}`：先非阻塞拿项目锁（忙则 409），再提交到 `ThreadPoolExecutor(max_workers=2)`；返回 job；`GET /api/jobs/{id}` 轮询 `status ∈ queued|running|done|error`，`result` 为 `Engine.run()` 的 summary（`steps_this_run / next / stage_actions / gate_actions / cuts_created`）；任务结束释放锁。前端约 420ms 轮询一次并显示顶部作业条。`auto_approve=true` 仅 mock 可用（「自动演示」，生成记录 `auto_simulated=true`）。
- **`POST /api/projects/{pid}/reviews`**：包装 `Engine.approve_*` / `request_changes_*`，支持 `reopen`、`target_stage`、`corrections`、`role`；`approve + reopen` 同时给出 422；非法迁移（`InvalidTransition`）→ 409，未知 cut → 404。`target_stage` 按关口校验（`script` 只接受 `adaptation` / `screenplay`，其它剧集关口不接受；cut 关口 `layout` 只接受空 / `layout`，`genga` 接受空 / `genga` / `layout`，`cut` 接受空或任意 cut 阶段），非法值在状态修改前就被拒绝。**打回 / 重新打开某个 cut 时**，若全片剪辑已完成或 Gate F 正待审，引擎会把 `assembly` 置 `rework` 并把 `final` 归零（`none`）——Gate F 不能用旧的 `episode.mp4` 通过；该 cut 修好并通过 Gate E 后，下一次运行会重新剪辑、重做全片 QC 再回到 Gate F 待审。
- **新建项目**：`POST /api/projects`（`title` 必填；`project_id` 可留空由标题 slug 化，冲突 409；校验 kind / tier / fps∈{24,25,30} / 分辨率 64–3840 × 64–2160 / 时长 1–3600s），在 `projects/<id>/` 调 `init_project`。弹窗内置 4 档分辨率预设（见 §8）。
- 所有写操作（上传、patch 分镜、patch 设置、patch 制作信息、评审、chat、apply、run、提交复审）都在**同一项目锁**内。

---

## 8. 分辨率与 4K

- **新建项目弹窗预设**：`960 × 540 · 草稿`、`1280 × 720 · HD`（默认）、`1920 × 1080 · FHD`、**`3840 × 2160 · 4K UHD`**，也可手填宽高（上限 3840 × 2160；16:9 项目请保持比例）。选 4K 时提示「真实生成图约 1–3 MB/帧（占位图更小），逐帧合成与编码明显变慢，适合终稿 / 交付；建议先用 HD 走通流程」。
- **校验边界**：Web `create_project` 要求 64–3840 × 64–2160；`FormatSpec.width / height` 在模型层收紧为 `16–3840` / `16–2160`（`sakuga init` 与直接构造 `ProjectSpec` 也受约束；schemas 已重新导出）。帧率仍为 24 / 25 / 30；字符设定图固定 768×512（不参与合成）。
- **4K 实测（mock 占位，16 逻辑核 / Pillow / ffmpeg，Windows）**：
  - 画一张 4K mock 占位图约 0.07–0.11 s；1 秒（24 帧）4K 项目全流程（21 张 4K 项目分辨率图 + 6 张 768×512 设定图）**约 18.4 s**（其中合成 ~15.6 s，剪辑 ~1.2 s），validate 37/37 通过，ffprobe 确认 3840×2160；
  - `render_cut` 4K：静态镜头约 **173 ms/帧**，带运镜（T·U + 淡入淡出）约 **565–610 ms/帧**（PNG 保存 ~61 ms、合成 ~109 ms、缩放 ~100 ms）；峰值内存约 **0.6–0.62 GB**（1080p 同项目约 0.45–0.5 GB）；占位帧约 45–94 KB，60 秒成片约需 4–14 分钟渲染（视运镜）；真实细节图 PNG 会大一个量级（1–10 MB/帧），60 秒整集帧目录可达数 GB；
  - 真实 provider（参考适配器）会把 ≤1536px 的 API 出图 LANCZOS 放大到 3840×2160（不是真 4K 生成）；预检会把整张 4K PNG 以 base64 发送，真实多 MB 图时请求体可能很大。
  - 结论：4K 已可完整走通（创建 / 校验 / 生成 / 合成 / 校验 / 报错回滚），建议**流程用 HD 迭代、终稿再 4K**；长片 4K 前需注意 ffmpeg 超时（单 cut 编码 600 s、拼接 1200 s）与内存（两个 4K 项目同时运行可能 >1.2 GB）。

---

## 9. API 一览

| Method | Path | 说明 |
|---|---|---|
| GET | `/api/health` | 版本探活 |
| GET | `/api/meta/gates` | `checklists/gates.yaml` 解析结果 + 关口中文标签 |
| GET | `/api/projects` | 项目列表（complete / next / cuts 统计 / pending_count / 解析错误） |
| POST | `/api/projects` | 新建项目（→ `projects/<id>/`；4K 允许） |
| GET | `/api/projects/{pid}` | 总览：spec、state、pending、next、分镜摘要、`storyboard_editable*` / `design_editable*`、素材、校验摘要 |
| GET / POST | `/api/projects/{pid}/sources` | 素材列表 + 文本预览 / multipart 上传登记（≤40 MB） |
| GET | `/api/projects/{pid}/docs/{name}` | `source_analysis · source_index · story_bible · series_plan · screenplay · storyboard · registry · art_bible · edit_list · dialogue_timing · episode_qc` |
| GET | `/api/projects/{pid}/design` | registry + 角色 sheet 列表 + art_bible + `editable / edit_reason` |
| PATCH | `/api/projects/{pid}/design/characters/{character_id}` | 在线改角色设定（白名单字段；窗口见 §5.2） |
| PATCH | `/api/projects/{pid}/design/art` | 在线改美术设定（`style_guide` 合并 / `notes` / `color_script`） |
| POST | `/api/projects/{pid}/design/submit` | 设定打回后的修订提交复审 |
| GET | `/api/projects/{pid}/storyboard` | 分镜全文 + `editable / edit_reason` |
| PATCH | `/api/projects/{pid}/storyboard/cuts/{cut_id}` | 在线编辑单个 cut（白名单 + 全量校验） |
| PATCH | `/api/projects/{pid}/storyboard/cuts` | 原子编辑多个 cut，body `{"patches": {cut_id: patch}}`（改时长时补偿总帧数；任一失败全部不写） |
| POST | `/api/projects/{pid}/storyboard/submit` | 分镜打回后的在线修订提交复审 |
| GET | `/api/projects/{pid}/cuts` | CUT 列表（spec + state + 缩略图） |
| GET | `/api/projects/{pid}/cuts/{cut_id}` | cut 详情：spec、state、六阶段 artifact / qa / timesheet、该 cut 评审记录 |
| GET | `/api/projects/{pid}/cuts/{cut_id}/context?frame=N` | 该帧上下文（drawing_ref / camera / dialogue / sfx / bgm / atmosphere / fps / duration） |
| PATCH | `/api/projects/{pid}/cuts/{cut_id}/production` | `assignee` / `due_date` / `production_notes`（多余字段 422） |
| GET | `/api/providers` | 模型 Provider 列表 + 配置状态（openai 的 Key 掩码 / 来源 / Base URL / 模型 / 默认值）+ `settings_file`；不含明文 Key |
| PUT | `/api/providers/{name}` | 保存 openai 的 API 设置（`api_key / clear_api_key / base_url / llm_model / vision_model / image_model`）→ `config/providers.local.json`；返回掩码后的 provider 状态 |
| DELETE | `/api/providers/{name}` | 清除网页保存的该 provider 设置（回退到环境变量 / `pipeline.yaml`） |
| POST | `/api/providers/{name}/test` | 测试连接（可带 `{api_key?, base_url?, llm_model?}` 临时覆盖，不保存）→ `{ok, model, latency_ms, reply_ok, error}` |
| GET / POST | `/api/projects/{pid}/chat` | AI 助手对话与提案：读取 / 发送一条消息（`{message, provider, context}`） |
| POST | `/api/projects/{pid}/chat/proposals/{proposal_id}/apply` | 应用修改方案（校验窗口 + `base_sha`；应用后自动重送审） |
| POST | `/api/projects/{pid}/chat/proposals/{proposal_id}/dismiss` | 放弃修改方案 |
| POST | `/api/projects/{pid}/chat/clear` | 清空本项目对话与提案 |
| POST | `/api/projects/{pid}/run` | 启动生成作业（后台线程） |
| GET | `/api/jobs/{job_id}` | 作业状态与结果 |
| POST / GET | `/api/projects/{pid}/reviews` | 出具评审（通过 / 打回 / 重新打开 / corrections） / 历史 |
| GET | `/api/projects/{pid}/ledger` · `/runs` | 账本 / 运行记录原始 JSONL |
| GET | `/api/projects/{pid}/report` · `/validate` | 指标报表 / 全量契约校验 |
| GET | `/api/projects/{pid}/file?path=...` | 读取项目内文件（PNG / MP4 / JSON 等；越界 403） |
| GET | `/{path}` | SPA 静态资源与回退（未构建时返回 JSON 提示；`/api/*` 永不落到 SPA） |

错误格式统一为 `{"detail": "..."}`；422 请求体 / 校验错误，409 状态或锁冲突，404 不存在，403 路径越界，413 上传过大。

---

## 10. 代码结构

```
src/sakuga/
├── editing.py         # ★ 在线编辑窗口 + 校验 + AI 修图 / 设定补丁原语（Web 与助手共用）
├── assistant.py       # ★ 对话端口：chat.json 存储、提案 apply/dismiss、工具执行、mock 规划、LLM 协议、搜索
├── websearch.py       # ★ 无 Key 联网搜索（DuckDuckGo HTML → 360 回退，永不抛异常）
├── providers/settings.py  # ★ 「API 接入」：本地保存 config/providers.local.json + env/.env + pipeline.yaml 解析、校验、测试连接
├── web/
│   ├── app.py         # FastAPI 路由、请求体、错误处理、SPA 回退
│   └── service.py     # Workspace：项目发现、锁、job、文档、分镜/设定/制作信息编辑、chat、评审、context
├── stages_cut.py      # run_layout / run_genga / run_finish / run_background 支持 extra_instruction
├── stages_episode.py / timesheet.py / render.py / qa.py / models.py / state.py / engine.py …
prompts/assistant.md   # 真实模型的对话助手 JSON 协议与工具说明
web/
├── index.html / package.json / vite.config.ts / tsconfig.json
└── src/
    ├── main.tsx / App.tsx        # 壳：顶栏、侧栏、工顺路由、作业轮询、评审/新建/署名弹窗、助手状态、深链
    ├── api.ts / types.ts         # API client 与契约类型（含 chat 类型）
    ├── pipeline.ts               # 阶段/关口说明、状态文案、目标阶段选项、格式化
    ├── workorder.ts              # ★ 工顺模型：6 步定义、状态推导、当前步骤、下一步、cut 进度、可运行阶段
    ├── flow.ts / timesheet.ts    # 节点图坐标 / 状态聚合；前端版 frame_context
    ├── styles.css                # 双主题 token + 全部组件样式（含工顺 / 助手 / 浮窗）
    └── components/
        ├── WorkView.tsx          # 工顺侧栏 WorkOrderNav、步骤头、内联审稿条 GateDock、6 个步骤页
        ├── AssistantPanel.tsx    # AI 助手面板 + 浮动入口 + 消息 / 修图卡 / 方案卡 / 搜索卡
        ├── ProviderDialog.tsx    # 「API 接入」弹窗：API Key（掩码）/ Base URL / 模型 / 测试连接 / 保存 / 清除
        ├── CutWorkspace.tsx      # 作画工作台（CutNowBar 当前工序、帧查看器、此帧信息、律表、产物、右栏）
        ├── TimesheetGrid.tsx     # 律表（原画/中割、台词/SE/BGM 分行、相机、播放头、拖拽 scrub）
        ├── PreprodView.tsx       # DocPanel：素材/解读/圣经/剧本/分镜/设定/編集 各文档面板 + 上传 + 分镜编辑
        ├── CutEditDialog.tsx     # 分镜在线编辑弹窗
        ├── ReviewDialog.tsx      # 完整评审弹窗（通过 / 打回 / 重新打开 / corrections）
        ├── FlowView.tsx / FlowGraph.tsx / NodeDrawer.tsx   # 全局流程图（次要视图）
        ├── LogsView.tsx / NewProjectDialog.tsx / Modal.tsx / Icons.tsx / ui.tsx
```

前端构建产物在 `web/dist/`（已被 `.gitignore` 忽略；修改前端后运行 `npm run build`；缺失时 `sakuga web` 会给出提示）。

---

## 11. 安全与边界（诚实清单）

| 项 | 现状 |
|---|---|
| 监听地址 | 默认 `127.0.0.1`；**无鉴权、无 HTTPS**，定位单机本地工具，不要直接暴露到公网或共享主机 |
| 路径访问 | 项目 id 正则白名单 + 根目录 `resolve` 校验；文件接口只允许项目内相对路径（绝对路径 400 / 越界 403）；角色 id 正则校验；对话 / 提案均只按 id 操作 |
| 上传 | 单文件 ≤ 40 MB；仅登记（文本类离线提取）；不执行上传内容 |
| 并发 | 单进程 + 每项目一把非阻塞锁；LLM / 搜索 / 修图请求会持有项目锁（单机场景可接受，多用户需改造）；job 只保存在内存，重启丢失（不影响磁盘产物） |
| 状态一致性 | 所有写操作经项目锁串行；`write_json` 原子替换；多 cut 分镜补丁一次校验一次落盘；长任务失败不会把 stage 留在 `running`；AI 修图在打回状态下完成后把 stage 置回 `done` 再置 gate `awaiting_review`，避免引擎重跑覆盖；成片合成失败会把 Gate E 降回待重做；打回 / 重新打开某个 cut 会使已完成的 `assembly` 作废并清空待审的 Gate F；重画源背景会把兼用它的 cut 标记为需要重做（已通过 / 已锁定的兼用 cut 直接拒绝） |
| AI 修改的范围 | 只在人工在线编辑窗口内生效（分镜 Gate A 前、设定 Gate B 前）；已通过 / 已锁定的产物只能由人先「打回 / 重新打开」；分镜与设定修改是「提案 → 人点应用」；修图立即执行但保留旧文件与版本，可再次修或打回 |
| 版本语义 | `genga.json` / `finish.json` / `sheet.json` 的单张 AI 修图属于**在原版本上的修订**（旧文件保留、`*_ai{k}` 命名、notes 记录，不可变 `*_v{n}.json` 快照仍是原始生成版本）；整阶段重生成（layout / background / composite）才会升版本号 |
| 设定修改的持久性 | 只写 `sheet.json` / `art_bible.json` / `registry.json`；之后若重新生成设定（引擎重跑 `run_design`）会以 `story_bible.json` 为源覆盖——需要在故事圣经里同步才算永久 |
| 真实模型 | 选 `openai` 时由网页「API 接入」保存的 `config/providers.local.json` 或环境变量 / `.env`（`OPENAI_API_KEY` 等）驱动，优先级见 §2；`OpenAIAstraProvider` 是参考实现：不支持参考图条件生成 / 图像 edit（修图只是文本 prompt 重新生成），`web_search` 走无 Key 的 DuckDuckGo / 360 而非模型内置搜索；真实可用性需按你的账号核对参数 |
| API Key 存储 | 只保存在本机 `config/providers.local.json`（已 gitignore，`0600`）或环境变量；Web 接口只返回掩码（如 `sk-…7890`），测试连接的报错里也会把 Key 打码；Key 以 `Authorization: Bearer` 发给你配置的 Base URL（默认 `api.openai.com`），无鉴权的本机服务不要暴露到公网 |
| 联网搜索 | 真实访问 `html.duckduckgo.com` 与 `www.so.com`（可能被限流 / 被墙 / 改版）；失败时以错误卡片呈现，不影响其它功能；搜索结果作为不可信外部文本处理并标注来源，不自动写入项目；只保留 / 只渲染 `http(s)` 链接 |
| 离线 | mock 助手与所有编辑 / 修图 / 评审 / 生成功能离线可用；仅「联网搜索」与 `openai` 需要网络 |
| 数据规模 | 列表接口读取全量 JSON / JSONL；cut 列表逐 cut 读缩略图路径；4K 见 §8（HD 迭代优先）；整集 300 cut 未压测 |
| 未做 | 登录 / 多用户 / 权限、实时协同、WebSocket 推送（用轮询）、拖拽调整 cut 顺序 / 拆分 cut、时间线剪辑 UI、分镜面板图、animatic、音声（SE / BGM 仅数据与展示）、按 region 的局部重绘 / mask inpaint |

---

## 12. 测试与验收

- 自动化（`pytest` 共 **103** 项，其中 Web / 助手 / 搜索 / Provider 设置相关 37 项 + 4K 边界断言）：
  - `tests/test_web_api.py`（11 项）：健康 / 关口元数据、项目创建校验（含 4K 边界 3840×2160 ✓、3841 / 4096 / <64 ✗）、项目锁 409、评审必填与错误码、`target_stage` 按关口校验（非法值 409 且不改状态）、打回 + corrections、在线分镜编辑白名单 / 总帧数 / cue 越界 / 台词时机、打回后编辑 + 提交复审幂等、Gate A 锁定后 409、重新打开再编辑、素材上传与临时目录清理、各文档 / 设定读取、cut 实例化、制作信息、帧上下文（氛围 / SE / BGM；未知 cut 与路径穿越式 cut_id → 404）、Gate C/D/E 评审 / 打回 / 重跑 / 重新打开、**Gate F 待审时打回 cut → assembly/final 作废 → 修好后重新剪辑再回到 Gate F**、Gate F 锁定与解锁、报表 / 账本 / 评审列表、validate 失败上报、损坏 `project.yaml` 不拖垮列表、文件越界、SPA 回退。
  - `tests/test_assistant.py`（13 项）：对话持久化 / 校验 / 清空；分镜提案生成 → 应用 → 重复应用 409 → 放弃 → 过期（`base_sha`）409 → 无效时长友好报错 → 无效台词时机拒绝 → 单 cut 默认 C001；角色 / 美术设定提案（特征替换、prompt 同步、registry 同步、`style_guide` 部分合并）、Gate B 关闭后提案应用 409 且助手改报原因、角色 id 穿越拒绝（原语 + workspace 均 422）；原画单张修图（其余原画不动、改前文件保留、`_ai{k}` 递增、QA 按原画替换、打回后修图自动重审且引擎不重跑、Gate D 通过后拒绝）；Layout 修图升版本与打回重审；背景 / 仕上修图自动重合成、单项重新合成、Gate E 打回对象匹配（finish ✓ / composite ✗ / background ✓ / finish ✗）、全套走完到锁定并拒绝修图；角色设定图重画（6 张 + registry 文件同步 + validate 绿）；联网搜索工具成功 / 失败 / 空查询（用桩替换网络）；真实 provider 失败与无法初始化时降级离线助手（**降级时不执行修图：返回「未执行修图」且原画文件不变**）；真实 LLM JSON 协议（工具调用 → 结果回传 → 总结 → 账本记录 assistant/llm；未知工具报错）。回归项：2-cut 项目「无 cut 编号 → 反问」「空白宽容字段编辑」「BGM 氛围 ≠ cut 氛围」「中文景别别名」「时长自动补偿（100/140 帧原子应用，C002 加长从 C001 挪回）」「多 cut 端点原子性 / 总帧数校验」「问句与文字字段不触发修图」；仕上阶段 G 引用路由到仕上、上下文 `drawing_ref` 只用于原画、不带 G 引用时改全部仕上；`genga_qa.json` 空白时修图重建并合并；`reuse_of` 兼用背景联动（已通过 409 → 打回后重画 → 兼用 cut 标 rework → 重跑刷新背景 v2 并重新合成 → Gate E）。
  - `tests/test_websearch.py`（7 项）：DuckDuckGo / 360 解析器（解码跳转、过滤聚合块、重复 URL 去重、丢弃 `javascript:` 等非 http(s) 链接）、DDG 被拦截时回退 360、永不抛异常、查询清洗与结果数截断。
  - `tests/test_provider_settings.py`（6 项）：「API 接入」——初始总览（mock 不可配置 / openai 未配置、默认值与来源）、保存 Key 后接口只回显掩码不回传明文、`config/providers.local.json` 落盘（posix 权限 `0600`）、`get_provider("openai")` 用同一份保存值构造；环境变量回退与优先级（local > env > pipeline.yaml、`api_key:""` 保持不变、`clear_api_key` 回退 env、新 Key + clear 同时给出取新 Key、模型覆盖清除后回退 env / 默认、视觉模型跟随 LLM 模型、DELETE 清除全部）；字段校验（Base URL 协议 / 空白 / 长度、模型名空白 / 超长、Key 空白换行 / 超长、未知字段、未知 provider 404、mock 422、校验失败不写文件也不改已有设置）；测试连接（用保存值 / 表单值临时覆盖不落盘、请求发往 `/responses` 且带 `Bearer` 与模型名、HTTP 401 返回 ok=False 且错误中 Key 被打码、无 Key 时不发请求返回提示、非法覆盖 422）；`.env` 自动加载且不覆盖真实环境变量；`parse_dotenv` / `mask_secret` 辅助函数。
- 手工验收（离线）：`sakuga demo --force` → `sakuga web` → 工作顺序 6 步全绿；打开新项目从「读原作」生成、待审条通过并进入下一步、打回再改；作画步骤切 cut、拖动律表、看此帧信息；AI 助手（`assistant=1`）里让 AI 改氛围 → 应用、修 G1 → 看改前改后、搜一下 → 看结果；浅色 / 深色主题各过一遍，控制台无报错。
