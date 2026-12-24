"""Built-in demo scenario 《风铃与旧车站》 used by ``sakuga demo``.

The mock provider replays these hand-written structures so the whole pipeline
(including rendering a small mp4) can be exercised offline.  Real providers
ignore them entirely.
"""

from __future__ import annotations

DEMO_TITLE = "风铃与旧车站"
DEMO_PROJECT_ID = "demo-short"
DEMO_FPS = 24
DEMO_WIDTH = 1280
DEMO_HEIGHT = 720
DEMO_RUNTIME_SEC = 12

DEMO_STORY = """# 风铃与旧车站

盛夏的午后，蝉鸣把时间拉得很长。小镇尽头有一座废弃多年的旧车站，木造的屋檐下还挂着一只褪色的风铃。

十六岁的阿澈沿着生锈的铁轨走回这里。她穿着浅蓝色的连衣裙，短发被风吹得微微扬起。小时候，她总在这里等妈妈下班的那班车。

风忽然大了。风铃“叮”地响了一声，一张夹在旧站牌缝里的车票飘了下来。阿澈伸出手，稳稳地接住了它。票面上是十年前的日期，终点站写着“远方”。

她怔了一下，然后忍不住笑了。

“……还在啊。”她轻声说。

远处传来一声汽笛，一列看不见的火车驶过夏日的原野。阿澈把车票贴在胸口，抬头望向风铃。阳光穿过褪色的玻璃，落在她的侧脸上。
"""

# --------------------------------------------------------------------------- #
# P1 — source analysis content
# --------------------------------------------------------------------------- #

SOURCE_ANALYSIS = {
    "sources_used": ["SRC-001"],
    "logline": "盛夏午后，少女阿澈回到废弃的旧车站，接住一张十年前的车票，与童年的记忆温柔重逢。",
    "synopsis_short": "阿澈在废弃旧车站被风吹落的一张旧车票勾起童年回忆，她接住车票，轻声说“还在啊”。",
    "synopsis_long": (
        "盛夏午后的废弃旧车站，木屋檐下的褪色风铃仍在响。十六岁的阿澈穿着浅蓝色连衣裙回到这里——"
        "小时候她总在这里等妈妈下班的那班车。一阵风把夹在旧站牌缝里的车票吹落，阿澈伸手接住："
        "票面是十年前的日期，终点站写着“远方”。她怔住，随后笑了，轻声说“……还在啊。”"
        "远处汽笛响起，一列看不见的火车驶过原野，阳光落在她的侧脸上。"
    ),
    "chapter_index": [
        {
            "ref_id": "SRC-001#1",
            "title": "旧车站与风铃",
            "locator": "paragraphs 1-2",
            "summary": "盛夏午后，废弃旧车站的屋檐下挂着褪色风铃；阿澈回到这里，回忆小时候等妈妈下班。",
            "characters": ["CH-001"],
            "key_events": ["阿澈回到旧车站", "交代童年回忆"],
        },
        {
            "ref_id": "SRC-001#2",
            "title": "风与旧车票",
            "locator": "paragraphs 3-5",
            "summary": "风铃响起，旧车票飘落，阿澈接住并认出十年前的日期与“远方”终点站。",
            "characters": ["CH-001"],
            "key_events": ["风铃响", "车票飘落", "阿澈接住车票", "阿澈说“还在啊”"],
        },
        {
            "ref_id": "SRC-001#3",
            "title": "汽笛与阳光",
            "locator": "paragraph 6",
            "summary": "远处汽笛响起，阿澈把车票贴在胸口，抬头望向风铃，阳光落在侧脸上。",
            "characters": ["CH-001"],
            "key_events": ["汽笛", "阿澈贴车票于胸口", "抬头望风铃"],
        },
    ],
    "characters": [
        {
            "character_id": "CH-001",
            "name": "阿澈",
            "aliases": ["阿澈"],
            "role": "protagonist",
            "summary": "十六岁少女，回到童年常去的旧车站，与旧时光温柔重逢。",
            "appearance": "深蓝色齐耳短发，左眼下一颗小泪痣；浅蓝色连衣裙、白色圆领、腰间浅蓝缎带，白色帆布鞋。",
            "personality": "安静、念旧、细腻；情绪克制，用微笑代替眼泪。",
            "speech_style": "轻声、简短、留白多；全片仅一句台词。",
            "motivation": "回到童年等待妈妈下班的旧车站，确认那些记忆仍然“还在”。",
            "arc": "从平静回望、怔住，到微笑释然，与时间达成和解。",
            "relationships": ["妈妈（只在回忆中提及，未出场）"],
            "iconic_lines": ["……还在啊。"],
            "visual_cues": ["深蓝短发", "浅蓝连衣裙", "白色发夹", "旧车票", "风铃"],
            "evidence": [
                {"source_id": "SRC-001", "locator": "paragraph 2", "quote": "她穿着浅蓝色的连衣裙，短发被风吹得微微扬起。"},
                {"source_id": "SRC-001", "locator": "paragraph 5", "quote": "“……还在啊。”她轻声说。"},
            ],
        }
    ],
    "world": {
        "setting": "现代中国南方小镇，盛夏，无人售票的废弃旧车站月台。",
        "rules": [],
        "locations": [
            {
                "location_id": "LOC-001",
                "name": "旧车站月台",
                "description": "木造屋檐、生锈铁轨、斑驳站牌；屋檐下挂着一只褪色风铃。",
                "time_variants": ["afternoon"],
                "visual_cues": ["木造屋檐", "旧站牌", "风铃", "铁轨", "夏日原野"],
                "evidence": [
                    {"source_id": "SRC-001", "locator": "paragraph 1", "quote": "木造的屋檐下还挂着一只褪色的风铃。"}
                ],
            }
        ],
        "terminology": ["风铃", "旧站牌", "旧车票", "汽笛"],
    },
    "themes": ["时间与记忆", "告别与成长", "日常中的温柔"],
    "motifs": ["风铃", "旧车票", "蝉鸣", "汽笛", "阳光"],
    "timeline": [
        {"order": 1, "event": "盛夏午后，阿澈回到废弃旧车站", "source_refs": [{"source_id": "SRC-001", "locator": "paragraph 1-2", "quote": ""}]},
        {"order": 2, "event": "风铃响起，旧车票飘落，阿澈接住", "source_refs": [{"source_id": "SRC-001", "locator": "paragraph 3-4", "quote": ""}]},
        {"order": 3, "event": "阿澈轻声说“还在啊”", "source_refs": [{"source_id": "SRC-001", "locator": "paragraph 5", "quote": "……还在啊。"}]},
        {"order": 4, "event": "汽笛响起，阿澈把车票贴在胸口，抬头望风铃", "source_refs": [{"source_id": "SRC-001", "locator": "paragraph 6", "quote": ""}]},
    ],
    "iconic_scenes": [
        {
            "scene_id": "SC-001",
            "name": "接住旧车票",
            "source_refs": [{"source_id": "SRC-001", "locator": "paragraph 3-4", "quote": "阿澈伸出手，稳稳地接住了它。"}],
            "why_it_matters": "全片的核心动作与情感转折点。",
            "adaptation_priority": "must_keep",
        },
        {
            "scene_id": "SC-002",
            "name": "风铃响起",
            "source_refs": [{"source_id": "SRC-001", "locator": "paragraph 3", "quote": "风铃“叮”地响了一声"}],
            "why_it_matters": "引出车票的道具线索，也是全片的听觉母题。",
            "adaptation_priority": "must_keep",
        },
        {
            "scene_id": "SC-003",
            "name": "抬头望风铃的侧脸",
            "source_refs": [{"source_id": "SRC-001", "locator": "paragraph 6", "quote": ""}],
            "why_it_matters": "收束画面，留白余韵。",
            "adaptation_priority": "should_keep",
        },
    ],
    "canon_constraints": [
        {"constraint_id": "CANON-01", "statement": "阿澈是深蓝短发、浅蓝连衣裙的十六岁少女。", "severity": "hard", "source_refs": [{"source_id": "SRC-001", "locator": "paragraph 2", "quote": ""}]},
        {"constraint_id": "CANON-02", "statement": "阿澈全片只有一句台词：“……还在啊。”", "severity": "hard", "source_refs": [{"source_id": "SRC-001", "locator": "paragraph 5", "quote": "……还在啊。"}]},
        {"constraint_id": "CANON-03", "statement": "不出现完整的火车，只以画外汽笛暗示。", "severity": "soft", "source_refs": [{"source_id": "SRC-001", "locator": "paragraph 6", "quote": "一列看不见的火车驶过夏日的原野。"}]},
    ],
    "adaptation_risks": [
        {"risk": "原文大量内心回忆，若直白旁白化会破坏安静氛围。", "severity": "medium", "mitigation": "用风铃、车票等道具与动作承载情绪，不加旁白。"},
        {"risk": "时长极短（12 秒 3 个 cut），节奏过满会失去留白。", "severity": "medium", "mitigation": "每 cut 只保留一个主动作，镜头运动放缓。"},
    ],
    "open_questions": ["“妈妈”是否需要以照片或剪影形式出现在背景中？（默认不出场）"],
}

# --------------------------------------------------------------------------- #
# P2 — story bible & series plan content
# --------------------------------------------------------------------------- #

STORY_BIBLE = {
    "adaptation_policy": {
        "faithfulness": "balanced",
        "tone": "安静、温柔、怀旧；夏日空气感",
        "target_audience": "全年龄向短片观众",
        "must_keep": ["旧车站与风铃", "旧车票与“远方”", "唯一台词“还在啊”", "画外汽笛"],
        "may_change": ["内心回忆改为道具与动作外化", "增加镜头运动"],
        "forbidden": ["增加新角色", "让火车入画", "增加旁白或额外台词"],
        "adaptation_notes": "12 秒无旁白短片：以 3 个 cut 的有限动画呈现，保留原文的留白。",
    },
    "characters": [
        {
            "character_id": "CH-001",
            "name": "阿澈",
            "role": "protagonist",
            "identity_notes": "十六岁少女；深蓝齐耳短发、左眼下小泪痣；浅蓝连衣裙、白圆领、浅蓝缎带；白帆布鞋。",
            "personality_notes": "安静、念旧；情绪以眼神和微笑表达。",
            "speech_style": "轻声、简短。",
            "relationships": ["妈妈（回忆中提及，不出场）"],
            "arc": "平静回望 → 怔住 → 微笑释然。",
            "must_match_features": ["深蓝齐耳短发", "白色发夹", "浅蓝连衣裙", "左眼下泪痣"],
            "design_notes": "以可拆件的简洁正面/侧面造型为主，避免繁复花纹，方便有限动画。",
        }
    ],
    "world": {
        "setting_summary": "现代南方小镇的废弃旧车站，盛夏午后。",
        "rules": [],
        "locations": [
            {
                "location_id": "LOC-001",
                "name": "旧车站月台",
                "description": "木造屋檐、旧站牌、风铃、铁轨与夏日原野。",
                "time_variants": ["afternoon"],
                "visual_cues": ["木檐", "风铃", "站牌", "铁轨"],
                "evidence": [],
            }
        ],
        "glossary": ["风铃", "旧站牌", "旧车票", "汽笛"],
    },
    "themes": ["时间与记忆", "告别与成长", "日常中的温柔"],
    "motifs": ["风铃", "旧车票", "蝉鸣", "汽笛", "阳光"],
    "continuity_rules": [
        "全片保持盛夏午后光线方向：主光来自画面右上方。",
        "阿澈的发夹始终在画面左侧（角色左耳上方）。",
        "旧车票为褪色米黄色，印有“远方”二字与十年前日期。",
    ],
    "style_guide": {
        "art_style": "日式赛璐璐平涂 + 柔和夏日滤镜",
        "line_weight": "均匀细线，外轮廓略粗于内部线",
        "shading": "两段式硬阴影，暖黄高光",
        "color_mood": "天蓝 + 暖黄 + 木色，整体低饱和",
        "camera_language": "固定镜头与缓慢推近为主，少用手持",
        "reference_notes": "空气感、逆光、透明感",
    },
    "do_not_change": ["CANON-01", "CANON-02"],
}

SERIES_PLAN = {
    "total_episodes": 1,
    "arc_summary": "单集短片：回到 → 接住 → 释然。",
    "episodes": [
        {
            "episode_id": "ep01",
            "title": "风铃与旧车站",
            "logline": "少女回到废弃旧车站，接住一张十年前的车票。",
            "source_refs": ["SRC-001"],
            "target_duration_sec": 12.0,
            "beats": ["阿澈回到旧车站（全景缓推）", "风铃响、车票飘落（特写）", "接住车票、微笑回头（中景）"],
            "characters": ["CH-001"],
            "cliffhanger": "",
        }
    ],
}

# --------------------------------------------------------------------------- #
# P3 — screenplay content
# --------------------------------------------------------------------------- #

SCREENPLAY = {
    "title": "风铃与旧车站",
    "logline": "盛夏午后，少女阿澈回到废弃的旧车站，接住一张十年前的车票。",
    "est_duration_sec": 12.0,
    "scenes": [
        {
            "scene_id": "S01",
            "slug": "EXT. 旧车站月台 - 盛夏午后",
            "int_ext": "EXT",
            "location_id": "LOC-001",
            "time_of_day": "afternoon",
            "summary": "阿澈回到旧车站，接住被风吹落的旧车票，明白有些东西一直都在。",
            "source_refs": ["SRC-001#1", "SRC-001#2", "SRC-001#3"],
            "est_duration_sec": 12.0,
            "beats": [
                {"beat_id": "B01", "type": "action", "description": "盛夏午后，旧车站月台全景。阿澈站在站台一端，仰望屋檐下的风铃。蝉鸣。", "est_duration_sec": 4.0},
                {"beat_id": "B02", "type": "action", "description": "屋檐下的风铃特写被风吹动；阿澈的手从画右伸入。风铃“叮”的一声。", "est_duration_sec": 3.0},
                {"beat_id": "B03", "type": "action", "description": "阿澈接住飘落的旧车票，低头看清票面，怔了一下。", "est_duration_sec": 2.0},
                {"beat_id": "B04", "type": "dialogue", "character_id": "CH-001", "line": "……还在啊。", "emotion": "轻声、怀念", "est_duration_sec": 1.0},
                {"beat_id": "B05", "type": "action", "description": "阿澈把车票贴在胸口，回头望向镜头微笑；远处传来汽笛。", "est_duration_sec": 2.0},
            ],
        }
    ],
}

# --------------------------------------------------------------------------- #
# P4 — storyboard / cut list content
# --------------------------------------------------------------------------- #

STORYBOARD = {
    "title": "风铃与旧车站",
    "total_duration_frames": 288,
    "continuity_notes": [
        "主光方向：画面右上方；阿澈始终由画面左向右移动/回头。",
        "C001→C002 道具匹配：风铃位置一致。",
        "C002→C003 手部动作衔接：伸入 → 接住。",
    ],
    "cuts": [
        {
            "cut_id": "C001",
            "order": 1,
            "scene_id": "S01",
            "duration_frames": 96,
            "shot_size": "WS",
            "camera_angle": "eye_level",
            "camera_move": "TU",
            "camera_notes": "缓慢推近：zoom 1.00 → 1.10，匀速",
            "action": "盛夏午后的旧车站月台，阿澈站在站台一端，仰望屋檐下的风铃。蝉鸣。",
            "characters": [{"character_id": "CH-001", "expression": "平静", "action": "站立，仰望屋檐"}],
            "background_location_id": "LOC-001",
            "time_of_day": "afternoon",
            "props": ["旧站牌", "风铃"],
            "atmosphere": "夏日午后 · 安静 · 怀旧",
            "dialogue": [],
            "sfx": ["蝉鸣"],
            "sfx_cues": [
                {"name": "蝉鸣", "start_frame": 0, "end_frame": 96, "note": "持续、不抢戏，铺满整个镜头"},
            ],
            "bgm_cues": [
                {"cue_id": "M-01", "name": "旧站台的夏天", "mood": "安静、怀旧、轻柔", "start_frame": 0, "end_frame": 96, "intensity": "low", "note": "全片同一 cue 连续；从 fade in 起"},
            ],
            "transition_in": "fade_in",
            "transition_out": "cut",
            "layout_notes": "人物位于画面左 1/3，全身，留出右侧月台纵深；屋檐风铃在画面上方 1/4 处。",
            "performance_notes": "站姿放松，呼吸感；一拍三。",
        },
        {
            "cut_id": "C002",
            "order": 2,
            "scene_id": "S01",
            "duration_frames": 72,
            "shot_size": "CU",
            "camera_angle": "low",
            "camera_move": "LOCKED",
            "camera_notes": "固定镜头，轻微仰拍",
            "action": "屋檐下的风铃特写，被风吹得轻轻晃动；阿澈的手从画右伸入。",
            "characters": [{"character_id": "CH-001", "expression": "—", "action": "手从画右伸入"}],
            "background_location_id": "LOC-001",
            "time_of_day": "afternoon",
            "props": ["风铃"],
            "atmosphere": "夏日午后 · 静谧 · 微风",
            "dialogue": [],
            "sfx": ["风铃声"],
            "sfx_cues": [
                {"name": "微风", "start_frame": 0, "end_frame": 72, "note": "轻，持续"},
                {"name": "风铃", "start_frame": 18, "end_frame": 52, "note": "風鈴「叮」的一声，随摆动渐弱"},
            ],
            "bgm_cues": [
                {"cue_id": "M-01", "name": "旧站台的夏天", "mood": "安静、怀旧、轻柔", "start_frame": 0, "end_frame": 72, "intensity": "low", "note": "接续 C001 的 M-01"},
            ],
            "transition_in": "cut",
            "transition_out": "cut",
            "layout_notes": "风铃位于画面左上 1/3；手从右下入画，不露脸。",
            "performance_notes": "风铃摆动一拍二，手部动作一拍二。",
        },
        {
            "cut_id": "C003",
            "order": 3,
            "scene_id": "S01",
            "duration_frames": 120,
            "shot_size": "MS",
            "camera_angle": "eye_level",
            "camera_move": "PAN",
            "camera_notes": "轻微横摇跟随回头（x 从 +3% 画宽到 −3% 画宽）",
            "action": "阿澈接住飘落的旧车票，低头看了一眼，把车票贴在胸口，回头微笑。远处汽笛。",
            "characters": [{"character_id": "CH-001", "expression": "微笑", "action": "接住车票，低头，回头"}],
            "background_location_id": "LOC-001",
            "time_of_day": "afternoon",
            "props": ["旧车票"],
            "atmosphere": "夏日午后 · 温柔 · 释然",
            "dialogue": [{"character_id": "CH-001", "line": "……还在啊。", "emotion": "轻声、怀念", "timing_hint": "2.5s–4.0s"}],
            "sfx": ["远处汽笛", "微风"],
            "sfx_cues": [
                {"name": "微风", "start_frame": 0, "end_frame": 120, "note": "轻，持续"},
                {"name": "远处汽笛", "start_frame": 84, "end_frame": 112, "note": "画外、悠长，不出现火车"},
            ],
            "bgm_cues": [
                {"cue_id": "M-01", "name": "旧站台的夏天", "mood": "安静、怀旧、轻柔", "start_frame": 0, "end_frame": 120, "intensity": "medium", "note": "情绪略升，随 fade out 收束"},
            ],
            "transition_in": "cut",
            "transition_out": "fade_out",
            "layout_notes": "人物位于画面中右，半身（腰上）；车票位于画面中心偏下。",
            "performance_notes": "回头用一拍二；结尾定格 0.5s，淡出。",
        },
    ],
}

# --------------------------------------------------------------------------- #
# P5 — design content
# --------------------------------------------------------------------------- #

CHARACTER_DESIGN = {
    "CH-001": {
        "asset_id": "CH-001",
        "character_id": "CH-001",
        "name": "阿澈",
        "role": "protagonist",
        "proportions": {"height": "158cm", "head_body_ratio": "6.5 头身", "age": "16"},
        "features": [
            "深蓝色齐耳短发，左侧别一枚白色发夹",
            "左眼下方有一颗小泪痣",
            "浅蓝色连衣裙，白色圆领，腰间浅蓝缎带",
            "白色帆布鞋",
        ],
        "palette": [
            {"slot": "skin", "name": "肤色", "hex": "#F3D7C2", "usage": "皮肤"},
            {"slot": "hair", "name": "发色", "hex": "#2F4B7C", "usage": "头发"},
            {"slot": "eye", "name": "瞳色", "hex": "#35506E", "usage": "眼睛"},
            {"slot": "outfit_main", "name": "连衣裙", "hex": "#E9F1F8", "usage": "连衣裙主体"},
            {"slot": "outfit_secondary", "name": "领口/缎带", "hex": "#7FA9D4", "usage": "白圆领边与腰间缎带"},
            {"slot": "line", "name": "线色", "hex": "#1A1A1A", "usage": "主线条"},
        ],
        "line_color": "#1A1A1A",
        "consistency_anchors": [
            "深蓝色齐耳短发（发梢内扣）",
            "白色发夹固定在角色左耳上方",
            "浅蓝色连衣裙 + 白色圆领 + 浅蓝腰间缎带",
            "左眼下小泪痣",
        ],
        "avoid": ["长发", "双马尾", "红色系服装", "眼镜", "改变发色"],
        "prompt_positive": "16-year-old anime girl, dark blue chin-length bob hair, white hairpin on her left side, small mole under left eye, light blue sleeveless summer dress with white round collar and light blue waist ribbon, white canvas shoes, cel-shaded anime style, clean thin lineart, soft summer afternoon light",
        "prompt_negative": "long hair, twin tails, red dress, glasses, extra accessories, text, watermark, deformed hands",
    }
}

ART_BIBLE = {
    "style_guide": STORY_BIBLE["style_guide"],
    "color_script": [
        {
            "scene_id": "S01",
            "mood": "盛夏午后的温暖与怀旧",
            "palette": [
                {"slot": "sky_top", "name": "天空上部", "hex": "#7FB7E8"},
                {"slot": "sky_bottom", "name": "天空下部", "hex": "#E2F2FA"},
                {"slot": "ground", "name": "月台地面", "hex": "#B49A7A"},
                {"slot": "roof", "name": "屋檐", "hex": "#8A5A44"},
                {"slot": "wood", "name": "木柱", "hex": "#A97B5B"},
                {"slot": "accent", "name": "风铃/高光", "hex": "#F2E3B8"},
            ],
            "notes": "整体暖黄，阴影偏紫灰；天空保留清新蓝。",
        }
    ],
    "locations": [
        {
            "location_id": "LOC-001",
            "name": "旧车站月台",
            "description": "木造屋檐的旧车站月台：屋檐、木柱、旧站牌、铁轨与远方原野。",
            "time_of_day": "afternoon",
            "palette": [
                {"slot": "ground", "name": "月台", "hex": "#B49A7A"},
                {"slot": "roof", "name": "屋檐", "hex": "#8A5A44"},
                {"slot": "wood", "name": "木柱", "hex": "#A97B5B"},
            ],
            "reference_files": [],
            "notes": "视平线略高，留出右侧纵深感。",
        }
    ],
    "art_board_files": [],
    "notes": "亮度曲线：高光柔、对比度低；避免现代元素。",
}

# Named key poses per cut for the genga planner.
KEY_POSES = {
    "C001": [
        (0.0, "阿澈站在站台左端，仰望屋檐，站姿放松", "平静"),
        (1.3, "风吹动短发与裙摆，人物微微侧头", "平静"),
        (2.6, "右手轻抬至胸前，目光仍望向风铃", "期待"),
        (3.7, "轻微微笑，保持仰望", "微笑"),
    ],
    "C002": [
        (0.0, "风铃静止，屋檐木梁入画", "—"),
        (0.8, "风铃向右轻摆约 10°", "—"),
        (1.6, "阿澈的手从画右伸入画面", "—"),
        (2.4, "风铃回摆，手指将要触及", "—"),
    ],
    "C003": [
        (0.0, "阿澈接住飘落的车票，低头看向手心", "专注"),
        (1.2, "看清票面，微微怔住", "惊讶"),
        (2.3, "把车票贴向胸口，抬眼", "轻声"),
        (3.5, "回头看向镜头，微笑", "微笑"),
        (4.4, "风吹动裙摆与短发，定格", "微笑"),
    ],
}
