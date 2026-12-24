# 10 · 搭建工作台（从线稿往上搭）与 AI 自检

> 每个 cut 定下来之后，画面不再是一张张“阶段图”，而是一条**自下而上搭出来的图层栈**；
> 每搭一步都有明确的搭建机制，并且由 AI 自检在**图上对应的位置**提出问题 → 一键修 → 重检。
> 代码：`build.py`（搭建清单 + 机制目录）、`pixelqa.py`（确定性像素自检）、`layers.py`（上色分层）、
> `issues.py`（问题账本 / 修复 / 校准）、`context.py`（视觉预检 → 带位置的问题）、`web/service.py`（接口）、
> `web/src/components/BuildStudio.tsx` + `web/src/studio.css`（界面）。

## 1. 一个 cut 的搭建流程（全中文界面）

| 步 | 步骤 | 谁来做 | 输入 → 搭建动作 → 产出 | 自检 |
|---|---|---|---|---|
| C1 | 构图线稿 | LLM 规划 + 图像模型 | 分镜（景别/机位/运镜/氛围）+ 角色设定 → 构图方案 → 构图线稿 → `layout_v{n}.png` | 构图服从分镜、透视与视平线、人物比例与站位 |
| C2 | 原画线稿 + 律表 | LLM + 图像模型 + 代码 | 构图线稿 + 在型锚点 → 关键姿态线稿 `G1…Gn` → 代码按“帧号 = 时间 × 帧率”展开律表 | 服从构图、在型、线稿闭合可中割、关键帧与律表合法 |
| C3 | 动画中割线稿 | 代码 + 图像模型/插值 | 原画 G* + 律表 → 原画格复用、中割格逐张补线稿 `I*` | 每帧有画、文件可读、线稿非空白 |
| C4·1 | 底色平涂 | 图像模型 / 代码 | 动画线稿 + 色指定 → 闭合区域内铺平涂底色 → `v{n}_{画号}_base.png` | **无漏涂**（线稿围住的透明洞）、主色符合色指定（ΔE00 ≤ 12） |
| C4·2 | 阴影层 | 图像模型 / 代码 | 底色 → 统一光源方向的暗部 → `_shadow.png` | 不越出线稿轮廓 |
| C4·3 | 高光层 | 图像模型 / 代码 | 底色 + 阴影 → 头发/眼睛亮部 → `_highlight.png` | 不越出线稿轮廓 |
| C4·4 | 线稿描线层 | 图像模型 / 代码 | 动画线稿 + 线色 → 清线描边压在颜色层最上面 → `_line.png` | 线稿闭合（作为轮廓依据） |
| C4·5 | **上色成稿** | 代码（确定性叠加） | 底色 → 阴影 → 高光 → 特效 → 线稿 自下而上叠加 → `_color.png` | **重算图层栈 == 成稿**；VLM：上色服从线稿、符合色指定 |
| C5 | 背景三层 | 图像模型（与 C2–C4 并行） | 构图线稿 + 美术设定 + 时间带 → far / mid / fg 三层（视差 0 / 0.25 / 0.6） | 符合美术设定、分层干净 |
| C6 | 合成（逐帧构建） | 代码（确定性渲染） | 律表 + 成稿 + 背景三层 + 相机/转场/台词 → 逐帧：背景 far → mid → fg（各自按视差做相机变换）→ 角色成稿 → 相机运动 → 台词字幕 → 转场渐变 → 编码 | 帧齐全、**停顿帧之间不闪烁**、无计划外黑帧、视频已编码 |

- **图层顺序（z 序，自下而上）**：背景 far(100) → mid(110) → fg(120) → 底色(200) → 阴影(210) → 高光(220) → 特效(230) → 线稿(240) → 成稿(250) → 合成成片帧(300)。
  `FinishDrawing.files[0]` 永远是 `combined` 成稿（渲染器与 AI 修图依赖它）；其余图层带 `role / z / opacity / blend / method`。
- **两种后端**：
  - 离线 mock：`mock_art.draw_finish_layered` **真的从线稿往上画**——分别画出底色、阴影、高光、线稿四张 RGBA，再用确定性叠加合成 `combined`。
  - 真实模型：图像模型通常只出一张扁平彩稿，`layers.decompose_combined` 做“**先合后拆**”（按线色/色指定把成稿像素分到 线稿 / 底色 / 阴影 / 高光），保证重算一致；将来模型支持分层输出时契约不变。
- **离线演示用缺陷**：mock 在 v1 的 `G1` 上会漏涂裙子底色（真实漏涂），供“自检发现 → 图上定位 → 一键修复”完整走通；`inject_defect` 由 `run_finish` 传入，真实 provider 忽略该字段。
- **合成记录**：`RenderPlan.passes[]` 写入每个合成步骤（`bg.far/mid/fg`、`cel`、`camera`、`subtitle`、`transition`、`encode`），界面直接展示。

## 2. AI 自检：三个裁判 + 一个回流

“AI 自监督”在这里落地为**AI 自检 + 人在关口终审 + 差异回流校准**：

1. **确定性校验（零成本，出数字和位置）** — `pixelqa.py`
   - 漏涂：线稿轮廓内的透明连通域（边界相邻颜色 → 最近色指定 → 修复颜色）；
   - 溢色：线稿轮廓外的颜色像素（轮廓由线稿封闭区域经扫描线洪泛得到）；
   - 色指定：底色主色聚类与色板 CIEDE2000 色差（阈值 12，最小占比 0.8%）；
   - 重算一致：由下往上重算的图层栈 vs 成稿（预乘 alpha 后平均绝对差 ≤ 3、变化像素 ≤ 1%）；
   - 序列：停顿帧（同一张画）之间亮度差 > 4/255 记为闪烁；渐入渐出之外亮度 < 3 记为黑帧；
   - 线稿空白/涂满保护（墨线覆盖率 0.2%–75%）。
2. **视觉预检（VLM，带参考图，出带位置的问题）** — `prompts/qa_precheck.md` + `context.checked_image`
   - 构图 / 原画 / 背景沿用原有预检，并解析 `issues[]`；**上色成稿新增 VLM 预检**（`_finish_vlm_check`：关键画 `G*`，看“成稿 + 线稿层 + 原画”，检查 `finish_follows_line_art` / `finish_matches_color_design`）；
   - 每条 issue：`{check, title, detail, severity S1/S2/S3, bbox [x0,y0,x1,y1]（0–1 归一化）, fix_hint}`；没返回的检查项按 fail-closed 记失败；
   - 参考图作为真正的图像输入：`StageContext` 在 provider 边界把 refs 解析为绝对路径（`ImageRequest.project_root` 供适配器解析相对路径），`OpenAIAstraProvider.generate_image` 用 Responses API 的 `image_generation` 工具把参考图作为 `input_image` 发送（失败时回退到 `/images/generations`）。
3. **修复回路** — `issues.fix_issue`
   - 确定性修复（只动该画号，原文件保留，新文件 `v{n}_{画号}_fix{k}_*.png`，随后重算成稿并重跑该画号自检）：
     `fill`（按色指定补涂漏涂区域）、`recolor`（偏离色指定 → 吸附回最近色指定）、`clip`（擦除轮廓外溢色）；
   - 模型修复 `retouch`：复用 `editing.retouch_genga`（单张原画）/ `regenerate_layout` / `retouch_finish` / `regenerate_background` / `rerender_composite`，指令自动带上问题位置（`x 0.55–0.67、y 0.45–0.59，只改这一带`）；修完自动重新合成并回到待审；
   - 护栏：全片锁定 / 成片审已通过 / 原画审未通过 / 上色未就绪 → 409 并给出明确提示；门禁升级规则不变。
4. **回流校准（“自监督”的闭环）** — `logs/calibration.jsonl`
   - 每次人工关口结论与该 cut 当时未关闭的自检问题对照，记 `agree_pass / agree_reject / ai_pass_human_reject / ai_flag_human_approve`；
   - `GET /api/projects/{pid}/selfcheck` 给出漏检率（人审打回但自检无问题 ÷ 人审打回）与误报率；界面「自检校准」实时显示。
   - **人审始终是终审**：自检通过只表示“没发现问题”，不自动跳过关口。

## 3. 问题账本 `qa/issues.json`

路径：`episodes/<ep>/cuts/<cut>/qa/issues.json`（`IssueBook`：`issues[]` + `history[]`）。

```json
{
  "issue_id": "I001", "stage": "finish", "drawing_ref": "G1",
  "file": "episodes/ep01/cuts/C003/finish/v1_G1_base.png",
  "code": "fill_hole", "source": "deterministic",
  "title": "底色漏涂：服装主色",
  "detail": "线稿围出的闭合区域里没有涂色（面积 6206 px）。按周围颜色判断应填色指定「outfit_main」#E8EEF6。",
  "severity": "S2", "region": {"x": 0.4516, "y": 0.5333, "w": 0.0969, "h": 0.0944},
  "fix_kind": "fill", "fix_params": {"slot": "outfit_main", "bbox_px": [582, 387, 116, 61]},
  "status": "open", "fix_note": "", "fingerprint": "…", "created_at": "…", "resolved_at": ""
}
```

- `region` 是相对整帧的 0–1 归一化坐标，所有同尺寸图层共用，所以问题可以钉在任意可见层上；
- `status`：`open / fixed / dismissed / superseded`；重新跑某阶段自检时，同一范围（阶段 + 画号）内不再报的旧问题自动 `superseded`；人工标注（`source="human"`）不会被自动覆盖；
- `fix_kind`：`fill / recolor / clip / rerender / retouch / none`；`code`：`fill_hole / color_bleed / color_mismatch / stack_mismatch / flicker / black_frame / blank_drawing / human_note / vlm:<check>`。

## 4. 接口一览（Web API）

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/meta/mechanisms` | 全流程机制目录（cut 10 步 + 剧集 6 步） |
| GET | `/api/projects/{pid}/cuts/{cut}/build?frame=N` | 搭建清单：`steps[]`（机制 + 状态 + 图层 + 未关闭问题数）、`stack[]`（该帧自下而上图层，带 `rev` 防缓存）、`comp_passes[]`、`issues[]`、`summary` |
| GET | `/api/projects/{pid}/cuts/{cut}/issues` | 问题账本 + 校准统计 |
| POST | `/api/projects/{pid}/cuts/{cut}/issues/scan` | 重跑确定性自检（`{stage?, drawing_ref?}`），刷新 `*_qa.json` 与账本 |
| POST | `/api/projects/{pid}/cuts/{cut}/issues` | 人工图上标注（`stage / drawing_ref / file / region{x,y,w,h} / title / detail / severity`） |
| POST | `/api/projects/{pid}/cuts/{cut}/issues/{issue_id}/fix` | 一键修复（`{provider}`）；返回 `fix_note / rerendered / rerender_note / after_file / issue` |
| POST | `/api/projects/{pid}/cuts/{cut}/issues/fix-all` | 修复全部可自动修复的问题（确定性优先） |
| POST | `/api/projects/{pid}/cuts/{cut}/issues/{issue_id}/dismiss` | 忽略 |
| GET | `/api/projects/{pid}/selfcheck` | 自检校准：漏检率 / 误报率 / 各关口统计 / 各 cut 未关闭问题数 |

## 5. 工作台界面（`BuildStudio`）

Cut 工作台重组为三栏「搭建工作台」：

- **搭建流程（左）**：10 步生产流程（从构图线稿到合成），每步状态灯、并行标记（背景与动画并行）、未关闭问题数；点击看机制卡。
- **画布（中）**：只是可见图层的叠加结果（参照线稿 → 背景三层 → 底色 → 阴影 → 高光 → 线稿 → 合成帧）。
  - **搭建进度滑杆 / ▶ 搭建演示**：从线稿底子开始逐层往上加，随时停在任意一层；可点刻度直达；「叠线稿」把线稿半透明压在画面上核对对位；
  - **图上的问题钉**：S1 红 / S2 橙 / S3 蓝编号钉在 `region` 中心，选中显示定位框；多个问题钉在对应画号上（帧跳到该画号时出现）；
  - **「+ 图上标注」**：点画布任意位置落下标注框 → 填标题 / 说明 / 分级 →「标注并让 AI 修」或「仅保存标注」；
  - **图层栈**：自上而下列出所有图层（含缺失占位），可单独开关任意一层、看来源（模型 / 代码）与问题数；底部「参照线稿」可切换构图 / 原画 / 动画线稿参照；
  - **逐帧传输条**：上一帧 / 播放 / 下一帧 / 帧滑杆 / 时间码；「看成片」切到成片视频。
- **自检面板（右）**：
  - 选中问题时：严重级别、说明、位置（0–1 坐标）、发现方式（代码自检 / AI 视觉预检 / 人工标注）、操作按钮（一键补涂 / 让 AI 重画 / 忽略）与修复结果；
  - 自检结果列表：未关闭问题（带修复方式标签）、「重新自检」「一键修复全部」、已处理记录（可展开）、**自检校准**条；
  - 机制卡：选中步骤的「谁来做 / 输入 / 搭建动作 / 产出 / 自检项 / 不过怎么办」，合成步骤附逐帧 `合成步骤` 列表。

界面默认深色「夜间工作室」主题，可切换浅色「纸面工作室」；界面文案为纯中文。

## 6. 边界（诚实清单）

- 离线 mock 的 `inspect` 仍未真正看图（视觉预检返回通过）；演示里的问题是**代码自检**发现的真实像素缺陷；真实 VLM 的 `issues` 解析已就绪（`context._parse_vision_issues`），但需接入真实模型后在样片上校准阈值与漏检率。
- 修复边界：`fix` 的确定性修复只处理上色分层（补涂 / 吸附 / 擦除溢色）；其他阶段与 VLM 问题走「让 AI 重画」（真实模型下仍是整张按指令重新生成，参考图已作为图像输入，但还没有 mask / inpaint 局部像素编辑）。
- 局部重画后的 `palette_checked` 仍只表示文件可读；色板 ΔE 结果体现在 `colors_match_palette` 检查项。
- 闪烁检测只比较同一张画的停顿帧（不把合法的作画变化当成闪烁）。
- 校准记录目前只统计 cut 级关口（构图 / 原画 / 成片）；剧集级关口后续可并入。
- 真实适配器的 `image_generation` 参考图路径为参考实现，未对线上 API 做回归测试（有离线单测覆盖请求体与解析）。
