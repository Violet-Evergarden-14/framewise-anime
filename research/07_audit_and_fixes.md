# Research 07 · 审计记录（2026-12-23 凌晨）

交付前用 6 个独立审查视角（需求覆盖 / 文档一致性 / 文档-代码一致 / 代码 bug / 可行性 / 事实核查）对 `D:\Projects\sakuga` 做了一轮只读审计，共 70 条发现（high 14 / medium 32 / low 24）；high 级发现逐条由独立 verifier 对抗式核实。审计期间仓库在并发修复，部分高层发现被 verifier 判为“已在当前工作区修复或文档已披露”（详见 workflow 运行日志）。

## 已修复的代表性问题（按来源）

**文档-代码一致性**
- Gate D（genga 关口）现在支持 `--target-stage layout` 回溯 C1（state.py + 测试 + docs/06 表）。
- `run_storyboard` 强制校验 `total_duration_frames == round(target_runtime_sec × fps)`；`assembly` 增 `episode_duration_matches_target`；`Storyboard` 增 fps 枚举校验与 `reuse_of` 顺序校验。
- 剧集级 vs cut 级版本规则在 docs/02·04·05·06 统一；cut 阶段写 `<stem>_v{n}.json` 不可变副本；`--reopen` 重新打开已通过关口（含 final 解锁 cuts）。
- `sakuga validate` 覆盖产物引用的媒体文件存在性、合成帧数与 `episode.mp4`；`--json` 只输出纯 JSON；损坏的 state/JSONL 报为失败而不崩溃。
- `PAN` ±3% 与实现对齐；parallax 倍率写明 `1 + parallax`（1.0×/1.25×/1.6×）；`INT/EXT/INT-EXT` 统一为 `INT | EXT | INT/EXT`；runs.jsonl 字段名与实现对齐；测试数更新。

**代码 bug**
- 重编码失败不再残留旧 `cut.mp4`：编码前删除旧文件、输出版本化 `cut_v{n}.mp4`，`assembly` 只接受 `composite.output_video`（不回退计划路径），ffmpeg 可用时编码失败为 error 级。
- `KeyboardInterrupt`/强杀：`except BaseException` 回滚 + `Engine` 启动时把遗留 `running` 阶段恢复为 `rework`；`write_json` 改为临时文件 + `os.replace` 原子写。
- `composite` 渲染前校验 finish/background 媒体文件，缺失直接报错（不再渲染空白帧且 QA 通过）。
- 重新实例化 cuts（design/storyboard reopen）时从磁盘产物版本回填 `attempts`，保持 version/attempt/provenance/seed 一致。
- 复用背景：引擎等待源 cut 的背景完成（不再在 `run()` 中抛错）；复用副本更新 `layout_version`。
- 无 `timing_hint` 的台词估时改为夹到 cut 内（显式 hint 越界仍报错）；字幕跳过 `kind=sfx` 并处理重叠堆叠。
- `run(max_steps)` 仅在仍有可运行工作时才报超限；每次 run 的 `steps_this_run`/actions 只统计本轮；OpenAI 适配器保留 background 的 RGBA、vision 成本按 vision 模型计价。

**需求/可行性**
- 素材提取：`extract_text` 支持 `.txt/.md/.docx`；PDF/图片显式标为未提取；预览 12000 字符并标注截断；`sources_manifest` 进 P1 payload。
- 角色设定：`design` 以 front 视图为参考生成后续 views/expressions；`refs` 进入 `VisionRequest.reference_images`；`checked_image` fail-closed；`ReviewRecord.artifact_version` 记录所审版本。
- 背景读取已通过 layout（`background_notes`/layout PNG refs/`layout_version`）+ 可选 `palette_by_time` 色変え；finish 注入 `line_color`/`art_bible.style_guide`；layout/genga payload 含 `story_bible`。
- 台词分型 `kind`/`on_screen` 进入 CutDialogue/DialogueTiming；`assembly` 输出 `edit/dialogue_timing.json`。
- `subtitle_mode`（`burn_in` 预览 / `none` 母版）与 `CutSpec.panel_file` 预留字段。

**事实核查（已改）**
- 原画枚数 300–400（非 500）；原画单价口径（4,000–20,000 円/cut，来源注明）；AJA 13 周口径注明存疑/两模板；XDTS vs TDTS 区分；色パカ 定义；rubric S1/S2/S3 映射；イメージボード/本編集/編集リスト 措辞；3,800 万円为育成事业特殊案例（通常 TV 1,000–1,500 万円）。

## 仍明确保留的边界（见 docs/06 §11 与 docs/08 TODO）

- 参考图仅进入请求/预检参数与 metadata；`OpenAIAstraProvider` 尚未用 image input/edit 接口发送参考图或 seed（M1 第一优先）。
- 漫画/PDF 页级 VLM/OCR 读取、长文分章 map-reduce 未实现（M1 优先）。
- 律表为单角色层、单一 cadence、等间隔的简化模型；タメ・ツメ/逆/空/Re/混拍/多层未实现（M2）。
- 局部返修仍是整阶段重跑 + 文本反馈；无按 drawing/region 的局部重绘、未改原画复用、mask/inpaint（M1/M2）。
- 多角色单层渲染（角色层 A）、无分 cut 色指定表、`palette_checked` 仅文件可读；设定补完（poses/小物/服装/口型）未实现。
- 无 animatic/原撮、无分镜面板生成、无音声阶段；自动 QA 不阻断状态机；预算护栏除图像重试外未接线；无并发调度/锁；无 OTIO/EDF/ProRes/C2PA。

> 以上保留项均已在文档中明确披露，不构成隐藏缺陷；按 `docs/08_roadmap.md` 的 M1→M3 顺序推进。
