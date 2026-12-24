"""Offline mock provider.

* Ships one complete canned scenario (《风铃与旧车站》, see ``sakuga.demo``)
  used by ``sakuga demo`` and tests.
* Any other project gets generic placeholder structures derived from the
  payload, enough to walk the whole state machine.
* Images are placeholder drawings made with Pillow (``mock_art``).

No network access, no API keys, deterministic output.
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any

from . import mock_art
from .base import (
    ImageRequest,
    ImageResult,
    LLMRequest,
    LLMResult,
    Provider,
    VisionRequest,
    VisionResult,
)
from .. import demo


def _is_demo(payload: dict[str, Any]) -> bool:
    project = payload.get("project") or {}
    return (
        project.get("project_id") == demo.DEMO_PROJECT_ID
        or project.get("title") == demo.DEMO_TITLE
    )


def _first(items: list, default=None):
    return items[0] if items else default


class MockProvider(Provider):
    name = "mock"
    model = "mock-deterministic"

    # ------------------------------------------------------------------ #
    # LLM tasks
    # ------------------------------------------------------------------ #

    def llm_json(self, req: LLMRequest) -> LLMResult:
        handler = getattr(self, f"_task_{req.task}", None)
        if handler is None:
            raise ValueError(f"MockProvider has no handler for task {req.task!r}")
        data = handler(req.payload or {})
        return LLMResult(
            data=data,
            text="",
            provider=self.name,
            model=self.model,
            usage={"input_tokens": 0, "output_tokens": 0},
            cost_usd=0.0,
        )

    def _task_source_analysis(self, payload: dict[str, Any]) -> dict[str, Any]:
        if _is_demo(payload):
            return dict(demo.SOURCE_ANALYSIS)
        project = payload.get("project") or {}
        title = project.get("title", "未命名")
        logline = project.get("logline") or f"《{title}》——（mock 占位）一段关于相遇与改变的故事。"
        return {
            "sources_used": payload.get("source_ids", []),
            "logline": logline,
            "synopsis_short": f"（mock 占位）{logline}",
            "synopsis_long": f"（mock 占位，由真实 LLM provider 补全）\n\n{payload.get('sources_preview', '')[:400]}",
            "chapter_index": [],
            "characters": [
                {
                    "character_id": "CH-001",
                    "name": "主角",
                    "role": "protagonist",
                    "summary": "（mock 占位）主角，待真实模型补全。",
                    "appearance": "（mock 占位）待设定。",
                    "personality": "（mock 占位）",
                    "speech_style": "（mock 占位）",
                    "motivation": "",
                    "arc": "",
                    "relationships": [],
                    "iconic_lines": [],
                    "visual_cues": [],
                    "evidence": [],
                }
            ],
            "world": {
                "setting": "（mock 占位）待补全",
                "rules": [],
                "locations": [
                    {
                        "location_id": "LOC-001",
                        "name": "主场景",
                        "description": "（mock 占位）主场景，待真实模型补全。",
                        "time_variants": ["afternoon"],
                        "visual_cues": [],
                        "evidence": [],
                    }
                ],
                "terminology": [],
            },
            "themes": ["（mock）主题"],
            "motifs": [],
            "timeline": [],
            "iconic_scenes": [],
            "canon_constraints": [],
            "adaptation_risks": [],
            "open_questions": ["这是 mock provider 的占位输出；接入真实 LLM 后重新生成。"],
        }

    def _task_adaptation(self, payload: dict[str, Any]) -> dict[str, Any]:
        if _is_demo(payload):
            return {"story_bible": dict(demo.STORY_BIBLE), "series_plan": dict(demo.SERIES_PLAN)}
        project = payload.get("project") or {}
        sa = payload.get("source_analysis") or {}
        chars = sa.get("characters") or []
        world = sa.get("world") or {}
        runtime = float((project.get("format") or {}).get("target_runtime_sec", 60))
        story_bible = {
            "adaptation_policy": {
                "faithfulness": "balanced",
                "tone": "（mock）待补全",
                "target_audience": "（mock）全年龄",
                "must_keep": [],
                "may_change": [],
                "forbidden": [],
                "adaptation_notes": "mock 占位改编方针",
            },
            "characters": [
                {
                    "character_id": c.get("character_id", "CH-001"),
                    "name": c.get("name", "主角"),
                    "role": c.get("role", ""),
                    "identity_notes": c.get("appearance", ""),
                    "personality_notes": c.get("personality", ""),
                    "speech_style": c.get("speech_style", ""),
                    "relationships": c.get("relationships", []),
                    "arc": c.get("arc", ""),
                    "must_match_features": (c.get("visual_cues") or [])[:4],
                    "design_notes": "",
                }
                for c in chars
            ],
            "world": {
                "setting_summary": world.get("setting", ""),
                "rules": world.get("rules", []),
                "locations": world.get("locations", []),
                "glossary": world.get("terminology", []),
            },
            "themes": sa.get("themes", []),
            "motifs": sa.get("motifs", []),
            "continuity_rules": [],
            "style_guide": {
                "art_style": "（mock）赛璐璐平涂",
                "line_weight": "均匀细线",
                "shading": "两段式硬阴影",
                "color_mood": "低饱和暖色",
                "camera_language": "固定与缓推为主",
                "reference_notes": "",
            },
            "do_not_change": [c.get("constraint_id", "") for c in sa.get("canon_constraints", []) if c.get("severity") == "hard"],
        }
        series_plan = {
            "total_episodes": 1,
            "arc_summary": "（mock）起承转合",
            "episodes": [
                {
                    "episode_id": "ep01",
                    "title": project.get("title", "ep01"),
                    "logline": sa.get("logline", ""),
                    "source_refs": sa.get("sources_used", []),
                    "target_duration_sec": runtime,
                    "beats": ["开场", "发展", "转折", "收束"],
                    "characters": [c.get("character_id", "") for c in chars],
                    "cliffhanger": "",
                }
            ],
        }
        return {"story_bible": story_bible, "series_plan": series_plan}

    def _task_screenplay(self, payload: dict[str, Any]) -> dict[str, Any]:
        if _is_demo(payload):
            return dict(demo.SCREENPLAY)
        project = payload.get("project") or {}
        sa = payload.get("source_analysis") or {}
        chars = sa.get("characters") or []
        locs = (sa.get("world") or {}).get("locations") or []
        runtime = float((project.get("format") or {}).get("target_runtime_sec", 60))
        cid = chars[0].get("character_id", "CH-001") if chars else "CH-001"
        lid = locs[0].get("location_id", "LOC-001") if locs else "LOC-001"
        return {
            "title": project.get("title", ""),
            "logline": sa.get("logline", ""),
            "est_duration_sec": runtime,
            "scenes": [
                {
                    "scene_id": "S01",
                    "slug": "EXT. 主场景 - DAY",
                    "int_ext": "EXT",
                    "location_id": lid,
                    "time_of_day": "afternoon",
                    "summary": sa.get("synopsis_short", ""),
                    "source_refs": sa.get("sources_used", []),
                    "est_duration_sec": runtime,
                    "beats": [
                        {"beat_id": "B01", "type": "action", "description": sa.get("synopsis_short", "（mock）开场画面"), "est_duration_sec": runtime * 0.4},
                        {"beat_id": "B02", "type": "action", "description": "（mock）发展动作", "est_duration_sec": runtime * 0.4},
                        {"beat_id": "B03", "type": "dialogue", "character_id": cid, "line": "……", "emotion": "平静", "est_duration_sec": runtime * 0.2},
                    ],
                }
            ],
        }

    def _task_storyboard(self, payload: dict[str, Any]) -> dict[str, Any]:
        if _is_demo(payload):
            return dict(demo.STORYBOARD)
        project = payload.get("project") or {}
        screenplay = payload.get("screenplay") or {}
        fmt = project.get("format") or {}
        fps = int(fmt.get("fps", 24))
        runtime = float(fmt.get("target_runtime_sec", 60))
        total_frames = max(fps, int(round(runtime * fps)))
        n = max(1, min(4, int(round(runtime / 5)) or 1))
        base = total_frames // n
        durations = [base] * n
        durations[-1] += total_frames - sum(durations)
        scene = _first(screenplay.get("scenes") or [], {}) or {}
        chars = [b.get("character_id") for b in scene.get("beats", []) if b.get("character_id")]
        cid = chars[0] if chars else "CH-001"
        loc = scene.get("location_id") or "LOC-001"
        beats = scene.get("beats") or []
        shots = ["WS", "MS", "CU", "MS"]
        moves = ["TU", "LOCKED", "PAN", "LOCKED"]
        cuts = []
        for i in range(n):
            desc = beats[min(i, len(beats) - 1)].get("description", "（mock）画面动作") if beats else "（mock）画面动作"
            cuts.append(
                {
                    "cut_id": f"C{i + 1:03d}",
                    "order": i + 1,
                    "scene_id": scene.get("scene_id", "S01"),
                    "duration_frames": durations[i],
                    "shot_size": shots[i % len(shots)],
                    "camera_angle": "eye_level",
                    "camera_move": moves[i % len(moves)],
                    "camera_notes": "mock camera",
                    "action": desc,
                    "characters": [{"character_id": cid, "expression": "平静", "action": "按分镜动作"}],
                    "background_location_id": loc,
                    "time_of_day": scene.get("time_of_day", "afternoon"),
                    "props": [],
                    "atmosphere": "（mock）待补全",
                    "dialogue": [],
                    "sfx": [],
                    "transition_in": "fade_in" if i == 0 else "cut",
                    "transition_out": "fade_out" if i == n - 1 else "cut",
                    "layout_notes": "",
                    "performance_notes": "",
                }
            )
        return {
            "title": project.get("title", ""),
            "total_duration_frames": total_frames,
            "cuts": cuts,
            "continuity_notes": ["mock storyboard：待真实 LLM 补全"],
        }

    def _task_character_design(self, payload: dict[str, Any]) -> dict[str, Any]:
        char = payload.get("character") or {}
        cid = char.get("character_id", "CH-001")
        if _is_demo(payload) and cid in demo.CHARACTER_DESIGN:
            return dict(demo.CHARACTER_DESIGN[cid])
        name = char.get("name", "角色")
        features = list(char.get("must_match_features") or []) or ["（mock）标志性发型", "（mock）标志性服装"]
        return {
            "asset_id": cid,
            "character_id": cid,
            "name": name,
            "role": char.get("role", ""),
            "proportions": {"height": "（mock）待定", "head_body_ratio": "6.5 头身"},
            "features": features,
            "palette": [
                {"slot": "skin", "name": "肤色", "hex": "#F3D7C2", "usage": "皮肤"},
                {"slot": "hair", "name": "发色", "hex": "#33475B", "usage": "头发"},
                {"slot": "eye", "name": "瞳色", "hex": "#2D3E50", "usage": "眼睛"},
                {"slot": "outfit_main", "name": "主服装", "hex": "#DDE6F0", "usage": "服装主体"},
                {"slot": "outfit_secondary", "name": "辅色", "hex": "#8FA8C4", "usage": "服装点缀"},
                {"slot": "line", "name": "线色", "hex": "#1A1A1A", "usage": "线条"},
            ],
            "line_color": "#1A1A1A",
            "consistency_anchors": features,
            "avoid": ["与上述特征冲突的设计"],
            "prompt_positive": f"anime character design sheet of {name}, cel shaded, clean lineart, consistent design",
            "prompt_negative": "text, watermark, deformed hands, inconsistent outfit",
        }

    def _task_art_bible(self, payload: dict[str, Any]) -> dict[str, Any]:
        if _is_demo(payload):
            return dict(demo.ART_BIBLE)
        story_bible = payload.get("story_bible") or {}
        world = story_bible.get("world") or {}
        locs = world.get("locations") or []
        style = story_bible.get("style_guide") or {}
        default_palette = [
            {"slot": "sky_top", "name": "天空", "hex": "#7FB7E8"},
            {"slot": "ground", "name": "地面", "hex": "#B49A7A"},
            {"slot": "roof", "name": "屋檐", "hex": "#8A5A44"},
            {"slot": "wood", "name": "木柱", "hex": "#A97B5B"},
            {"slot": "accent", "name": "点缀", "hex": "#F2E3B8"},
        ]
        locations = [
            {
                "location_id": loc.get("location_id", f"LOC-{i + 1:03d}"),
                "name": loc.get("name", "场景"),
                "description": loc.get("description", ""),
                "time_of_day": _first(loc.get("time_variants") or [], "afternoon"),
                "palette": default_palette,
                "reference_files": [],
                "notes": "mock 美术设定占位",
            }
            for i, loc in enumerate(locs)
        ] or [
            {
                "location_id": "LOC-001",
                "name": "主场景",
                "description": "mock 场景",
                "time_of_day": "afternoon",
                "palette": default_palette,
                "reference_files": [],
                "notes": "",
            }
        ]
        return {
            "style_guide": style,
            "color_script": [
                {
                    "scene_id": "S01",
                    "mood": "mock 色彩脚本",
                    "palette": default_palette,
                    "notes": "",
                }
            ],
            "locations": locations,
            "art_board_files": [],
            "notes": "mock 美术设定占位",
        }

    def _task_layout(self, payload: dict[str, Any]) -> dict[str, Any]:
        cut = payload.get("cut") or {}
        chars = cut.get("characters") or []
        shot = cut.get("shot_size", "MS")
        height_by_shot = {"WS": 0.42, "EWS": 0.34, "MS": 0.52, "MCU": 0.64, "CU": 0.72, "ECU": 0.8, "MLS": 0.46}
        hr = height_by_shot.get(shot, 0.5)
        subjects = []
        render_subjects = []
        n = max(1, len(chars))
        notes = str(cut.get("layout_notes") or "")
        for i, c in enumerate(chars):
            if n == 1:
                if "左" in notes and "右" not in notes:
                    x = 0.36
                elif "右" in notes and "左" not in notes:
                    x = 0.62
                elif "右" in notes and "左" in notes:
                    x = 0.4 + 0.1 * i
                elif cut.get("camera_move") == "PAN":
                    x = 0.46
                else:
                    x = 0.5
            else:
                x = 0.3 + 0.4 * i
            subjects.append(
                {
                    "character_id": c.get("character_id", "CH-001"),
                    "position": f"画面水平 {x:.0%} 处",
                    "scale": f"{'全身' if shot in ('WS', 'EWS', 'MLS') else '半身'}（占画高 {hr:.0%}）",
                    "facing": "面向画右" if cut.get("order", 1) % 2 == 0 else "面向画左/仰望",
                    "pose_note": c.get("action", ""),
                }
            )
            render_subjects.append({"character_id": c.get("character_id", "CH-001"), "x": x, "y": 0.42, "height_ratio": hr})
        if not subjects:
            subjects.append({"character_id": "", "position": "无人画面（空镜）", "scale": "", "facing": "", "pose_note": ""})
        return {
            "camera": {
                "frame": "16:9",
                "horizon": "0.50",
                "perspective": "one-point",
                "move": cut.get("camera_move", "LOCKED"),
            },
            "subjects": subjects,
            "background_notes": cut.get("layout_notes", ""),
            "prompt": (
                f"anime layout drawing, cut {cut.get('cut_id')}, {shot} shot, "
                f"{cut.get('camera_angle', 'eye_level')} angle, camera {cut.get('camera_move', 'LOCKED')}, "
                f"{cut.get('action', '')}, clean blue-pencil layout, include character placement, perspective and background guides"
            ),
            "render_subjects": render_subjects,
        }

    def _task_genga(self, payload: dict[str, Any]) -> dict[str, Any]:
        project = payload.get("project") or {}
        cut = payload.get("cut") or {}
        cut_id = cut.get("cut_id", "C001")
        fps = int((project.get("format") or {}).get("fps", 24))
        dur = int(cut.get("duration_frames", 48))
        dur_sec = dur / fps
        notes = cut.get("performance_notes", "") or ""
        if any(k in notes for k in ("3 コマ", "3コマ", "一拍三")):
            cadence = 3
        elif any(k in notes for k in ("2 コマ", "2コマ", "一拍二")):
            cadence = 2
        else:
            tier = (project.get("format") or {}).get("animation_tier", "limited")
            cadence = 3 if tier == "limited" else 2

        if _is_demo(payload) and cut_id in demo.KEY_POSES:
            key_poses = [
                {"at_sec": t, "pose": pose, "expression": expr, "notes": ""}
                for (t, pose, expr) in demo.KEY_POSES[cut_id]
            ]
        else:
            n = max(2, min(5, int(round(dur_sec)) or 2))
            span = max(0.0, dur_sec * 0.85)
            key_poses = []
            for i in range(n):
                t = round(span * i / (n - 1), 2) if n > 1 else 0.0
                key_poses.append(
                    {
                        "at_sec": t,
                        "pose": f"（mock）{cut.get('action', '动作')[:18]} · 关键姿态 {i + 1}",
                        "expression": (_first(cut.get("characters") or [], {}) or {}).get("expression", ""),
                        "notes": "",
                    }
                )
        return {
            "cadence": cadence,
            "key_poses": key_poses,
            "prompt": (
                f"anime key animation drawing (genga), cut {cut_id}, clean black lineart on white, "
                f"follow the approved layout, character on model, pose: {cut.get('action', '')}"
            ),
        }

    # ------------------------------------------------------------------ #
    # Images
    # ------------------------------------------------------------------ #

    def generate_image(self, req: ImageRequest) -> ImageResult:
        out = Path(req.out_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        meta = dict(req.meta or {})
        meta.setdefault("label", req.label)
        w, h = int(req.width), int(req.height)
        kind = req.kind
        if kind == "layout":
            mock_art.draw_layout(out, w, h, meta)
        elif kind == "genga":
            mock_art.draw_genga(out, w, h, meta)
        elif kind == "douga":
            mock_art.draw_douga(out, w, h, meta)
        elif kind == "finish":
            mock_art.draw_finish_layered(out, w, h, meta)
        elif kind == "background":
            mock_art.draw_background_layer(out, w, h, meta)
        elif kind == "character_sheet":
            mock_art.draw_character_sheet(out, w, h, meta)
        elif kind == "art_board":
            mock_art.draw_art_board(out, w, h, meta)
        elif kind == "character_pose":
            mock_art.draw_character_pose(out, w, h, meta)
        else:
            raise ValueError(f"MockProvider: unknown image kind {kind!r}")
        return ImageResult(
            files=[out],
            provider=self.name,
            model="mock-pillow",
            usage={"images": 1},
            cost_usd=0.0,
            note="placeholder drawing",
        )

    # ------------------------------------------------------------------ #
    # Vision
    # ------------------------------------------------------------------ #

    def inspect(self, req: VisionRequest) -> VisionResult:
        checks = req.payload.get("checks") or ["basic"]
        data = {
            "passed": True,
            "checks": [
                {"name": c, "passed": True, "detail": "mock provider：离线占位检查（未真正看图）"}
                for c in checks
            ],
        }
        return VisionResult(
            data=data,
            provider=self.name,
            model="mock-vision",
            usage={"images": len(req.images)},
            cost_usd=0.0,
        )
