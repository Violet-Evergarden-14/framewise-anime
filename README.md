# 逐格 FRAMEWISE

**AI 动漫制作框架 · AI Anime Production Framework**

[![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Tests](https://img.shields.io/badge/tests-108%20passed-2ea44f)](tests/)
[![Web](https://img.shields.io/badge/Web-React%20%2B%20FastAPI-ff5b3d)](web/)
[![License](https://img.shields.io/badge/license-MIT%20OR%20Apache--2.0-blue)](#许可)
[![UI](https://img.shields.io/badge/界面-纯中文-1f2328)](docs/10_build_and_selfcheck.md)

> **逐格 FRAMEWISE** 是一个开源的 AI 动漫制作工作台：把「读原作 → 改编写剧本 → 画分镜 → 定设定 → 作画 → 编辑终审」整条动画生产流程串成一条可运行的工作顺序。AI 负责出稿和自检，确定性代码负责时间轴、分层与合成，你只在关口做审稿和决策。内置离线示例，不填任何 API Key 就能从原作一路跑到成片。

**FRAMEWISE** is an open-source **AI anime production framework & pipeline**: LLM and image models draft the storyboard, key animation, in-betweens and cel layers; deterministic code owns the timesheet, layer stack and compositing; an AI self-check pins every defect right on the frame for one-click fixing; humans approve at animation-director gates. Works fully offline with a built-in mock provider, or plug in OpenAI-compatible models.

![搭建工作台](docs/screenshots/studio-dark.webp)

## 功能

### 工作顺序：6 步走完整条流程
- **读原作 → 定改编写剧本 → 画分镜 → 定设定 → 作画 → 编辑·终审**，每步一页，状态一目了然。
- 每一步生成后停在你面前：清单式审稿、「通过并进入下一步 / 仅通过 / 打回并写修改意见」。
- 打回会自动作废下游并带上意见重做；已通过的关口可以重新打开；全程版本化、可追溯。
- **在线改稿**：分镜定稿前可直接在网页里改时长、景别、运镜、台词、氛围、音效 / 音乐帧区间；角色与美术设定定稿前可直接改字段。保存即校验（总帧数必须对得上），改完提交复审，不用重跑。

### 作画工作台：从线稿往上搭
每个 CUT 定下来之后，画面不再是几张阶段图，而是一条图层栈：
- 步骤：构图线稿 → 原画线稿 + 律表 → 动画中割线稿 → 上色（底色平涂 → 阴影 → 高光 → 线稿描线 → 上色成稿）→ 背景三层 → 逐帧合成。
- **搭建进度**：拖动滑杆（或点 ▶ 从头播放演示），从线稿底子开始，背景、底色、阴影、高光、线稿、成片帧一层一层叠上去。
- **图层栈**：自上而下列出所有图层，任意一层都能单独开关；「叠线稿」把线稿半透明压在画面上核对对位；「看成片」切到成片视频。
- **搭建机制卡**：点任意一步，看这一步「谁来做 / 输入 / 搭建动作 / 产出 / 自检项 / 不过怎么办」；合成步骤附每一帧的叠加顺序。

### AI 自检：问题直接钉在图上
- **代码自检**：漏涂、颜色越出线稿、颜色偏离色指定、图层叠加与成稿不一致、停顿帧闪烁、计划外黑帧、空白线稿。
- **视觉预检**：模型对照参考图（线稿、角色设定、色指定）检查构图、原画、上色、背景，返回**带位置框**的问题，分 S1 必改 / S2 应修 / S3 小瑕。
- 每个问题以编号钉显示在画面的对应位置，点开看说明、坐标、发现方式，并给出定位框。
- 问题列表支持「重新自检」，已处理记录可回看。

### 一键修复 & 图上标注
- **一键补涂**：按色指定自动填上漏涂区域；**颜色吸附**：把偏离色板的颜色吸回最近色指定；**擦除溢色**：清掉越出线稿的颜色。修完自动重算成稿、重新合成。
- **让 AI 重画**：原画、上色、构图、背景或成片，按说明只重画那一张并自动送回待审；也可以「一键修复全部」。
- **图上标注**：觉得哪里不对，点「+ 图上标注」在画面任意位置落框，写一句说明，选分级，直接「标注并让 AI 修」或仅保存标注。
- **自检校准**：每次在关口通过 / 打回，都会和当时自检状态对照记录，实时显示「打回时自检漏检率」——人审始终是终审，自检不自动跳过关口。

### AI 助手（对话端口）
- 用自然语言让它改分镜（氛围、台词、时长）、改设定（服装、色调）、重画某张原画 / 上色 / 背景 / 构图 / 合成、重新合成成片。
- 改分镜 / 设定先给「修改方案」，点应用才生效；修图直接重画并保留改前 / 改后对比。
- 内置**联网搜索**（DuckDuckGo → 360 回退），可以查「夏日车站构图参考」这类资料。

### API 接入
- 网页右上角「API 接入」：填 API Key、Base URL、语言 / 视觉 / 图像模型名，测试连接后保存即用；Key 只保存在本机（带掩码，不回显）。
- 顶栏 Provider 一键切换 `mock（离线）` ↔ `openai（真实模型）`；参考图会作为图像输入传给模型。
- 未接入模型时，内置 **mock provider** 也能完整跑通所有阶段（占位图 + 确定性流程）。

### 逐帧信息与律表
- 律表时间轴：原画 / 中割编号、台词、效果音、音乐（帧区间）、相机运动，点哪一帧看哪一帧。
- 「此帧信息」面板：当前画号、相机缩放、台词、SE、BGM、氛围。

### 分辨率与界面
- 新建项目预设 960×540 / 1280×720 / 1920×1080 / **4K（3840×2160）**，24 / 25 / 30 fps。
- 深色「夜间工作室」（默认）与浅色「纸面工作室」两套主题；**纯中文界面**。
- 全局流程图（节点图）与「记录与校验」（账本、评审记录、产物校验、报表）。
- 内置示例项目《风铃与旧车站》：3 个 cut、12 秒、24fps；打开网页默认停在 C003 成片审，图上带 1 个真实的自检问题等你一键修复。

| 图上问题钉 + 一键修复 | 从线稿往上搭（搭建进度） |
|---|---|
| ![问题钉](docs/screenshots/issue-pin.webp) | ![搭建进度](docs/screenshots/build-up.webp) |

| 浅色主题 | 画分镜 |
|---|---|
| ![浅色主题](docs/screenshots/studio-light.webp) | ![画分镜](docs/screenshots/storyboard.webp) |

![全局流程图](docs/screenshots/flow.webp)

## 快速开始

环境：Python ≥ 3.11、[uv](https://docs.astral.sh/uv/)；`ffmpeg` 可选（有则编码 mp4，无则仍输出帧序列和全部 JSON）；Web 工作台需要 Node 20+ 构建前端。

```powershell
cd framewise-anime
uv venv .venv --python 3.12
uv pip install --python .venv\Scripts\python.exe -e ".[dev]"
.\.venv\Scripts\python.exe -m pytest -q      # 108 passed

# 1) 生成离线示例（约 2–3 分钟，3 cut / 12 秒，停在 C003 待审）
.\.venv\Scripts\python.exe -m sakuga demo --force

# 2) 构建前端（仓库不包含构建产物，首次需要）
cd web
npm install
npm run build
cd ..

# 3) 启动工作台 → 浏览器打开 http://127.0.0.1:8000
.\.venv\Scripts\python.exe -m sakuga web
```

> 也可以在网页里点「新建」创建自己的项目：上传原作（txt / md / docx），按顶部工作顺序一步步生成、审稿。

### 常用命令（`python -m sakuga`，或安装后的 `framewise` / `sakuga`）

| 命令 | 作用 |
|---|---|
| `demo [--force]` | 生成离线示例项目 |
| `web [--port 8000] [--no-browser]` | 启动网页工作台（FastAPI + 已构建的前端，仅监听本机） |
| `init <目录> --title … --runtime … --width … --height …` | 新建项目 |
| `intake <目录> <文件> --kind novel\|manga\|script\|notes` | 登记原作素材 |
| `run <目录> [--provider mock\|openai]` | 推进到下一个需要人工评审的关口 |
| `status <目录>` / `report <目录>` | 查看状态 / 出报表 |
| `review <目录> --gate <gate> --decision approve\|request-changes …` | 在命令行完成关口评审（含 `--cut`、`--target-stage`、`--correction`、`--reopen`） |
| `validate <目录>` | 校验全部产物 |

### 接入真实模型

- 网页右上角钥匙图标（「API 接入」）→ 填 `API Key` / `Base URL` / 模型名 → 测试连接 → 保存并切换到 `openai`。
- 或者用环境变量：`OPENAI_API_KEY`、`OPENAI_BASE_URL`、`SAKUGA_LLM_MODEL`、`SAKUGA_VISION_MODEL`、`SAKUGA_IMAGE_MODEL`（参考 `.env.example`）。

## 仓库结构

```
src/sakuga/            Python 包（管线引擎、阶段实现、渲染、自检、Web 后端）
  web/                 FastAPI 服务（app.py 路由、service.py 业务）
  providers/           mock 离线 provider + openai 参考适配器 + API 接入设置
web/                   前端（React + Vite + TypeScript，样式在 studio.css）
prompts/               各阶段提示词模板（含自检 bbox 协议、AI 助手协议）
schemas/               23 个产物的 JSON Schema
checklists/gates.yaml  9 个关口的审查清单与红线
docs/                  文档（见下）与界面截图
examples/demo-short/   离线示例项目《风铃与旧车站》
tests/                 108 个 pytest 用例
```

## 文档

| 文档 | 内容 |
|---|---|
| [02_full_pipeline.md](docs/02_full_pipeline.md) | 全流程：P0 立项 → P1 原作解读 → … → C1–C6 单 cut 流水线 → 后期 |
| [10_build_and_selfcheck.md](docs/10_build_and_selfcheck.md) | 搭建工作台（从线稿往上搭）、AI 自检、一键修复、校准、接口与界面 |
| [09_web_tool.md](docs/09_web_tool.md) | Web 工作台：工作顺序、在线编辑、AI 对话端口、4K、API 一览 |
| [05_gates_and_qa.md](docs/05_gates_and_qa.md) | 关口清单、评审记录、返修协议与自动 QA 指标 |
| [06_architecture.md](docs/06_architecture.md) | 架构与实现、扩展指南、当前边界 |
| [04_data_contracts.md](docs/04_data_contracts.md) | 产物与数据契约（每个 JSON 的字段语义） |
| [03_source_and_design.md](docs/03_source_and_design.md) | 原作理解、改编、角色与美术设定 |
| [01_industry_workflow.md](docs/01_industry_workflow.md) | 动画工业化流程参考 |
| [07_cost_and_metrics.md](docs/07_cost_and_metrics.md) · [08_roadmap.md](docs/08_roadmap.md) · [99_glossary.md](docs/99_glossary.md) | 成本与指标 · 路线图 · 术语表 |

## 测试

```powershell
.\.venv\Scripts\python.exe -m pytest -q     # 108 passed
```

覆盖：状态机与关口回路、律表、Schema 同步、端到端示例、Web API、AI 助手、联网搜索、Provider 设置、分层搭建 / 像素自检 / 一键修复 / 校准等。

## 许可

本项目采用**双许可**：你可以任选其一，按 [Apache License 2.0](LICENSE-APACHE) 或 [MIT License](LICENSE-MIT) 使用本项目（`MIT OR Apache-2.0`）。参与贡献即表示你的贡献按同样方式双许可。

## 说明与边界

- 离线示例里的图片是代码画的占位图，**只用于演示流程与功能**，不代表真实模型的出图质量。
- 当前前端为纯中文界面；真实模型路径为参考适配器，接不同供应商时可能需要按接口调整 `src/sakuga/providers/`。
- 接入真实模型前请自行确认供应商条款、数据合规与 AI 生成内容标识要求（发布地区的法规与平台政策）。
- 本仓库不包含任何第三方 IP 素材；示例角色与故事为原创占位内容。
