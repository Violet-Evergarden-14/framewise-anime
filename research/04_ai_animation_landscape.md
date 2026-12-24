# Research 04 · AI 辅助动画的技术版图与系统架构（2026-12）
KEY FACTS:
- 日本 2D 动画以 24fps、3コマ打ち（8 枚/秒）为常态，タイムシート 1 张≈6 秒=144 格，栏位为 ACTION(原画)/セリフ/セル(動画,A–F 层)/CAM，符号 ○=顺送り、●=逆シート、×=空セル。
- 30 分钟 TV 动画 1 话约 300–400 cuts、動画 4,000–12,000 枚，デジタル 原画→撮影上がり约 3 个月，1 话制作費约 3,800 万円（作画约 2,000 万円）。
- 日本動画協会：2025 年动画产业市场 4 兆 4,491 億円（+15.8%，海外占 57.1%，制作会社 5,055 億円）；训练有素动画师不足 6,000 人。
- Oki 2026 综述审计 48 篇动画 ML 论文：仅 2 篇引用制作研究、1 篇提タイムシート、0 篇提制作管理，18 个人类评测 0 篇报告知情同意。
- 2026 多参考图编辑模型已支持 8–16 张参考（Nano Banana 2 14、GPT Image 2 ≤16、Seedream 4.5 14、FLUX.2 8），但 IMG.LY 基准结论是「identity 要当 composited asset，仅靠 prompt 不稳」。
- 角色一致性工程配方：主役 LoRA（15–30 图）+ IP-Adapter FaceID（weight 0.7 linear）或 ReferenceOnly(0.55–0.7)+Face(0.4–0.55)，InsightFace cosine <0.65 触发 GFPGAN 修复、>0.7 通过质检。
- AniDoc（CVPR 2025）基于 SVD+参考线稿，PSNR 19.23 优于 LVCD 15.77 与 ToonCrafter+IP 14.97；AniDepth（SIGGRAPH 2025）深度引导 warp 线稿，PSNR 18.79/LPIPS 0.1595 优于光流 15.12/0.2656。
- SIGGRAPH 2026 Talks 的 Workflow-friendly In-betweening（OLM Digital）用 AniDepth+Qwen-Image 角色 LoRA+U-Net 线标准化+矢量化，输出 2px 二值线以兼容 paint bucket，但交叉点会留小缺口。
- RIFE/FILM/EBSynth 用于动画插帧会产生 pulsing/morphing，论文建议只插 1 张中割并用逐帧随机变体+合成缓解。
- Seedance 2.5（2026-07-31）支持单次 30 秒、最多 30 图+10 视频+10 音频参考和时间戳编辑；Kling 4.0（2026-09-28 发布，10-15 GA）称 30 秒、4K、10bit HDR、10 keyframes。
- Sora 2 app 于 2026-04-26 关闭、API 于 2026-09-24 关停且无替代模型，说明 harness 必须做 provider 抽象与多供应商回退。
- Manga2Animate（2026-10）用 creator–reviewer 闭环、脚本/分镜各 3 候选、视频 2 候选、clip-wise 重组，每个 6 格漫画故事成本约 5.65 美元（约 34.5 次模型调用，约 25 分钟）。
- AniME（SIGGRAPH Asia 2025 Poster，B 站）用 Director Agent 单写者 + 专能 Agent + MCP 工具箱 + 版本化 Asset Memory Bank，任务按依赖图拓扑序执行。
- sg-comfyui（2026-11，alpha）把 ComfyUI 产物发布为 Flow Production Tracking Version，记录 9 个溯源字段（generator/model/prompt/seed/sampler/scheduler/steps/CFG/upstream lineage），seed 以文本存以容纳 2^64−1。
- 腾讯工程样本用 Airflow DAG + Celery 队列 + 4×A100，定义 OOM×3→768²、超时×2→SD1.5、角色不一致×5→固定 seed、API 失败×3→本地模型的重试降级表，60 秒 25 镜单集约 7.6 美元。
- 中国 AI 漫剧 5 步流程（剧本→AI 生图→AI 抽卡→剪辑→审核）：60 人 1–2 天出 120 分钟，年产超 1,000 部，日备案 200→500+ 部，传统单分钟成本 5,000–10,000 元。
- SPEED EFFECT 的 117 分钟 AI 动画由 3 人约 3 个月完成约 1,500 镜，但生成试错超过 1 万次；Disney Junior×Animaj『Ozzy Fox』由动画师定分镜和 key pose、AI 只做补间。
- 日本产业公开争议：『ツインズひなひま』称 95% 以上 cut 用 AI 但修正工时巨大；東映因决算资料引发「AI 使用」误读而发订正；WIT『本好き』OP 背景用 AI 后替换重绘（2026-04）。
- Blender 5.0（2025-11-18）把 Compositor 改为独立 node group、Grease Pencil v3 支持 motion blur 与 SVG 导出，Python API 有破坏性变更；适合 headless 逐帧渲染、运镜与 2.5D 视差。
- GPT-6.3 Astra（2026-12-11）上下文 1,050,000、最大输出 130k、支持图像输入与 strict JSON Schema structured outputs，Responses API 持久模式最长 24h（beta），Bedrock 价格 $8.80/$44 每百万 token。

SOURCES:
- Engineering the Japanese Anime Production Pipeline: A Survey (Oki 2026, Zenodo) https://zenodo.org/records/22507063
- AIアニメの現在地まとめ｜事例・ツール・著作権・市場・スタジオ動向【2026】(AI Teller) https://aiteller.jp/blog/ai-anime-hub
- AI“抽卡”造漫剧：影视行业迎新变 (新华网 2026-04-29) http://www3.xinhuanet.com/20260429/d1a1c72ac0ea4bd0bc41eb8d415668f8/c.html
- Small teams summon big worlds (China Daily 2026-07-01) http://epaper.chinadaily.com.cn/a/202607/01/WS6a446241a31067b52dde2d27.html
- Manga2Animate: An Agentic Framework for Faithful Manga Animation (arXiv 2610.26851) https://arxiv.org/html/2610.26851v1
- AniME: Adaptive Multi-Agent Planning for Long Animation Generation (arXiv 2508.18781) https://arxiv.org/abs/2508.18781
- Workflow-friendly Anime In-betweening Using Video Generation Models (ACM SIGGRAPH 2026 Talks) https://dl.acm.org/doi/10.1145/3799818.3812070
- AniDepth: Anime In-between Diffusion using Depth-guided Warped Line-art (ACM SIGGRAPH 2025 Talks) https://dl.acm.org/doi/10.1145/3721239.3734091
- Generative AI for Cel-Animation: A Survey (arXiv 2501.06250) https://arxiv.org/html/2501.06250v2
- AniDoc: Animation Creation Made Easier (arXiv 2412.14173) https://arxiv.org/html/2412.14173v2
- Sakuga-42M Dataset: Scaling Up Cartoon Research (arXiv 2405.07425) https://huggingface.co/papers/2405.07425
- Implementing AI-Driven Frame Interpolation for a Hand-Crafted Animated Watercolor Film (ACM, 2025) https://dl.acm.org/doi/10.1145/3749893.3749971
- DACoN: DINO for Anime Paint Bucket Colorization (ICCV 2025) https://openaccess.thecvf.com/content/ICCV2025/papers/Nagata_DACoN_DINO_for_Anime_Paint_Bucket_Colorization_with_Any_Number_ICCV_2025_paper.pdf
- AI 漫剧全流程技术解析：从剧本生成到视频成片的生产级实践 (腾讯云) https://cloud.tencent.com.cn/developer/article/2721251
- AI 漫剧短剧从专业角度：从剧本到成片的工程化管线 (腾讯云) https://cloud.tencent.cn/developer/article/2752882
- AI 短剧/漫剧生成工程化实践：剧本、分镜、角色一致性与合成流水线 (腾讯云) https://cloud.tencent.cn/developer/article/2754003
- ComfyUI AI 漫剧角色漂移根治方案 (阿里云) https://developer.aliyun.com/article/1790482
- ComfyUI Meets ShotGrid: Now Keep the Receipts (Digital Production, 2026-11-12) https://digitalproduction.com/2026/11/12/comfyui-meets-shotgrid-now-keep-the-receipts/
- GPT-6.3 Astra — Amazon Bedrock model card https://docs.aws.amazon.com/bedrock/latest/userguide/model-card-openai-gpt-6-3-astra.html
- GPT-6.3 Astra System Card (OpenAI Deployment Safety Hub) https://deploymentsafety.openai.com/gpt-6-3-astra
- OpenAI API 更新日志 (developers.openai.com) https://developers.openai.com/zh-Hans/api/docs/changelog
- OpenAI Agents SDK — Tools 文档 https://openai.github.io/openai-agents-python/zh/tools/
- One-take Creation, Flexible Referencing: Introducing Seedance 2.5 (ByteDance Seed) https://seed.bytedance.com/en/blog/one-take-creation-flexible-referencing-introducing-seedance-2-5
- Doubao-Seedance-2.5 提示词指南 (Volcengine) https://docs.volcengine.com/docs/ark/seedance-2-5-prompt-guide?lang=en
- AI Video News, September 2026: Sora API Gone, Kling 4.0 Arrives https://videogenapi.com/blog/ai-video-news-september-2026
- AI Video Generators Ranked for October 2026: Sora Is Gone (LumienAI) https://lumienai.com/news/best-ai-video-generators-2026-sora-shutdown-veo-kling-seedance
- Blender 5.0 Release Notes https://www.blender.org/releases/5-0/
- Blender 5.0 is finally here (CG Channel) https://www.cgchannel.com/2025/11/blender-5-0-is-out-check-out-its-5-key-features/
- Why AI Can't Hold a Character Across Scenes — IMG.LY GenAI Benchmarks https://img.ly/ai-benchmarks/findings/consistency/
- Consistent AI characters in 2026: Seedream, Kling 4 (NodeTool) https://github.com/nodetool-ai/nodetool/blob/a48f5a20f3bd7aa700db77265da07de178d82ede/marketing/content/blog/consistent-ai-character.md
- Use of Content Credentials to Identify Synthetic and Non-Synthetic Content (C2PA, 2026-07) https://c2pa.org/wp-content/uploads/sites/33/2026/07/Use-of-Content-Credentials-to-Identify-Synthetic-and-Non-Synthetic-Content.pdf
- 关于印发《人工智能生成合成内容标识办法》的通知 (国家广电总局, 2025-03) https://www.nrta.gov.cn/art/2025/3/14/art_113_70340.html
- Temporal + LangGraph + Google ADK Durable HITL Agents demo https://github.com/temporal-community/temporal-ai-hitl-adk-langgraph
- Prefect vs Temporal vs ZenML: A Practical Comparison (ZenML Blog) https://www.zenml.io/blog/prefect-vs-temporal
- 剪辑执行表：Agent 怎么把「剪辑判断」交出来，引擎怎么照着执行 (Nomi 研究文档) https://github.com/aqm857886159/Nomi/blob/main/docs/research/2026-09-07-edit-decision-table-for-agent.md
- ViMax: Agentic Video Generation (arXiv 2606.07649) https://arxiv.org/html/2606.07649v1
- Higgsfield Debuts ‘Kök Börü’ Showcasing Hybrid Human-AI Animation Pipeline (AWN) https://www.awn.com/news/higgsfield-debuts-k-k-b-r-showcasing-hybrid-human-ai-animation-pipeline
- POSTMAN — 1st Japan-China International Animation Film Festival (JCIAFF2026) https://2026.jciaff.net/en/film/detail/cat02-02.html
- 実態調査によるアニメ制作従事者の働き方 (労働政策研究・研修機構) https://www.jil.go.jp/kokunai/blt/backnumber/2021/03/013-019.pdf
- 【アニメ制作にAI導入の波】『1枚30分』→『200枚を10～20分』 (TBS NEWS DIG) https://newsdig.tbs.co.jp/articles/-/2787723?page=2
- TVアニメ『ガチアクタ』制作現場密着（1話あたり作画枚数約8000枚） https://avex-pictures.co.jp/topic/66786/
- Amid Toei's AI Controversy, the Anime Industry Is Pushing Back (ScreenRant) https://screenrant.com/anime-ai-japan-backlash-toei-animation-industry-future/
- 「わんだふるぷりきゅあ！」にAIは利用していない──東映アニメが決算資料を訂正 (ITmedia AI＋) https://newspicks.com/news/14228925/
- 全編AIを活用するアニメ「ツインズひなひま」3月29日放送 (アニメハック) https://anime.eiga.com/news/123316/photo/5/
- GPT-6最佳拍档＝字节Seedance (36氪) https://36kr.com/p/3971407306141955
- AniSoraV3 正式开源，长视频创作智能体框架AniME技术揭秘 https://mp.weixin.qq.com/s/S8pJ_CeQg1dfzwl8u_yzKg
- Re-Anime600: A Curated Benchmark Dataset for Anime Video Quality Assessment (CVPRW 2026) https://openaccess.thecvf.com/content/CVPR2026W/AIGENS/papers/Fargetta_Re-Anime600_A_Curated_Benchmark_Dataset_for_Anime_Video_Quality_Assessment_CVPRW_2026_paper.pdf
- AI漫剧工作流怎么选？20 个 GitHub 项目 (Seer's blog) https://blog.seer.md/ai-manga-workflow-20-github-projects/
- Best AI Workflow Orchestration Tools in 2026 https://codingprotocols.com/blog/best-ai-workflow-orchestration-tools
- Prompt Management Tools Compared (2026) — Lyzr https://www.lyzr.ai/blog/prompt-management-tools/

CONFIDENCE:
高置信（多源交叉/官方或论文原文）：日本 2D 动画工序与数字（24fps、タイムシート 6 秒/144 格、○●× 符号、300–400 cuts、枚数/工期/单价、AJA 2025 市场 4 兆 4,491 億円）；AniDoc/AniDepth/Workflow-friendly In-betweening 的方法与指标；Manga2Animate、AniME 的架构与调用成本；Blender 5.0 变更；GPT-6.3 Astra 规格与价格（AWS Bedrock model card）；Seedance 2.5 官方规格；C2PA 2.4 与《标识办法》2025-09-01 施行。

中置信（单一二手来源或聚合博客，需核实）：Sora 2 关停日期（2026-04-26 app / 2026-09-24 API）与 Kling 4.0 时间线/规格来自 videogenapi 等聚合站，彼此有冲突（Kling API 开放状态、GA 日期）；Runway Gen-4.5、Gemini Omni 1.2、MiniMax H3、Wan 3.0 的版本来自同一聚合报道；各项价格（除 Bedrock 与 Veo 区间外）为媒体口径；TOONIQ iroha、ANICRA 70%、プエンテ 1/3–1/2、SPEED EFFECT「史上初」等为自社宣称，aiteller 亦标注未获第三方验证；中国 AI 漫剧市场规模 189.8 亿元（艾媒）、後西遊記 90 万元/话 为媒体估算/非官方。

低置信/推断：日本 2025 年市场数据系 aiteller 转述日本動画協会速報，未直接读取 AJA 原报告；角色一致性权重（0.55–0.7 等）来自阿里云/腾讯云工程博客搜索摘要而非正文逐字核对（腾讯 2721251 正文已核对）；「中割り 是新人修行入口」为 NAFCA/JAniCA 观点转述；GPT-6.3 Astra「ChatGPT 端原生音视频理解、持久模式 24h」来自新闻/系统卡摘要，Bedrock 卡仅标 image 输入、audio/video coming soon。个人知识/未逐条检索：ffmpeg 具体滤镜、Pillow/OpenCV/Remotion/Lottie 能力、RETAS/Toon Boom/After Effects/Nuke 在日企中的使用、WhisperX/Wav2Lip 等，属业界常识，标注不计入引用。各基准分数（IMG.LY、MICE-Bench、LEVI）口径不同，不可跨榜比较。

---

# AI 辅助动画制作的技术版图与系统架构（截至 2026-12）

> 面向自研 harness 的调研：人机协作 = LLM/图像模型出稿 + 确定性代码合成 + 人类作画监督审稿。信息综合自 2024–2026 公开论文、行业报道与工程博客；标注「未证实/自社宣称」处不可直接当基准。

## 0. 结论速览
- **主流仍是「部分工程辅助」**：背景美術、中割り、着彩、线稿修正、影像化；絵コンテ・レイアウト・原画・演技判断仍属人（[aiteller 2026-12](https://aiteller.jp/blog/ai-anime-hub)）。
- **角色一致性不是提示词问题，而是资产与后处理问题**：2026 多参考图编辑模型已支持 8–16 张参考，但基准结论是「identity 要当作 composited asset」。
- **瓶颈在质检与选稿（日本称「ガチャ」/中国称「抽卡」）**：一个 117 分钟 AI 动画尝试生成 >1 万次；Manga2Animate 每镜 N=2–3 候选 + 评审 Agent。
- **生产级 harness 的核心不是「一键出片」，而是：结构化 cut-list 唯一真相源 + 持久化工作流 + 内容寻址溯源 + 人工 gate + 评测闭环**。

## 1. 工序与数字锚点（日本商业 2D 动画）
| 阶段 | 角色 | 交付物/格式 | 关键数字・规则（出处） |
|---|---|---|---|
| 企画→脚本→**絵コンテ** | 監督/演出/脚本 | 分镜表（cut 号、鏡頭、セリフ、秒数） | 30 分 TV 1 话 **300–400 cuts**（含 OP/ED 350–380）[JIL/JAniCA](https://www.jil.go.jp/kokunai/blt/backnumber/2021/03/013-019.pdf) |
| **レイアウト(LO)** | 演出/原画 | 构图、camera work（PAN/TU/TB/フォロー） | LO 检查后才进原画 |
| **原画** | 原画マン | 关键姿态、原画编号 A-1… | 原画 12–30 cuts/月/人；単価 1.5–2 万円/cut |
| **動画（中割り）** | 動画マン | 原画间帧、トレース；セル A–F 层 | 1 话 4,000–12,000 枚（ガチアクタ ~7–8 千枚/话）；新人 350–450 枚/月、330 円/枚 [TBS](https://newsdig.tbs.co.jp/articles/-/2787723?page=2) |
| **仕上げ** | 彩色/色指定 | 线稿清理、色トレス、色指定表、PaintMan | 数字工程起点 |
| **美術** | 背景 | BG 图层 | AI 应用最多的环节 |
| **撮影** | 撮影監督 | AE/Nuke 合成、滤镜、パン/ズーム | 画风「摄影感」来源 |
| **編集/MA** | 編集/DME | アフレコ、DME、放送素材 | 24fps；NTSC 30 在编辑合成转换 |

**タイムシート（exposure sheet）**：1 张 ≈ **6 秒 = 144 格**（24fps，粗线分秒）；栏位 ACTION（原画）/セリフ（台詞）/セル（動画，A–F 层）/CAM；符号 **○=顺送り中割**、**●=逆シート（振り子）**、**×=空セル/カラセル**，原画栏用 `/`、`-`；**3コマ打ち**（1 枚保持 3 格 = 8 枚/秒）为主流，2 コマ = 12 枚/秒、1 コマ = 24 枚/秒。数字上，デジタル：原画→作監 1 月、原画→動画・仕上 40 日、作画イン→撮影上がり **约 3 月**；企画含め约 3 年；1 话 原画 10 人（300 cuts）/動画 20 人（3,500 枚）；作監 300 枚/日出し；1 话制作費 ~3,800 万円（作画 ~2,000 万円）。产业：日本動画協会 2025 年市场 **4 兆 4,491 億円**（+15.8%，海外 57.1%，制作会社 5,055 億円）；训练有素动画师 **不足 6,000 人**。
**研究-现场鸿沟**：Oki 2026 综述（Zenodo，2026-09-06）审计 48 篇动画 ML 论文：22 篇把管线仅当背景、10 篇无引用、**仅 2 篇引用制作研究**；1 篇提タイムシート、**0 篇提制作管理**；35 个数据集中 19 个来自成片，20/48 谈权利、4 篇有伦理章节、18 个人类评测 **0 篇报告知情同意**——研究常用「成片整帧当监督信号」，与制作交付物（分层线稿/色指定/LO）错位。

## 2. 2024–2026 技术版图（按工序）
| 工序 | 代表方法/工具（时间） | 关键事实与数字 |
|---|---|---|
| **角色一致性（图像）** | 开源栈：SDXL/LoRA + ControlNet + IP-Adapter(FaceID/Plus) + InstantID + ReferenceOnly；2025–26 原生多参考编辑：Nano Banana 2（2026-02-26，14 refs）、GPT Image 2（2026-04-21，≤16 refs）、Seedream 5.0 Pro（≤10 refs）/4.5（≤14 refs，4K）、FLUX.2（8 refs） | 工程配方：LoRA 15–30 张、`strength_model 0.85/clip 0.75`；FaceID `weight 0.7 linear`；ReferenceOnly 0.55–0.7 + Face 0.4–0.55（勿叠多个 IP-Adapter）；dpmpp_2m+karras 30 步 CFG 7.5 1024²。质检：InsightFace `buffalo_l` cosine **<0.65 触发 GFPGAN 修复**、通过线 >0.7；抽样：Seedream 5.0 Pro 4.58、GPT Image 2 4.03、Nano Banana Pro/FLUX.2 pro 3.89（IMG.LY，满分 5）[benchmark](https://img.ly/ai-benchmarks/findings/consistency/)；结论：无模型仅靠 prompt 稳住身份。Character sheet：多视角 turnaround + 逐字复用的固定描述；厂商最佳实践不同（Google 逐角度迭代、FLUX.2 要求逐格单生成）。 |
| **漫画分镜/上色** | MAGI（分格/阅读顺序/OCR，2024）；MangaNinja（参考上色，**CC BY-NC 4.0 不可商用**）；MangaSeg/Manga109；Animation 故事板 Agent 用 gemini-3.1-flash-image / FLUX.2-dev 生成 3×2 grid | Manga2Animate：脚本 N_s=3、分镜 N_b=3、视频 N_v=2 候选，2 轮 creator–reviewer，clip-wise 重组，**$5.65/6 格故事**（约 34.5 次调用） |
| **中间帧/插帧** | 光流/插帧：RIFE、FILM、GMFSS、DAIN；矢量：**CACANi**（商业，笔画对应）；EBSynth（纹理传播）；生成式：ToonCrafter（SIGGRAPH Asia 2024）、AniDoc（CVPR 2025，SVD+参考线稿上色+中割；PSNR 19.23 vs LVCD 15.77）、LVCD、**AniDepth**（SIGGRAPH 2025：Depth Anything V2→深度视频→光流 warp 线稿→线稿引导上色；PSNR 18.79/LPIPS 0.1595 vs 光流 15.12/0.2656）、**Workflow-friendly In-betweening**（SIGGRAPH 2026 Talks, OLM Digital：AniDepth→Qwen-Image+角色 LoRA img2img→U-Net 三分类→矢量化样条，二值化线宽统一 2px 以兼容 paint bucket） | 局限：AniDepth 线易糊；矢量化在交叉点留小缺口；RIFE 质量高但有 pulsing/morphing，需逐帧随机变体+合成，且只插 1 张中割 [ACM 2025](https://dl.acm.org/doi/10.1145/3749893.3749971)；MIBA/SAIN/AnimeInbet/MotionBridge/AutoFI 为基线 |
| **线稿/上色** | Anime2Sketch（照片域边缘→线稿）、DACoN（ICCV 2025，DINOv2 paint-bucket 上色）、ColorizeDiffusion（700 万 Danbooru 三元组）、区域对应上色（ICAIIC 2025） | 产业：OLM「SHIAGEDO」（只用本作画学习）、CrestLab「ANICRA」（称動画・仕上げ **约 7 成工数削减**，2025-08-01）、トムス「FORS AI Colorization」 |
| **背景美術** | PFN「Scenify」（照片→背景；2021 東映『URVAN』2/3 背景；称前处理缩至约 1/6）；WIT『犬と少年』（2023） | 公开案例最多、争议最小 |
| **视频生成模型** | Seedance 2.0（2026-01）→ **2.5**（2026-07-31；30s/次、30 图+10 视频+10 音频参考、时间戳编辑、10+ 语言）；Kling 3.0/Omni（2026-02）→ **4.0**（2026-09-28 发布，10-15 GA：30s、4K、10bit HDR、10 keyframes）；Runway Gen-4.5（2026-01）+Act-Two；Veo 3.1（Lite $0.03–0.05/s、Std $0.40/s）；Gemini Omni 1.1 Flash（2026-08-27）→1.2 Flash（2026-11-05）；MiniMax H3（2026-07-31）；Wan 3.0（2026-08-24）；AniSora V3（B 站开源）；**Sora 2**：app 2026-04-26 关闭、API **2026-09-24 关停且无替代** | 价格差 10 倍以上；开源：AnimeGen（2026-07-13，Apache-2.0，基于 Wan 2.2） |
| **3D/预演** | **Blender 5.0**（2025-11-18；5.1 2026-03、5.2 LTS、5.3 2026-11）：Compositor 变为独立 node group、Grease Pencil v3（motion blur、SVG 导出）、Python API 大改；Cascadeur/DeepMotion/Move AI/Rokoko/Plask | 36Kr（2026-09）案例：GPT-6 Astra 写故事→Blender previz→Seedance 出镜→剪辑 |
| **合成** | After Effects / Nuke / Blender / AviUtl / ffmpeg / MoviePy / Remotion；OpenTimelineIO 作为交换格式；sg-comfyui 接 Autodesk Flow Production Tracking（原 ShotGrid） | 见 §4 |

## 3. 生产尝试与公开教训
| 项目（时间） | 做法 | 结果/教训 |
|---|---|---|
| 東映アニメ×PFN（2021 Scenify；2025-04 東映出资 PFN 50 億円轮） | 照片→背景 AI | 2025 决算资料列「動画線 AI 自動修正/中割 AI 生成/背景 AI 生成」被误读为『わんだふるぷりきゅあ！』使用，**公司发订正**：行业对「是否用 AI」极度敏感 |
| 『ツインズひなひま』（2025-03-28〜30，Frontier Works × KaKa Creation） | 称「全編 AI 活用」地上波首部；**95% 以上 cut AI 辅助** | 线稿/特效仍手工；批评指修正工时巨大，「省力化にならなかった」；线摇/崩坏被批 |
| OLM「ANIMINS」/ SHIAGEDO（2024-12–2026-02，GENIAC） | 只用自家作品学习上色 | 数据权利可控是产业化前提 |
| TOONIQ「iroha」（2026-12-04 pre-seed） | 手写タイムシート OCR→東映デジタルタイムシート/AE | 说明「タイムシート数字化」本身就是刚需环节 |
| プエンテ『花魁転生』（2026-10-02 起，12 话×3 分） | AI Anime Factory：称成本 1/3–1/2、试作最短 1 周 | 自社宣称未第三方验证 |
| SPEED EFFECT『星の唄が聞こえる』（2026-10-22，117 分） | 3 人约 3 月、约 1,500 镜、Seedance/MiniMax + ChatGPT 图像/Nano Banana/Midjourney + Suno | **生成试错 >1 万次**；自社称「史上初」，未证实 |
| 芒果 TV『後西遊記』（湖南衛視 2026-08-31，30 话×40 分） | Seedance 2.0/2.5，制作约 4 月；109 角色素材+143 场景素材 | 媒体称 ~90 万元/话（未官方），<同类动画 1/10；评价分化 |
| Disney Junior×Animaj『Ozzy Fox』（2026-07） | 动画师定分镜与 key pose，自社 Sketch-to-Motion 补间，多 Agent 选模型 | 4 个月 YouTube 3,000 万+ 播放（Disney+ 口径）；第 2 季已定 |
| DeepMind×皮克斯出身导演（Sundance 2026-01） | 微调 Veo/Imagen + **video-to-video：动画师 rough→成品** | 「AI 上色/精修而非代画」路线 |
| 中国 AI 漫剧（2026） | 5 步：剧本→AI 生图→**AI 抽卡**→剪辑→审核；抽卡师 1 小时出几十个镜头素材；60 人 1–2 天出 120 分钟、年产 >1,000 部；单分钟成本从 5,000–10,000 元大降；日备案 200→500+ 部；2025 市场 189.8 亿元（+276.3%，艾媒）；4 人 20 天 120 分钟、<300 元/分钟（深圳爱造）[新华网](http://www3.xinhuanet.com/20260429/d1a1c72ac0ea4bd0bc41eb8d415668f8/c.html) / [China Daily](http://epaper.chinadaily.com.cn/a/202607/01/WS6a446241a31067b52dde2d27.html) | AI 仿真人漫剧在 Top100 占比 1 年内 7%→38%；红果 Q1 2026 下架 1,700+ 违规漫剧；配音仍多为人（「AI 情绪不够」） |

**五类公开教训**：①**角色漂移**（跨镜身份/服装/发色漂移；仅靠 prompt 不可靠，需资产锁定+嵌入相似度门限+重排）；②**闪抖/boil**（逐帧重生成导致线宽抖动、插帧 pulsing/morphing；对策：持帧/3コマ打ち约束、线宽二值化+矢量化、按镜固定噪声）；③**表演缺失**（演技、間、タメ、运镜意图；需原画 key pose 或 rough→v2v 引导）；④**质检瓶颈**（作監 300 枚/日，候选爆炸；抽卡可用率低）；⑤**人才管道与信任**（中割り是新人唯一修行入口，自动化可能断掉师承 [NAFCA/JAniCA]；NAFCA 调查 73.7% 要求某种 AI 规制、87.4% 要求规制「学习禁止」数据；WIT『本好き』OP 背景用 AI 被曝光后替换重绘（2026-04）；讲谈社『GetBackers』声音漫画预告片 AI 表现致歉（2026-11）；2025-11 千葉県警首例 AI 生成图像著作权送检）。

## 4. Harness 系统架构参考
**建议分层**：L0 输入/企画 → L1 **结构化 IR（cut-list JSON，唯一真相源）** → L2 任务图（DAG，按 cut 并行）→ L3 Provider 抽象（llm/image/video/tts/checker/compositor）→ L4 持久化执行（状态机+重试+预算）→ L5 内容寻址资产库（CAS+manifest+provenance）→ L6 质检与评测 → L7 Human gates → L8 符合/渲染（OTIO → ffmpeg/NLE）。

**cut 级状态机（建议）**：`draft → scripted → candidates(n) → keyframe_selected[GATE: 絵コンテ/LO] → genga[GATE: 作監] → inbetween → color(色指定) → bg → composite(撮影)[GATE] → qc → approved → locked`；每态可 `retry / reject / rollback`，每次转换写 audit 事件（谁、模型、prompt 版本、seed、hash）。

| 可借鉴实践 | 关键机制 | 用在 harness 哪里 |
|---|---|---|
| **Temporal / Prefect / Inngest / Restate**（durable execution） | workflow 确定性代码 vs activity 可重试/I/O；model call 必须放 activity；**Signal + wait_condition** 做可等待数天的人工审批；event-sourced replay；idempotency key | L4：订单式 cut 流水线、人工 gate、超时升级 [Temporal HITL demo](https://github.com/temporal-community/temporal-ai-hitl-adk-langgraph) |
| **OpenAI Responses API / Agents SDK**（2026） | background mode；structured outputs（JSON Schema strict）；内置工具：web_search、file_search、code_interpreter、image_generation、computer use、hosted shell、MCP、tool search、skills、context compaction；Agents SDK 沙箱 Agent 与 execution harness | L1 schema 生成、L6 VLM 评审、审稿助手；必须经 provider adapter 隔离 [changelog](https://developers.openai.com/zh-Hans/api/docs/changelog) |
| **ComfyUI** | workflow JSON = 可版本化 DAG；`prompt_id` 当幂等键；sidecar `.provenance.json` + `output_sha256`；可复现性破坏源：custom node/LoRA/模型 hash 不一致 | L3 GPU worker（只做生成，不做总编排） |
| **sg-comfyui + Flow Production Tracking**（2026-11，alpha，ComfyUI ≥0.34/Py3.11） | Version 上 9 个类型化字段：generator、model、pos/neg prompt、seed（文本存，可达 2^64−1）、sampler/scheduler、steps、CFG、upstream lineage；附 `.provenance.json`；只记录真实分支 | L5：资产版本/审批/下游引用 |
| **AniME**（SIGGRAPH Asia 2025 Poster；B 站） | Director Agent 单写者 + 专能 Agent + 每 Agent 的 MCP 工具箱；**Asset Memory Bank**（shot/scene/character/style/storyboard/video/music；带版本、可回滚/分支、embedding 检索）；任务依赖图拓扑序执行 | L1/L2/L5：资产记忆、依赖图 |
| **Manga2Animate**（arXiv 2610.26851） | creator–reviewer 闭环；N 候选；clip-wise 重组；correspondence chain（panel→script→storyboard→video）；评审对照源图而非生成文本；成本模型 | L6：评审 Agent、候选选择、成本预算 |
| **内容寻址 + 溯源** | `sha256(canonical JSON) → blob`；manifest 记录输入 hash（prompt 模板版本、模型/权重 hash、seed、refs、代码 commit、参数）→ 输出 hash；DVC/lakeFS/Git LFS；对外 **C2PA 2.4**（`digitalSourceType`、`c2pa.ai-disclosure`、`inputTo`、ROI；MP4 支持） | L5；导出时附 Content Credentials |
| **Prompt/评测版本库** | Langfuse（版本+production/staging 标签+trace+datasets+evals）、MLflow Prompt Registry、promptfoo（CI 回归）、DeepEval、Braintrust；OpenTelemetry GenAI 约定 | L3/L6：prompt 即代码、eval-gated 晋升 |
| **OpenTimelineIO** | `Timeline/Stack/Track/Clip/Transition/Marker` + `RationalTime/TimeRange`；`metadata` 放 prompt/seed；`otio_json`/`otioz`/`otiod`；缺音频增益/字幕样式（需自定义 effect） | L1↔L8：cut-list ↔ OTIO ↔ EDL/FCPXML/AAF |
| **工业参数样本**（腾讯 2721251，2026-09） | Airflow DAG `ai_comic_production_v2` + Celery 队列 `shot_generation/bg_generation/fix` + 4×A100 80G；重试/降级表：OOM×3→768²、超时>60s×2→SD1.5、角色不一致×5→固定 prompt+seed、API 失败×3→本地；预览 512²/20 步→定稿 1024²；Schema 校验+重试失败率 40%→<5%；**$7.6/60 秒 25 镜** | L4：重试退避、降级阶梯、预算控制、trace_id/模型/耗时/token/时长记录 |
| **评测闭环** | golden set（20–50 cuts）+ rubric；VLM judge（换模型避自偏好，如 GPT-4.1/Gemini 3.1 Pro）+ 嵌入指标（DINO/CLIP/InsightFace）+ 人工 A/B；公开集 VBench++/MangaEval/AniEval/Re-Anime600 | L6；模型/prompt 变更必跑回归 |

**并行与预算**：cut 间独立→ fan-out 队列，仅在 composite 汇聚；每个 provider 独立并发限流；每 cut 预算 = 单价×最大尝试数（如 3–5 次），先低清预览再高清；缓存键 = 全部输入 hash；失败分类路由（内容拒答≠超时≠不一致）。

## 5. 确定性代码能做什么（逐帧/视差/运镜/特效）
| 用途 | 工具 | 能力/细节 |
|---|---|---|
| 编解码/拼接/转码 | ffmpeg / ffprobe | libx264/x265、NVENC、ProRes、`-f concat -safe 0 -i list.txt -c copy`、`filter_complex`（overlay/xfade/zoompan/crop/scale）、libass 字幕、loudnorm、`fps`/`minterpolate`、`-r 24` 帧精确、PNG/EXR 序列 |
| 逐帧合成/2.5D 视差 | Python + Pillow/OpenCV/NumPy（+Depth Anything V2/MiDaS） | 仿射/透视 warp、remap、ECC/光流、seamlessClone、alpha 合成；分层（BG/中景/角色/前景）+ 深度位移 + 相机路径 → PAN/TU/TB/Ken Burns；LAB 时间平滑（窗口 5）压闪烁 |
| 3D/预演/运镜/特效 | **Blender 5.x headless**（`blender -b -P`） | 相机路径、Grease Pencil v3（2D-in-3D、motion blur）、Geometry Nodes、Compositor node group、EXR 多层输出；EEVEE/Cycles；可作为 LO/レイアウト 的精确运动基准 |
| 矢量/字幕/UI 动效 | resvg/CairoSVG/Inkscape CLI、Playwright+Canvas/WebGL、Remotion（React 逐帧确定渲染）、Manim、Lottie | 字幕、制作クレジット、拟声字、图形特效；SVG 样条可回灌线稿标准化 |
| 上色/线稿处理 | OpenCV（连通域、细线化、flood fill、色トレス）、调色 LUT、Palette | paint bucket 友好的二值线+区域掩膜；色指定→程序化平涂 |
| 音画同步 | WhisperX/forced alignment、librosa、ffmpeg amix/sidechain/loudnorm | 台词→词级时间戳→口型 6–8 类姿态（腾讯样本：8 种口型姿态）；24fps 时间线、3コマ打ち 帧量化；23.976/24 转换 |

**结论**：时间表编译（タイムシート→exposure list）、运镜/视差、撮影系特效（pan/zoom、柔光/扩散、grain、色収差、DoF 近似、漏光）、合成、字幕、混音、多版本渲染都适合确定性代码；它做不了原画的演技与画风判断。

## 6. 2026 模型能力现状（背景）
- **GPT-6.3 Astra**（2026-12-11）：1,050,000 ctx / 130k 输出；文本+图像输入（Bedrock 标注 audio/video「coming soon」，ChatGPT 端已支持原生音视频理解）；structured outputs JSON Schema strict、reasoning summaries、prompt caching；**Responses API 持久模式最长 24h（beta）**；Bedrock 价格 $8.80/$44（区内短上下文）、$8/$40（global）、长上下文 $17.60/$66（每百万 token）[model card](https://docs.aws.amazon.com/bedrock/latest/userguide/model-card-openai-gpt-6-3-astra.html)。前代 GPT-6.2 Astra；GPT-5.5（2026-04-24）已带 computer use、hosted shell、tool search、skills；GPT Image 2（2026-04-21）。
- 图像第一梯队：Seedream 5.0 Pro / GPT Image 2 / Nano Banana Pro·2 / FLUX.2（多参考编辑）。
- 视频第一梯队：Seedance 2.5、Kling 4.0、Runway Gen-4.5、Gemini Omni 1.2 Flash、Veo 3.1、MiniMax H3、Wan 3.0；Sora 2 已退场。
- 评审常用：Gemini 3.7 Flash（thinking HIGH）、Gemini 3.1 Pro（Manga2Animate 实测）。
- 特征：vendor 迭代以周/月计（曾出现 24 天连发），模型升级会导致返工；必须模型版本 pinning + 换模型自动回归。

## 7. 技术选型建议 + 注意事项
**选型建议**
1. **以 cut-list 为唯一真相源**：Pydantic/JSON Schema 定义 `Cut{cut_no, scene, dur_frames@24, koma_uchi(1/2/3), layer, chars[], props[], action, dialogue, camera(LO: pan/tu/tb/zoom), keyframe_refs, prompt_blocks, seed, provider, status}`；导出 OTIO/EDL/FCPXML；帧用整数帧+`RationalTime`。
2. **人机分工按「不可逆创作」划线**：AI 负责背景、候选中割/上色/线稿清理/撮影素材；人保留 絵コンテ・演出・レイアウト・原画·作監。Gate 设在：絵コンテ后、原画/LO 后、動画首轮后、撮影前、撮影后。
3. **一致性栈**：角色资产包（turnaround+表情+逐字描述）→ 主役 LoRA（15–30 图）+ FaceID/InstantID → 固定 `CHAR_SEED/VOICE` → 嵌入相似度门限（0.65 修复/0.7 通过）→ VLM 重排；避免叠多个 IP-Adapter；把身份当「合成资产」。
4. **中割路线**：不要指望端到端视频模型直接出成片動画；用 AniDepth 类候选 + Qwen-Image/角色 LoRA 线精修 + 二值化/矢量化线宽统一（2px）；RIFE/FILM 只用于预览或 24→60，需镜头切换检测+随机变体防 pulsing；3コマ打ち 把张数压到 1/3。
5. **编排**：Temporal（或 Prefect 起步）承载状态机/人工 gate/重试/预算；ComfyUI 仅作 GPU 生成 worker；内容寻址资产库 + manifest + `.provenance.json`；trace_id + OTel 贯穿。
6. **Provider 抽象**：统一 `ProviderAdapter`（capabilities：max_duration、refs 上限、native audio、fps、seed、价格、延迟、安全过滤）；能力注册表+回退链+成本估算；例：Seedance 2.5 为主力，Kling 4.0/Runway/Gemini Omni 备份，开源 Wan/AniSora/MiniMax H3 离线兜底。
7. **评测闭环**：先建 20–50 cut 金标集；每次换模型/prompt 自动跑身份相似度、背景一致、motion smoothness、线抖指标 + VLM rubric + 人工抽检；记录 cost/cut、attempt/success、time-to-approved。
8. **合规内建**：中国《人工智能生成合成内容标识办法》2025-09-01 施行（视频起始画面显式标识+元数据隐式标识，日志留存≥6 个月）；EU AI Act 第 50 条 2026-08-02 起；C2PA 2.4 + 水印双写；日本侧注意学习数据 opt-in 争议与「是否用 AI」披露；不使用受保护 IP 画风/角色。

**注意事项（风险清单）**
- 角色漂移、线 boil、表演缺失、质检瓶颈（抽卡爆炸）四个失败模式必须分别有量化门限与人工兜底，不要用一个总分糊弄。
- **不要相信「一键出片」**：所有公开案例实为 hybrid；成本优势来自分工与资产复用，不来自生成次数。
- 可复现性脆弱：custom node/模型/LoRA 版本漂移、seed 用整数存（2^64 需文本）、浮点/分辨率/采样器差异；用内容寻址缓存 + 锁文件。
- 数据与评测：研究数据多来自成片（含版权风险，Sakuga-42M 许可本身矛盾）；自评自判有偏好，需异模型 judge。
- 法律与舆情：AI 参与披露、作者/声优/原画师告知（『GetBackers』、『本好き』教训）、训练数据授权（MangaNinja 等 NC 许可不可商用）。
- 产能侧：中割り自动化可能切断新人培养；供应商停服（Sora 2 之鉴）要求多供应商+可迁移资产。
- 格式坑：OTIO 无音频增益/字幕样式；タイムシート 手写 OCR 需人工校验；24/23.976/29.97 与 3コマ打ち 换算。
- 预算：单镜候选 2–3、单 cut 重试 3–5 封顶；先预览后高清；按镜记录 token/秒/GPU 时长。