# research/ — 调研原始报告（2026-12）

本目录是 `docs/01`、`docs/03`、`docs/05`、`docs/07`、`docs/99` 的调研底稿，由 5 个并行研究 agent 各自检索公开资料（日/中/英）后撰写，另附一个完整性批评（completeness critic）。
每份报告开头有 `KEY FACTS`、`SOURCES`、`CONFIDENCE`（区分“高置信/中置信/推测/存疑”），正文保留原始出处链接。

| 文件 | 主题 | 主要对应文档 |
|---|---|---|
| `01_industry_workflow.md` | 日本 TV 动画工业化全流程、岗位分工、产物、工期、返修流转、常见误解 | docs/01、docs/02、docs/99 |
| `02_timesheet_notation.md` | タイムシート（律表）版式与记号、レイアウト用紙规格、撮影记号、色指定表、原画/動画/動検、数码化（XDTS/TDTS/RETAS） | docs/01 §5、docs/04 §4.2、docs/99 |
| `03_adaptation_and_design.md` | 原作理解与改编（漫画/小说）、シリーズ構成、キャラクターデザイン、美術設定、色彩設計、设定资料包 | docs/03、docs/01 §3–4 |
| `04_ai_animation_landscape.md` | 2024–2026 AI 动画技术版图（一致性、中割、上色、背景、视频模型）、生产案例与教训、harness 架构参考、确定性代码能力 | docs/02、docs/06、docs/07、docs/08 |
| `05_qa_standards.md` | 工业化检查节点（ラッシュ TAKE0/1/2）、红线错误、自动 QA 方法与阈值、评审统计/rubric、格式标准（OTIO/OpenRaster/ProRes/IMF）、返修成本 | docs/05、docs/06、docs/07 |
| `06_completeness_critic.md` | 完整性批评：5 份报告的缺口与待核实点（用于确定后续补充方向） | docs/08 roadmap TODO |
| `07_audit_and_fixes.md` | 交付前 6 视角审计（70 条发现）与修复记录 / 保留边界 | docs/06 §11、docs/08 |

## 使用说明

- **置信度**：报告是 2026-12 的公开资料汇总；行业数字随作品/年代/公司浮动，价格与模型版本变化快。落地前请以官方一手资料核对。每份报告末尾都有 confidence notes，标出哪些是推测或仅来自二手摘要。
- **未直接核实**：部分日文 PDF（AJA 手册等）部分数字来自检索摘要/Oki 2026 综述交叉核对；`docs/01`/`05` 中已尽量标注“目安/置信中”。
- **与 docs 的关系**：docs 是提炼与落地化（改写成与框架一致的阶段 ID/字段名）；发现冲突时以一手来源为准，并更新 docs。
