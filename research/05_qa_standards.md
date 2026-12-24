# Research 05 · 质量检查、评估指标与技术标准
KEY FACTS:
- 数字制作主链为 レイアウト→原画→動画→動画検査→スキャン/トレス→色指定→仕上げ→仕上検査→撮出し→撮入れ→撮影→ラッシュ（TAKE0/1/2）→編集→V編→納品，每次 hand-off 都是一次 check（AJA/Oki 2026）。
- ラッシュ分三档：TAKE0 只由演出・作監・進行看作画和タイミング（不看色），TAKE1 各 section 责任人看色味与処理，TAKE2 以后确认返修是否落实。
- 30 分 TV 动画 1 话约 300 カット、动画 3,000–4,000 枚（AJA/JAniCA 育成事業按 350–380 カット・1〜1.2 万枚估算，近年有 1 万枚超作品）。
- AJA 制作進行マニュアル工期雏形：レイアウト 3 週＋原画 3 週＋動画・仕上・背景・撮影・リテイク各 1 週＝13 週（无缓冲），編集 3–5 小时/话。
- JFTC 2025-12 报告：标准 1 话 300 カット，但返修反复可膨胀到 600 カット超；一括委託契约常见「返修约 1 割（10%）内不追加报酬」。
- JFTC 2025-12：无报酬返修经历 元請 17.0%、下請 26.6%、フリーランス 27.8%；V編 阶段差し替え需重做音響，1 话约 130 万円、剧场约 1,000 万円。
- 仕上げ・彩色・検査 占 1 话预算约 10.5%（2017 成本模型，Oki 2026 引用）；スケジュール 紧张时会跳过仕上検査并放弃返修。
- 返修可追溯至編集、V編、放送後和 DVD リテイク，越晚发现成本越高（估算乘数 1×→3–5×→10–30×→50×+）。
- 时长与结构：30 分枠＝本編約 24 分＋CM 約 6 分，A/B パート各約 10 分，OP/ED 各約 90 秒；TV 动画平均镜头长约 3–5 秒（12.8–14 カット/分）。
- タイムシート 1 秒＝24 コマ，尺用「秒＋コマ」（如 3+6），TV 动画以 3 コマ打ち（8 枚/秒）为标准，2 コマ打ち＝12 枚/秒；○=順送り中割、●=逆シート、＊=空セル。
- 高清规格：1920×1080 16:9，仕上げ 惯例留 10% 余白 → 2112×1188；192 dpi＝1920×1080、144 dpi＝1440×810、保存扫描 400 dpi TIFF（约 4 GB/cut）。
- 制作 24 fps（23.976），TV 放送 29.97i/60 field 经 2-3 pulldown；アニメ 因重复帧多常直接以 29.97i 完結。
- 交付：ProRes 422 HQ 10-bit 4:2:2（1080p24 约 176 Mbps / 79 GB/h），Rec.709/BT.1886、legal range；IMF App 2E（ST 2067-21）是 JPEG 2000，IMF 里的 ProRes 由 SMPTE RDD 45 规定。
- OpenTimelineIO 是 ASWF 托管的编辑时间线 JSON 交换格式，adapter 覆盖 CMX3600 EDL、AAF、FCP7 XML、FCPX XML；v0.16 后非核心 adapter 拆到 OpenTimelineIO-Plugins。
- OpenRaster .ora 是 ZIP：mimetype『image/openraster』必须首位且不压缩，含 stack.xml（栈顶在前、layer 有 src/x/y/opacity/visibility/composite-op）、data/*.png、Thumbnails/thumbnail.png、mergedimage.png。
- 声音：48 kHz/24-bit PCM，日本放送 ARIB TR-B32 目标 −24 LKFS ±1（−25〜−23）、True Peak ≤ −1 dBTP（ITU-R BS.1770-4）。
- VBench 指标可直接复用：Subject Consistency 用 DINO 帧间余弦、Background 用 CLIP、Temporal Flickering 用静态场景帧间 MAE、Motion Smoothness 用 AMT 插帧误差。
- 角色一致性常用 ArcFace 余弦（人脸默认阈值约 0.5），但真人权重对二次元/侧脸失准（iCartoonFace 上 ArcFace+FL 最佳，DINOv2 常作替代）；pHash 64-bit 阈值 ≤10 为同源、≤5 近重复、>20 开始误并。
- SyncNet LSE-D/LSE-C 虽常用（经验线 LSE-D≤8–9、LSE-C≥6–7），但 2026 Sensors 实测其与真实播出偏移基本不相关；AJA 手册的標準工期之外，公开文献无任何動画検査/仕上検査自动化论文或缺陷数据集。
- 多人评审一致性：2 人 Cohen's κ、多人 Fleiss' κ、可缺失 Krippendorff's α；Landis–Koch 0.41–0.60 中等、0.61–0.80 实质、>0.80 几乎完美，Krippendorff α≥0.80 可靠。

SOURCES:
- Oki, T. (2026) Engineering the Japanese Anime Production Pipeline: A Survey of Tools, Data Formats, Timesheets, Production Management, and Open Problems (Zenodo) https://zenodo.org/records/22507063
- 日本アニメーター・演出協会（AJA）TVアニメシリーズ制作における制作進行のマニュアル https://aja.gr.jp/download/tv-anime_seisakushinko_manual?wpdmdl=1601&refresh=5fc5f9844839c1606809988
- 公正取引委員会「アニメーション産業の取引実態に関する調査報告書」2025年12月 https://www.jftc.go.jp/file/251224_AnimePressRelease.pdf
- 文化庁 アニメーション制作業務の契約・発注の手引き（役務・成果物・検査の整理） https://www.bunka.go.jp/seisaku/bunka_gyosei/kibankyoka/kenshukai/pdf/94028601_02.pdf
- 経済産業省「Chapter 1／製作工程」（アニメーション制作工程） https://warp.da.ndl.go.jp/info:ndljp/pid/10955904/www.meti.go.jp/policy/media_contents/downloadfiles/producer/New_Folder/3/03-17.pdf
- 文化庁メディア芸術アーカイブ（MACC）アニメーション用語解説 https://macc.bunka.go.jp/wp-content/uploads/2023/01/3d37e47c0a540f69b2d4e7809f72a013.pdf
- アナログアニメの制作工程と作画工程での分業体制（J-STAGE） https://www.jstage.jst.go.jp/article/amr/11/6/11_110601/_pdf
- 松永伸太朗「作画用紙上での協働とインストラクション」年報社会学論集33号 (2020) https://www.jstage.jst.go.jp/article/kantoh/2020/33/2020_6/_pdf
- GapFill / No Pixel Left Behind: Filling Gaps in Anime Colorization (CHI 2026) https://dl.acm.org/doi/10.1145/3772318.3790968
- GapFill: アニメ調彩色における塗り残しの解消を支援するツール（WISS 2025） https://www.wiss.org/WISS2025Proceedings/data/demo/2-C15.pdf
- CGWORLD: OLM SAKUGADO / SHIAGEDO と ANIMINS プロジェクト（ACTF2026 in TAAF） https://cgworld.jp/article/actf2026-in-taaf3-olm.html
- VBench: Comprehensive Benchmark Suite for Video Generative Models (CVPR 2024, arXiv:2311.17982) https://arxiv.org/pdf/2311.17982v1
- VBench Supplementary Material (metric definitions) https://openaccess.thecvf.com/content/CVPR2024/supplemental/Huang_VBench_Comprehensive_Benchmark_CVPR_2024_supplemental.pdf
- Delivered Audio-Visual Synchronisation of AI-Generated Talking-Head Video vs SyncNet Lip-Sync Metrics (Sensors 2026) https://www.mdpi.com/1424-8220/26/24/8074
- Siyao et al. Deep Animation Video Interpolation in the Wild / AnimeInterp (CVPR 2021) https://openaccess.thecvf.com/content/CVPR2021/papers/Siyao_Deep_Animation_Video_Interpolation_in_the_Wild_CVPR_2021_paper.pdf
- Chen et al. Improving the Perceptual Quality of 2D Animation Interpolation (EISAI, LPIPS/CD) https://ar5iv.labs.arxiv.org/html/2111.12792
- OpenTimelineIO Feature Matrix (adapters: EDL, AAF, FCP XML, FCPX XML) https://opentimelineio.readthedocs.io/en/v0.15/tutorials/feature-matrix.html
- OpenTimelineIO ASWF Project Review 2026 https://tac.aswf.io/meetings/2026-11-11/OTIO_Annual_Review_2026.pdf
- OpenRaster File Layout Specification https://openraster.org/baseline/file-layout-spec.html
- OpenRaster Layer Stack Specification https://openraster.org/baseline/layer-stack-spec.html
- Apple ProRes White Paper (日本語版, 2014) https://www.apple.com/support/assets/docs/products/finalcutpro/Apple_ProRes_June_2014_loc_ja_JP.pdf
- SMPTE ST 2067-21 Interoperable Master Format — Application #2E https://pub.smpte.org/doc/st2067-21/20260723-pub/index.html
- SMPTE RDD 45: IMF Application ProRes https://pub.smpte.org/pub/rdd45/
- Netflix Delivery Specs: Cameras, IMF, HDR, Audio (CineMath) https://www.cinemath.app/guides/workflows/netflix-delivery-specs
- AniLaPaint 1.7 仕様：画像ファイルインポート（DPI・10%余白 2112×1188） http://anilasoft.jp/help/anilapaint-1-7/specification/image/import/index.htm
- 文化庁メディア芸術アーカイブ「ラス」データ下準備ガイダンス（200dpi・フォルダ構成） https://macc.bunka.go.jp/wp-content/uploads/2023/01/543f8a6ff92d0f96f84703af729de94a.pdf
- ARIB TR-B32 デジタルテレビ放送番組におけるラウドネス運用規定 https://www.arib.or.jp/kikaku/kikaku_hoso/desc/tr-b32.html
- SSIMPLUS VOD Monitor REST API（ARIB TR-B32: −25〜−23 LKFS, TP < −1 dBTP） https://speca.io/ssimwave/ssimplus-vod-monitor-rest-api/2.23.0
- Interra Systems BATON Datasheet（自動QC項目） https://www.interrasystems.com/pdf/datasheet/baton-datasheet.pdf
- Telestream Vidchecker 仕様（自動QC項目・テンプレート） https://primary.telestream.net/vidchecker/specs.htm
- iQIYI iCartoonFace: Cartoon Face Recognition: A Benchmark Dataset (ACM MM 2020) https://hub.baai.ac.cn/view/2971
- AIFR: Adaptive Identity Feature Recovery for Diffusion-Based Makeup and Anime Portraits (arXiv) https://arxiv.org/html/2611.15764
- Fizgig FACE_BACKENDS.md（ArcFace threshold / DINOv2 for anime notes） https://github.com/shootthesound/Fizgig/blob/v9.0.0/docs/FACE_BACKENDS.md
- BlazeBVD: Make Scale-Time Equalization Great Again for Blind Video Deflickering (ECCV 2024) https://arxiv.org/html/2403.06243v1
- imgsim-py（pHash Hamming distance thresholds） https://pypi.org/project/imgsim-py/
- TransNetV2 PyTorch（shot boundary detection ベンチマーク） https://pypi.org/pypi/transnetv2-pytorch/json
- Koo & Li (2016) Computing Inter-Rater Reliability for Observational Data: An Overview and Tutorial (PMC) https://pmc.ncbi.nlm.nih.gov/articles/PMC3402032/
- Landis & Koch κ interpretation table (The Computer Journal 64(3) 付録) https://academic.oup.com/comjnl/article-pdf/64/3/473/41430049/bxaa172.pdf
- VMAF Explained: How Netflix's Video Quality Score Works (AIOZ) https://aiozstream.network/knowledge-hub/detail/vmaf-explained-how-perceived-video-quality-is-measured/
- Wikipedia: テレビアニメ（標準フォーマット） https://ja.wikipedia.org/wiki/%E3%83%86%E3%83%AC%E3%83%93%E3%82%A2%E3%83%8B%E3%83%A1
- Wikipedia: コマ打ち（1コマ・2コマ・3コマ打ち） https://ja.wikipedia.org/wiki/%E3%82%B3%E3%83%9E%E6%89%93%E3%81%A1
- WEBアニメスタイル「撮影」連載（フォーマット設定・ラッシュ・V編） http://animestyle.jp/author/style/page/79/
- 「魔法少女アイ4話」V編（尺は編集で決まりV編では変えない） https://anime-antena00.seesaa.net/article/146326041.html
- アニメ！アニメ！: アニメ業界の編集マンがクロストーク（V編＝オンライン編集） https://animeanime.jp/article/2016/10/12/30891.html
- スタジオジブリ『ゲド戦記』制作日誌：動画・動画検査 https://www.ghibli.jp/ged_01/30special/000595.html
- 機動戦士ガンダム THE ORIGIN 撮影監督インタビュー（撮打ち・色パカ・フレア） https://www.gundam-the-origin.net/special/interview21.html
- 東映アニメーション 社員インタビュー（色指定・色彩設計） https://recruit.toei-anim.co.jp/recruit_grad/interview/employee/mn.html
- 文化庁 アニメ人材育成レポート（作画チェック観点：線・比率・重心・クレナップ等） https://www.bunka.go.jp/animepf/assets/files/report.pdf
- 日本映画大学 資料（23.976 / 29.97 / 59.94 とタイムコード） https://www.nfaj.go.jp/fc/wp-content/uploads/sites/5/2017/03/a0c8088fdf09bbd4ba1436b1a317da52.pdf
- 神戸大学 研究資料（テレビアニメのショット長・カット頻度） https://da.lib.kobe-u.ac.jp/da/kernel/81000294/81000294.pdf
- 山本 (1993) テレビアニメにおけるカット技法の実態（日本発達心理学会誌） https://www.jstage.jst.go.jp/article/jjdp/4/2/4_KJ00003367904/_pdf
- 新潟日報「ちびまる子ちゃん」1話分は70人で5カ月 https://www.niigata-nippo.co.jp/articles/-/833317
- TBS NEWS DIG: アニメ制作にAI導入の波（動画4000枚〜1万枚超） https://newsdig.tbs.co.jp/articles/-/2787723?page=2
- JAniCA 若手育成プロジェクト計画書（350〜380カット・1万〜1.2万枚前提、単価） https://www.janica.jp/events/h23wakate/h23project.pdf

CONFIDENCE:
高把握（有清晰公开出处）：流程顺序与各检查者职责、红线错误类型、300 カット/3–4 千枚动画/1 万枚超、13 週工期模板、編集 3–5 小时、TAKE0/1/2 架构、色パカ/塗り漏れ/撮ミス/フレア・パラ等术语、JFTC 的 300→600 カット・17.0%/26.6%/27.8%・10% 返修容忍・130 万/1,000 万円 V編 案例、仕上+彩色+検査 ≈10.5% 预算、尺寸/DPI/10% 余白、24/23.976 fps 与 29.97i 2-3 pulldown、ProRes 422 HQ 码率、Rec.709/BT.1886/legal range、ARIB TR-B32 −24 LKFS、OTIO/OpenRaster/IMF/RDD45/Netflix 规格、VBench 定义、ArcFace 0.5 默认、iCartoonFace、pHash 阈值、κ/α 阈值、TransNetV2 F1、GapFill 与 OLM 数据。 中等把握：返修窗口 1 週間〜1 日与「スケジュール逼迫時は仕上検査を飛ばす」来自 AJA 手册的二手摘要与 Oki 综述引用；1980–90 年代的工序期数（経産省『アニメーションテキスト』系 PDF）为旧数据，现代作品更长；ASL 3–5 秒来自 1990 年代日本研究，现代作品可能更快。 属于本报告提出的工程建议（非行业既定标准，须校准）：所有标【建议】的自动 QC 阈值（ΔE00、ΔY、IoU 降幅、PCK、DINO 相似度、面积阈值等）；返修成本乘数表；FPY/precision 目标；抽样比例；命名与目录方案（S01E03_C012_...）；VLM 作为 triage 的定位。 有争议或证据相反：ArcFace 对二次元角色的可用性（真人权重常失效，需微调或换 DINOv2，各来源阈值不可互换）；SyncNet LSE-D/LSE-C 的阈值（经验线 ≤8–9/≥6–7 与 2026 Sensors 的「不相关」结论并存）；VMAF 93 是工程惯例而非 Netflix 官方标准，且对动画内容模型不可靠；VBench Temporal Flickering 仅对静态场景设计；Harding/Ofcom PSE 频闪规则未逐条核实，只作方法引用。 未能核实：AJA 手册 PDF 原文（10 MB 超限未能直接读取，依赖搜索摘要与 Oki 综述转述）；JFTC 报告原文（403，依赖 Oki 2026 转述与搜索摘要）；某具体工作室 cel 命名细节（仅知「レイヤー名＋3 文字＋4 桁」）；日本行业是否存在公开的 QC rubric 模板（未找到，报告中的清单为综合多方资料后设计）。

---

# 动画生产的质量检查、评估指标与技术标准

> 面向「LLM/图像模型出稿 + 确定性代码合成 + 人类作画监督审稿」管线。标注：【核实】=有公开出处；【建议】=本报告为系统设计给出的工程建议值，须在自有数据上校准；【常识】=业界通识/个人知识。日期约 2026-12。

## 1. 工业化流程中的检查节点

**主流程（数字制作，24 コマ/秒）**：絵コンテ → レイアウト＋ラフ原画（第一原画）→ 原画（第二原画/清書）→ 動画（中割り）→ **動画検査** → スキャン/トレス → **色指定** → 仕上げ（彩色・特効）→ **仕上検査（セル検）** → **撮出し**（演出チェック）→ 撮入れ → **撮影**（合成）→ **ラッシュチェック**（TAKE0 タイミング撮 / TAKE1 本撮 / TAKE2… リテイク上がり）→ 編集（オフライン）→ アフレコ・ダビング → **V編**（オンライン編集）→ 納品。Oki (2026) 指出：仕上以后全数字，但作画・動画検査・色指定仍纸/文件混合；**タイムシート是唯一贯穿全流程的控制文档**，且无任何行业通用数据模型。

| 检查节点 | 检查者（顺序） | 看什么（具体项） | 典型红线错误 |
|---|---|---|---|
| レイアウト／ラフ原画 | 制作進行（内容）→ 演出 → 作画監督（必要时総作監/監督） | 构图、视线、透视、相机指示（PAN・TU・TB・Follow）、背景指示、BOOK/セル分け、タイムシート記入、尺、角色与设定一致性 | 透视/比例崩、越轴、与コンテ不符、相机指示缺失、尺记错 |
| 原画（作監チェック） | 作画監督（総作監）→ 演出確認 | デッサン（骨格・重心・手足长度）、顔の比率・顔型統一、ポーズ・シルエット、表情、線の強弱・入り抜き、タイミング・原画番号、タップ位置、色トレス指定 | 顔崩れ、キャラ混同、手足构造错误、原画番号とタップ不一致、タイミング矛盾 |
| 動画検査（動検） | 動画検査 | 中割り轨道/枚数/等間隔、原画指示通りか、線の抜け・重なり・伸び縮み、均一な線、トレス精度、タップ割り、動画番号とタイムシート整合、割り間違い、セル重なり | 線抜け（→色漏れ）、割り間違い/逆行、原画と不整合、コマ数過不足 |
| 色指定（色打ち） | 演出・色彩設計・色指定・セル検査 | 场景色パターン（昼夜・時間帯）、基本色/影色/ハイライト、色トレス線色、特効指定、RGB/カラーチャート | 色パターン違い、色トレス線未指定、色値誤記 |
| 仕上げ・仕上検査 | 仕上検査（セル検） | 色指定通りか、塗り漏れ（塗り残し）、色間違い・**色パカ**（1 コマだけ色違いで明滅）、ゴミ、線の2値化状態 | 塗り残し、色パカ、線の穴による色漏れ |
| 撮出し・撮影 | 演出（撮出し）→ 撮影監督・撮影 | セルと背景の位置ズレ、撮影オーダー（透過光・パラ・フレア・ゴースト・入射光・クロスフィルタ・ディフュージョン）、カメラワーク、フレーム数、色味、撮ミス | 撮ミス、フレア/パラ抜け、位置ズレ、色味不一致、エフェクト欠け |
| ラッシュ | TAKE0：演出・作監・進行（作画とタイミングのみ、**色は見ない**）／TAKE1：各セクション責任者／TAKE2+：リテイク確認 | 作画・タイミング → 色味・処理 → 修正反映 | 尺ズレ、口パク・セリフのズレ、色パカ |
| 編集（オフライン） | 編集 | コンテの「秒＋コマ」通りか、カットのつなぎ、セリフ尺、A/B パート、全体尺（TV 1 話の編集 3–5 時間） | 尺超過/不足、カット順、間延び |
| V編（オンライン） | 編集・演出・作監・テロップ | スタッフロール、考査（パカパカ＝激しい明滅・エログロ）、黒パラ、口パク直し、色・明暗調整、テロップ。**尺は変更不可** | テロップ誤字、明滅、尺変更（V編後は音響やり直し＝別予算） |

**关键数字【核实】**：30 分枠＝本編約 24 分＋CM 約 6 分、A/B パート各約 10 分、OP/ED 各約 90 秒、アイキャッチ 5 秒。1 話 約 300 カット・原画約 300 枚・動画 3,000〜4,000 枚（学校教材、松永 2020）；AJA/JAniCA 育成事業は 350〜380 カット・10,000〜12,000 枚を前提、近年は 1 万枚超の作品も。AJA 制作進行マニュアルの工期雛形：レイアウト＋ラフ原画 3 週＋原画 3 週＋動画・仕上・背景・撮影・リテイク各 1 週＝**13 週**（バッファなし）。平均ショット長（ASL）3〜5 秒（テレビアニメ約 12.8〜14 カット/分）。24 コマ/秒、TV アニメは **3 コマ打ち**が標準（8 枚/秒）で、1 コマ＝1/24 s、2 コマ＝12 枚/秒。

**红线错误清单**：① 角色崩坏/身份错（顔型・髪・目・衣装・左右）；② 透视/轴线/比例错、越轴；③ 线抜け・線の重なり・线不闭合→色漏れ；④ 色パカ、色指定・色パターン違い、色トレス線漏れ；⑤ 割り間違い/逆行/中割り抜け、原画番号・動画番号・タイムシート不一致；⑥ 撮ミス（位置ズレ、フレア/パラ抜け、フレーム落ち、解像度/フレームレート違い）；⑦ 尺（本編尺超過、カット尺不一致、音ズレ）；⑧ 考査（明滅・不適切表現、テロップ/クレジット誤り）；⑨ 文件（命名規則違反、連番抜け、α/色空間/ビット深度違い、版の取り違え）。

## 2. 可自动化的 QA 指标/方法

| 自动质检项 | 方法 | 阈值建议 | 误报/漏报风险 |
|---|---|---|---|
| 规格/容器 | ffprobe/MediaInfo + 自写 schema 校验（分辨率、fps、bit depth、像素比、帧数、音轨、色标签）对照 manifest | 零容忍：帧数误差 0、时长＝Σcut 帧数 | 元数据错标；24 vs 23.976 误报 |
| 切点/时长 | OTIO/EDL 切点 vs TransNetV2/场景切分（±2 帧容差） | 切点偏差 >2 帧报警；cut 数一致 | 叠化/渐变/同场景连续镜头漏检；公开 F1：BBC 96.2、RAI 93.9、ClipShots 77.9 |
| 序列帧完整性 | 文件名解析＋哈希清单、α、空帧、重复帧 | 缺帧=0；意外全黑/全透明=0；非计划重复帧=0 | 合法的 1/2/3 コマ打ち hold 被误判为重复 |
| 角色一致性（cut 内） | 人脸检测→ArcFace/AdaFace embedding 对设定图/首帧余弦；无脸用 DINOv2（VBench Subject Consistency 同思路）；CLIP-I、DreamSim、pHash | ArcFace cos ≥ 0.5（人脸常用默认；二次元须微调，iCartoonFace 上 ArcFace+FL 最佳）；DINO 帧间相似 < 0.90–0.92 报警【建议】 | ArcFace 由真人训练，对夸张/侧脸/背面失准（有报告绘制角色 0/19 检出）；CLIP/DINO 对细部不敏感；pHash 对灰度/低信息图失效 |
| 跨 cut 角色一致性 | 角色设定表/多视角参考集建 gallery，Top-1 + margin | Top-1 命中且 cos margin ≥ 0.05【建议】；新角色 100% 人审 | 服装/时间带/表情变化误报；相似设计配角混淆 |
| 构图/pose 与 layout 一致 | layout overlay：线稿边缘对齐（ECC/特征）→ 线稿 IoU/Chamfer；DWPose/RTMPose 关键点 OKS/PCK；Depth Anything/MiDaS 深度相关 | 相对同 cut 基准线稿 IoU 降 >10%；PCK@0.1 < 0.85；深度 r < 0.9【建议】 | 相机运动需按相机轨迹 warp 再比；风格化变形、遮挡 |
| 布局遵循 | 安全框、中心线、三分线、视线方向；对 layout 站位/相机框 | 主体越安全框=0；头脚偏移 >5% 画幅报警【建议】 | 刻意破框、大透视 |
| 色板/色指定 | 读色指定表（HEX/RGB/カラーチャート），区域主色聚类，CIEDE2000 | 仕上前 ΔE00 ≤ 2（数字填色应=0）；撮影调色后 ≤ 5；色板外主色=0【建议】 | 光效/滤镜/渐层、抗锯齿混色、压缩色偏 |
| 塗り漏れ/未着色 | GapFill 式：闭合透明连通域 BFS＋面积阈值；线稿闭合性 | 连通域 ≥ 8–20 px（1080p）才报【建议】 | 高光留白、透け、色トレス線、水滴等小区域误报 |
| 色フリッカー/闪烁 | 静止区掩码（RAFT 光流）后帧间 ΔY/ΔE00、直方图 KL（BlazeBVD：HSV-V STE）；warping error；VBench Temporal Flickering（静态场景 MAE 归一化） | 静止区单帧 ΔY > 3–5/255 或 ΔE00 > 3；hold 段 MAE > 1.0/255【建议】 | 光流误差、运动模糊、柔焦污染 warping error；阴影/渐变合法变化误报 |
| 崩坏（手/眼/脸） | MediaPipe Hands 21 点/手指数、DWPose 骨架、脸部 landmark 对称度、Laplacian 清晰度；VLM 带设定图+rubric 打分 | 手指数≠5 或指节角异常→报；左右眼高/宽差 > 2σ；VLM 1–5 分 ≤2 转人工 | VLM 幻觉/位置偏差/自偏好；表现画、Q 版、兽人、遮挡误报 |
| 画面质量 | NIQE/BRISQUE/MUSIQ、Laplacian、块效应；对照母版 VMAF/SSIM/PSNR | VMAF ≥ 93、SSIM ≥ 0.99、PSNR ≥ 45 dB（参考型）；清晰度较首帧降 >30%【建议】 | 动画大面积平涂/细线易误报块效应；VMAF 对动画/游戏模型可靠性下降 |
| 黑帧/冻结/频闪 | 广播级 QC 同款（Baton/Vidchecker：black frame、freeze/duplicate frame、flash/PSE） | 黑帧 ≤ 2 帧；冻结 > 3 s 或计划外；1 秒内亮度跳变次数超限判 PSE | 有意黑场/回想/爆炸特效 |
| 口型同步 | SyncNet LSE-D/LSE-C；音量包络与嘴开合相关；口型 3 段型（開き/中間/閉じ）核对 | LSE-D ≤ 8–9、LSE-C ≥ 6–7 为经验线；口型开闭次数≈音素/モーラ数 | 2026 Sensors 实测 LSE 与真实偏移不相关（r≈−0.07〜0.08）；头位移动敏感 |
| 音频/响度 | ffmpeg ebur128（ITU-R BS.1770-4） | Integrated −24 LKFS ±1、TP ≤ −1 dBTP；48 kHz/24-bit PCM；无削波 | 有意强弱起伏；不同声道数 |
| 文字/字幕/テロップ | 日文 OCR + 与台本 diff；字幕行数/显示时长/安全区 | 文本一致率 100%（差异人工确认）；字幕 ≥1.5 s/行 | 艺术字、竖排、小字 OCR 误识 |
| 重复镜头/考査 | pHash/embedding 近重复聚类；敏感内容分类、参照图比对 | pHash Hamming ≤ 10 同源（≤5 近重复；>20 开始误并）；embedding cos ≥ 0.9 | 灰度/平涂冲突；同角色不同镜头误合并；考査只能作初筛 |

**局限与文献空白【核实】**：Oki (2026) 审计 48 篇论文后指出：不存在「動画検査/仕上検査自动化」论文，也不存在公开缺陷数据集；没有跨镜头颜色一致性检查或色指定表比对的实现；商业侧唯一自动化检查是成片「写真感度チェック」（按拍摄规格判 pass/fail）。学习型指标对生成稿多属无参考，阈值必须按角色/镜头类型/模型版本条件化，并与「参考型」（layout、色指定表、タイムシート、设定画）双轨。VLM-as-judge 只能做 triage，须 gold set 校准（位置随机化、多帧输入、盲评）。

## 3. 验收/抽样统计

| 指标 | 定义 | 目标/阈值建议 |
|---|---|---|
| 一次通过率 FPY | 无リテイク直接进下工程 ÷ 总检查数，按 gate 分（作監/動検/仕上検査/TAKE1） | AI 草稿首轮接受率 ≥60–70%，成熟后 ≥85%【建议】 |
| 接受率 | 人工 gate 通过 ÷ 提交，按 S1/S2/S3 分级 | 与成本模型挂钩 |
| 返修率（リテイク率） | リテイク本数 ÷ 総カット；行业惯例「一括委託约 10% 内不追加报酬」；实测公开数据缺失 | 以 10% 为预算红线【核实惯例】 |
| 返修循环分布 | 每 cut 返修轮次（0/1/2/3+）直方图、均值、P95，按阶段分 | 跟踪长尾 cut |
| 漏检率 | 下游/观众发现缺陷 ÷ 总缺陷；可用注入缺陷（seeded）+ 核查或 capture-recapture | 零缺陷 n 样本时 95% 上界 ≈ 3/n（n=30→10%，n=60→5%） |
| 误报率/复核工时 | 每 cut 报警数、报警后确认率（precision） | precision ≥0.5 才值得上线【建议】 |
| 评审一致性 | 2 人 Cohen's κ；多人 Fleiss' κ；可缺失用 Krippendorff's α（0–3 级用加权 κ）。Landis–Koch：0.41–0.60 中等、0.61–0.80 实质、>0.80 几乎完美；Krippendorff α≥0.80 可靠 | 红线判定 κ≥0.80；S2/S3 分级 α≥0.67【建议】 |

**Rubric 设计**：缺陷分类学 D1 角色（顔/髪/衣装/比率）、D2 デッサン/透视、D3 線（抜け/重なり/強弱）、D4 色（パカ/塗り漏れ/色指定）、D5 タイミング/尺、D6 撮影/エフェクト、D7 規格/文件、D8 考査/テロップ。每项 0–3：0 合格；1 可接受小瑕；2 应修（S2）；3 红线（S1，阻塞下游）。规则：任一 S1 → Reject；有 S2 → Revise（逐项列出）；仅 S3 → Accept with notes。每条记录 `{cut, frame, class, severity, bbox, reviewer, timestamp, version}` 并回灌为自动检测训练集。校准：20–50 个 gold cut（含已知缺陷与正常样本），评审者先过校准、盲评、随机顺序；AQL 抽样：auto-flag 100% 人审，auto-pass 抽 5–10%（300 cut/话 ≈ 15 cut/话），新角色/新模型版本则 100%。

## 4. 文件/数据标准与交换格式

| 类别 | 格式/标准 | 关键事实 |
|---|---|---|
| 时间线交换 | **OpenTimelineIO (OTIO)** JSON（.otio/.otioz/.otiod）；ASWF 托管；adapters：CMX3600 EDL、FCP7 XML、FCPX XML、AAF、ALE | 非媒体容器；v0.16 后非核心 adapter 移至 OpenTimelineIO-Plugins；AAF adapter 需 PyAAF；2026 路线图含 OCIO 色彩管理、stream mapping；v0.18 加 per-clip color/marker RGB；注意 FCP7 XML≠FCPX XML |
| 传统编辑 | EDL（CMX 3600，纯文本，丢特效信息）、AAF（Avid，保留效果/链接，重）、FCPXML | 行业通用但信息有损 |
| 分层图像 | **PSD**；**OpenRaster .ora**（ZIP：`mimetype`=`image/openraster` 必须首个且不压缩；`stack.xml`；`data/*.png`；`Thumbnails/thumbnail.png` ≤256×256；`mergedimage.png`）；SVG | stack.xml：`<image w h xres yres version>`，栈顶在前，`<layer src name x y opacity visibility composite-op>` 可嵌套；现行 0.0.6 |
| 序列帧 | セル TGA 連番（α 付き）→ 背景 PSD→TGA/PNG；撮影合成 After Effects / RETAS Studio；EXR 用于 VFX | 某工作室命名：レイヤー名＋任意 3 文字＋4 桁数字；セル A,B,C… 付番 |
| 纸档案 | TIFF 400 dpi（TRIGGER 保存例，1 cut 約 4 GB）；扫描 1280–1920 px / 140 dpi（2014）；入稿 200 dpi PNG/TGA/TIF | 数字化程度不均一 |
| タイミング | **XDTS**（Toei Digital Timesheet，JSON，CLIP STUDIO PAINT 联名，2018 发布、2026 开源）；Excel 手タイムシート、香盤表 | XDTS 含 frame 级 action/cell/camera/dialogue；无版本、无颜色、无区间时长 |
| 工程管理 | 香盤表、進行表、リテイク表（斜線→日付→半分→塗り潰し）、撮入れ表、カット袋（話数・タイトル・カット番号・尺・担当サイン・セル枚数・スキャン解像度/オフセット・トレース枚数・申し送り） | 香盤表列：シーン/カット/尺（秒＋コマ）/場所/時間帯/キャラ/内容/服装/小物/撮影処理 |
| 交付母版 | **ProRes 422 HQ**（10-bit 4:2:2；1920×1080 24p ≈176 Mbps、79 GB/h；29.97p ≈220 Mbps）；**IMF ST 2067-21 App 2E**（JPEG 2000 RGB 4:4:4 full range）；**IMF ProRes = SMPTE RDD 45**（422 LT/422/HQ）；Netflix Backlot SDR：ProRes 422 HQ、UHD 容器、legal range、Rec.709/BT.1886、原生帧率、TC 从 00:00:00:00、无 bars/tone/slate、PCM 48 kHz/24-bit | ProRes 不等于 IMF；Netflix App 2E 版本 2016/2020/2023 |

**命名与目录（【核实】+【建议】）**：已知事实：FY2017 规范为 folder hierarchy（series/title → episode → cut number → stage）+ 命名规则（title, episode, cut number, stage name, material name）；TV アニメは通しカット番号主流、映画・東映系は「シーン・カット制」（例 `1-16`＝第 1 シーン 16 カット目）、シーン記号 A,B,C…；尺は「秒＋コマ」（例 `3+6`）。建议方案（非行业标准）：`{series}_{ep}_{cut}_{frame:04d}_{stage}_v{ver}.{ext}`，如 `S01E03_C012_0100_genga_v003.tga`；目录 `/S01/E03/cut_012/{layout,genga,douga,shiage,bg,comp,review,timesheet.xdts,retake.csv}`。タイムシート：24 行/秒、6 秒/页常见；数字写在一枚起始帧、下一数字前保持；○＝順送り中割、●＝逆シート、＊＝空セル；0.5 秒＝12 コマ。

**技术规格**：画幅 16:9、1920×1080；仕上げ 10% 余白 → **2112×1188**（AniLaPaint：业界惯例 10% 余分、商用撮影软件前提）；DPI：192 dpi＝1920×1080、144 dpi＝1440×810（TV 有 1440×810 仕上げ例）、4K＝384 dpi。帧率：制作 24 fps（23.976），TV 放送 29.97i/60 field、2-3 pulldown；アニメ因重复帧多常以 29.97i 完結。色彩：作画/仕上げ多用 sRGB（gamma 2.2），交付母版 Rec.709 / BT.1886（gamma≈2.4）、10-bit 4:2:2、legal range（10-bit 64–940）。音频：48 kHz/24-bit PCM，ARIB TR-B32：−24 LKFS ±1（−25〜−23）、True Peak ≤ −1 dBTP。

## 5. 质量指标如何与成本挂钩

**事实**【核实】：JFTC 2025-12 报告：标准 1 話約 300 カット，因制作委员会反复返修出现 1 話 **600 カット超**（持续一季）的案例；无报酬返修经历 元請 17.0%（53 社中）、下請 26.6%（64 社中）、フリーランス 27.8%（144 人中）；一括委託契约常见「返修约 1 割（10%）以内不追加报酬」；返修可追溯至編集・V編・放送後・DVD リテイク；**V編 差し替えは音響作り直しで 1 話約 130 万円、劇場約 1,000 万円**。AJA：返修窗口 1 週間〜1 日，V編・ダビング前が期限、V編後は別予算。Oki 2026 引用 2017 成本模型：仕上げ・彩色・検査 占 1 話予算 **10.5%**。AJA 育成試算：作画監督 300 枚/日、動画検査 ~175 枚/日、動画 1 枚 5 分〜2 時間。スケジュール逼迫時は仕上げ検査を飛ばし返修放棄の運用報告あり。

**返修成本乘数（估算【建议】）**：レイアウト/原画検 1×；動画検査 1.3–2×；仕上検査 2–3×；撮影/ラッシュ TAKE1 3–5×；編集/V編 10–30×（1 話 130 万円級＋スケジュール波及）；放送後/DVD 50×+。

**阈值设定方法**：argmin_θ [C_FN·p_FN(θ) + C_FP·p_FP(θ)]，令漏检成本 C_FN ≫ 人审成本 C_FP（10–50×），自动层取高召回工作点（recall 0.90–0.95），由人审过滤。三级 gate：红（S1）必报→100% 人审；黄（S2 疑似）→低置信复核；绿→5–10% 抽样＋每周 gold set 审计。按风险加权抽样：新角色、新镜头类型、新 prompt/模型版本 100%；统计抽样发现率超阈即上调抽样比。预算换算：每话人工 QC ≈ 300 cut × 2–5 分钟 = 10–25 人时；自动 QC 目标压到 20–30%（仅审 flagged＋抽样）。

## 6. 人工 gate 检查清单（样例）

**Gate 1 レイアウト・ラフ原画（制作進行→演出→作画監督）**
- [ ] コンテのカット番号・尺（秒＋コマ）・セリフ・カメラワーク転記
- [ ] 1920×1080・安全枠；PAN/TU/TB/Follow の開始・終了・イージング
- [ ] 背景美術への指示（BOOK 番号）、セル/BG の分け
- [ ] 設定画一致（顔型・髪・衣装・小物・左右）
- [ ] パース・重心・手足の長さ・アイレベル・シルエット
- [ ] 芝居・視線・コンテ一致
- 判定：S1 不通過（不可进原画）／S2 修正後再提出

**Gate 2 作画監督チェック（原画）**
- [ ] キャラ統一（顔・体型・衣装・色トレス）；設定逸脱なし
- [ ] デッサン（骨格・関節・重心・透視）；手・足・指の本数と構造
- [ ] 線の強弱・入り抜き・二重線/クレナップ・線の抜け
- [ ] タイムシート：原画番号・タイミング・タップ・中割り指示（○/●）・レイヤー（A/B/C）
- [ ] 軌道・シルエット・前後関係；線が閉じているか
- 判定：通過／部分修／全修（リテイク表に cut・原画番号・理由コード・期限）

**Gate 3 動画検査**
- [ ] 原画・タイムシート・動画番号・コマ数一致
- [ ] 中割りが指示通り（軌道・等間隔・イージング）
- [ ] 線の抜け・重なり・伸び縮み・太さ均一・トレス精度
- [ ] 割り間違い・逆行・ループ・タップ割り・欠番/重複番号
- [ ] 線が閉じている（塗り漏れリスク）／ゴミ
- 判定：通過（撮入れ）／修正／差し戻し

**Gate 4 仕上検査（セル検）**
- [ ] 色指定表通り（基本色・影色・ハイライト・色トレス線）
- [ ] 塗り漏れ・色トレス漏れ・色パカ（1 コマ色違い）
- [ ] 特効指示（透過光・グラデ・エアブラシ）の有無と範囲
- [ ] ゴミ・アンチエイリアス・線の2値化・はみ出し
- [ ] 色パターン（時間帯・回想・天候）の整合
- 判定：通過（撮入れ表へ）／リテイク

**Gate 5 撮出し・撮影・ラッシュ**
- [ ] セル・背景の位置ズレ、フレーム数、カメラワークがタイムシート/撮打ち通り
- [ ] 撮影エフェクト（フレア・パラ・ゴースト・入射光・クロスフィルタ・ディフュージョン）の有無と強さ
- [ ] 色味・光源方向・時間帯の隣接カット連続性
- [ ] 撮ミス・エフェクト抜け・ムラ
- [ ] 尺・口パク・セリフ位置（TAKE1）
- 判定：TAKE1 通過／リテイク表（担当：演出/作画/仕上/撮影）

**Gate 6 V編（納品前）**
- [ ] 全体尺・各パート境界・枠
- [ ] テロップ・クレジット・ロゴ・権利表記（OCR＋人手）
- [ ] 考査（明滅・不適切表現）
- [ ] 色・明暗・黒パラ最終調整；ラウドネス −24 LKFS、TP ≤ −1 dBTP
- [ ] 納品仕様（解像度・fps・色空間・bit depth・音声・命名・メタデータ）
- 判定：納品可／差し替え（別予算）

## 7. 对系统设计的要点
- 以「タイムシート＋OTIO＋香盤表」为单一真源：每 cut 一条 record（cut_id、frames、fps、cells[]、camera[]、dialogue[]、status、defects[]）。
- 自动 QC 统一输出 defect schema：`{cut, frame_range, class, severity, bbox, confidence, method, evidence}`，并驱动返修表状态机。
- 阈值按角色/镜头类型/模型版本条件化并保留 gold set 回归；先做确定性校验（规格、帧数、序列、色板、线稿闭合、塗り漏れ、色パカ、口パク 3 段型），再上学习型指标（ArcFace/DINO、pose、VLM）仅作 triage。
- GapFill（BFS 透明连通域＋U-Net 色提案，准确率 81.68%）与 OLM SHIAGEDO（每 cut 现场训练、用后丢弃模型，约 80%，基础研究 ~90%）证明「cut-level on-the-fly 小模型」在动画 QC 可行，且规避版权与泛化问题。