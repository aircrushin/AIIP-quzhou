from __future__ import annotations

import re
import urllib.parse
from pathlib import Path
from typing import Any

from quzhou_ip.config_loader import PROJECT_ROOT, load_action_library, load_broll_library, load_persona

FINALS_SCRIPT_REL = Path("docs/finals/quyouli_60s.md")
FINALS_SRT_REL = Path("docs/finals/quyouli_60s.srt")

_CHINESE_NUMS = {"一": 1, "二": 2, "三": 3, "四": 4, "五": 5}

_SHOT_SCENE_MAP: dict[str, str] = {
    "01": "shuitingmen_gate",
    "02": "lanke_mountain",
    "03": "shuitingmen_gate",
    "04": "shuitingmen_gate",
    "05": "quzhou_kaobing",
    "06": "quzhou_kaobing",
    "07": "quzhou_kaobing",
    "08": "quzhou_kaobing",
    "09": "lanke_mountain",
    "10": "shuitingmen_lanterns",
    "11": "quzhou_kaobing",
    "12": "quzhou_kaobing",
    "13": "quzhou_kaobing",
    "14": "shuitingmen_lanterns",
    "15": "lanke_mountain",
    "16": "lanke_mountain",
    "17": "shuitingmen_lanterns",
}

_SHOT_ACTION_MAP: dict[str, str] = {
    "01": "action_idle",
    "02": "action_zuoyi",
    "03": "action_idle",
    "04": "action_idle",
    "05": "action_idle",
    "06": "action_recommend",
    "07": "action_explain",
    "08": "action_recommend",
    "09": "action_explain",
    "10": "action_idle",
    "11": "action_idle",
    "12": "action_recommend",
    "13": "action_explain",
    "14": "action_explain",
    "15": "action_recommend",
    "16": "action_idle",
    "17": "action_zuoyi",
}

_KEY_MOMENTS: dict[str, str] = {
    "02": "作揖自报家门",
    "04": "急停转折 · 问辣",
    "07": "双倍辣反差萌",
    "09": "赠子留盘 · 一子定约",
    "10": "同机位匹配硬切 · 一年后",
    "12": "先听后见 · 抢答点单",
    "14": "等了一年 · 亮出黑子",
    "15": "还好，没到一千年 · 这一手，你先",
    "16": "56.00 秒 · 全片唯一落子",
    "17": "定版留白 · 南孔圣地",
}

_DEFAULT_ON_CAMERA_SHOTS = {"02", "04", "07", "12", "13", "15", "17"}

_PALETTE_USAGE: dict[str, str] = {
    "primary": "宋韵青瓷立领轻衫主色 · 沉静儒雅",
    "accent": "有礼朱砂印章点缀 · 鲜辣烟火气",
    "gold": "袖口古城云纹与烂柯金线 · 历史温润感",
    "paper": "宣纸底色与留白呼吸 · 东方书卷气",
}


def _safe_rel_url(path: Path, root: Path) -> str:
    rel = path.resolve().relative_to(root.resolve()).as_posix()
    return "/files/" + urllib.parse.quote(rel, safe="/")


def _strip_markdown(text: str) -> str:
    cleaned = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    cleaned = re.sub(r"\*\*([^*]+)\*\*", r"\1", cleaned)
    return re.sub(r"\s+", " ", cleaned).strip()


def _srt_tc_to_sec(tc: str) -> float:
    match = re.match(r"^(\d{2}):(\d{2}):(\d{2})[,.](\d{3})$", tc.strip())
    if not match:
        return 0.0
    h, m, s, ms = (int(part) for part in match.groups())
    return round(h * 3600 + m * 60 + s + ms / 1000.0, 3)


def parse_srt(srt_text: str) -> list[dict[str, Any]]:
    """Parse an SRT subtitle string into structured timestamped entries."""
    normalized = srt_text.replace("\r\n", "\n").replace("\r", "\n").strip()
    if not normalized:
        return []
    blocks = re.split(r"\n\s*\n", normalized)
    entries: list[dict[str, Any]] = []
    for block in blocks:
        lines = [line.strip() for line in block.split("\n") if line.strip()]
        if len(lines) < 3:
            continue
        try:
            index = int(lines[0])
        except ValueError:
            continue
        tc_match = re.match(
            r"^(\d{2}:\d{2}:\d{2}[,.]\d{3})\s*-->\s*(\d{2}:\d{2}:\d{2}[,.]\d{3})",
            lines[1],
        )
        if not tc_match:
            continue
        start_tc, end_tc = tc_match.group(1), tc_match.group(2)
        start_sec = _srt_tc_to_sec(start_tc)
        end_sec = _srt_tc_to_sec(end_tc)
        text = " ".join(lines[2:]).strip()
        entries.append(
            {
                "index": index,
                "start_sec": start_sec,
                "end_sec": end_sec,
                "duration_sec": round(max(0.0, end_sec - start_sec), 3),
                "start_tc": start_tc,
                "end_tc": end_tc,
                "text": text,
            }
        )
    return entries


def parse_dialogue_lines(dialogue: str) -> list[dict[str, str]]:
    """Extract structured speaker lines from a storyboard dialogue cell."""
    raw = dialogue.strip()
    if not raw or raw in {"无", "无。", "-", "—"}:
        return []

    segments = re.split(r"(?=[客礼](?:（[^）]*）)?[：:])", raw)
    parsed: list[dict[str, str]] = []
    for seg in segments:
        seg = seg.strip()
        if not seg:
            continue
        header = re.match(r"^([客礼])(?:（([^）]*)）)?[：:](.*)$", seg)
        if not header:
            quotes = re.findall(r"「([^」]+)」", seg)
            for quote in quotes:
                parsed.append({"speaker": "旁白", "stage_note": "", "text": quote.strip()})
            continue
        speaker = header.group(1)
        initial_note = (header.group(2) or "").strip()
        body = header.group(3).strip()
        tokens = re.findall(r"(?:（([^）]*)）)?「([^」]+)」", body)
        if tokens:
            for idx, (inline_note, quote) in enumerate(tokens):
                note = (inline_note or (initial_note if idx == 0 else "")).strip()
                parsed.append({"speaker": speaker, "stage_note": note, "text": quote.strip()})
        elif body:
            parsed.append({"speaker": speaker, "stage_note": initial_note, "text": body})
    return parsed


def _parse_time_range(raw: str) -> tuple[float, float]:
    match = re.search(r"(\d+(?:\.\d+)?)\s*[–—-]\s*(\d+(?:\.\d+)?)", raw)
    if not match:
        return 0.0, 0.0
    return round(float(match.group(1)), 2), round(float(match.group(2)), 2)


def _extract_framing(visual_raw: str) -> tuple[str, str]:
    bold = re.match(r"^\*\*([^*]+)\*\*\s*(.*)$", visual_raw.strip())
    if bold:
        framing = bold.group(1).strip().rstrip("。.")
        rest = _strip_markdown(bold.group(2))
        full = f"{framing}。{rest}" if rest else framing
        return framing, full
    cleaned = _strip_markdown(visual_raw)
    return "", cleaned


def _resolve_asset_urls(root: Path) -> dict[str, Any]:
    portrait = root / "assets" / "avatar" / "quyouli_real.png"
    showcase = root / "output" / "award_showcase" / "quyouli_award_showcase_60s.mp4"
    action_urls: dict[str, str] = {}
    for item in load_action_library(root=root):
        aid = str(item.get("id") or "").strip()
        rel = str(item.get("path") or "").strip()
        if aid and rel and (root / rel).exists():
            action_urls[aid] = _safe_rel_url(root / rel, root)
    scene_urls: dict[str, str] = {}
    for item in load_broll_library(root=root):
        sid = str(item.get("id") or "").strip()
        rel = str(item.get("media") or "").strip()
        if sid and rel and (root / rel).exists():
            scene_urls[sid] = _safe_rel_url(root / rel, root)
    return {
        "portrait_url": _safe_rel_url(portrait, root) if portrait.exists() else "",
        "showcase_video_url": _safe_rel_url(showcase, root) if showcase.exists() else "",
        "action_urls": action_urls,
        "scene_urls": scene_urls,
    }


def parse_finals_markdown(
    md_text: str,
    srt_entries: list[dict[str, Any]] | None = None,
    root: Path | None = None,
) -> dict[str, Any]:
    """Parse docs/finals/quyouli_60s.md (and optional SRT entries) into structured showcase data."""
    resolved_root = root or PROJECT_ROOT
    lines = md_text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    subtitles = list(srt_entries or [])
    assets = _resolve_asset_urls(resolved_root)

    title = "《这一手，你先》"
    subtitle = "衢有礼 · 决赛主片分镜"
    raw_spec = ""
    characters = ""
    logline = ""
    director_note = ""
    reading_note = ""
    recording_note = ""
    acts: list[dict[str, Any]] = []
    shots: list[dict[str, Any]] = []
    production_notes: list[dict[str, Any]] = []

    current_act: dict[str, Any] | None = None
    in_production_section = False
    on_camera_shots: set[str] = set()

    for raw_line in lines:
        line = raw_line.strip()
        if not line:
            continue

        if line.startswith("# "):
            heading = line[2:].strip()
            if "｜" in heading:
                left, right = heading.split("｜", 1)
                title = left.strip()
                subtitle = right.strip()
            else:
                title = heading
            continue

        if line.startswith("**") and "秒" in line and "镜" in line and not raw_spec:
            raw_spec = _strip_markdown(line)
            continue

        if line.startswith("**人物**"):  # **人物**：...
            characters = _strip_markdown(re.sub(r"^\*\*人物\*\*[：:]?\s*", "", line))
            continue

        if line.startswith("> ") and not logline:
            logline = _strip_markdown(line[2:])
            continue

        if line.startswith("**读表**"):  # **读表**：...
            reading_note = _strip_markdown(re.sub(r"^\*\*读表\*\*[：:]?\s*", "", line))
            continue

        if line.startswith("**录音提示**"):  # **录音提示**：...
            recording_note = _strip_markdown(re.sub(r"^\*\*录音提示\*\*[：:]?\s*", "", line))
            continue

        if line.startswith("## "):
            section = line[3:].strip()
            if "现场拍摄" in section:
                in_production_section = True
                current_act = None
                continue
            in_production_section = False
            act_match = re.match(
                r"^第([一二三四五\d]+)幕\s*[｜|]\s*(.+?)\s*[·•]\s*(\d+(?:\.\d+)?\s*[—–-]\s*\d+(?:\.\d+)?)$",
                section,
            )
            if act_match:
                num_token = act_match.group(1)
                act_num = _CHINESE_NUMS.get(num_token, int(num_token) if num_token.isdigit() else len(acts) + 1)
                short_title = act_match.group(2).strip()
                start_sec, end_sec = _parse_time_range(act_match.group(3))
                current_act = {
                    "act_number": act_num,
                    "id": f"act_{act_num}",
                    "title": f"第{num_token}幕｜{short_title}",
                    "short_title": short_title,
                    "start_sec": start_sec,
                    "end_sec": end_sec,
                    "duration_sec": round(max(0.0, end_sec - start_sec), 2),
                    "time_range": f"{start_sec:05.2f}–{end_sec:05.2f}",
                    "shot_numbers": [],
                }
                acts.append(current_act)
            continue

        if not acts and not in_production_section and not line.startswith("|") and logline and not director_note:
            director_note = _strip_markdown(line)
            continue

        if in_production_section and line.startswith("- "):
            bullet = line[2:].strip()
            note_match = re.match(r"^\*\*([^*]+)\*\*(?:（([^）]+)）)?[：:]?\s*(.*)$", bullet)
            if note_match:
                note_title = note_match.group(1).strip()
                refs_raw = note_match.group(2) or ""
                shot_refs = re.findall(r"\d{2}", refs_raw)
                detail = _strip_markdown(note_match.group(3))
                if "小礼出镜" in note_title:
                    on_camera_shots.update(shot_refs)
                production_notes.append(
                    {
                        "title": note_title,
                        "shot_refs": shot_refs,
                        "detail": detail,
                    }
                )
            else:
                production_notes.append(
                    {
                        "title": "拍摄备注",
                        "shot_refs": [],
                        "detail": _strip_markdown(bullet),
                    }
                )
            continue

        if current_act is not None and line.startswith("|") and line.endswith("|"):
            cells = [cell.strip() for cell in line.strip("|").split("|")]
            if len(cells) < 5:
                continue
            if cells[0] == "镜号" or set(cells[0]) <= {"-", ":", " "}:
                continue
            shot_no = cells[0].zfill(2) if cells[0].isdigit() else cells[0]
            start_sec, end_sec = _parse_time_range(cells[1])
            framing, visual = _extract_framing(cells[2])
            dialogue_raw = cells[3].strip()
            parsed_lines = parse_dialogue_lines(dialogue_raw)
            speakers = list(dict.fromkeys(item["speaker"] for item in parsed_lines))
            audio_and_cut = _strip_markdown(cells[4])
            matched_subs = [
                sub
                for sub in subtitles
                if start_sec - 0.15 <= (sub["start_sec"] + sub["end_sec"]) / 2.0 <= end_sec + 0.15
            ]
            scene_id = _SHOT_SCENE_MAP.get(shot_no, "shuitingmen_gate")
            action_id = _SHOT_ACTION_MAP.get(shot_no, "action_idle")
            current_act["shot_numbers"].append(shot_no)
            shots.append(
                {
                    "number": shot_no,
                    "index": len(shots) + 1,
                    "act_number": current_act["act_number"],
                    "act_id": current_act["id"],
                    "act_title": current_act["title"],
                    "start_sec": start_sec,
                    "end_sec": end_sec,
                    "duration_sec": round(max(0.0, end_sec - start_sec), 2),
                    "time_range": f"{start_sec:05.2f}–{end_sec:05.2f}",
                    "framing": framing,
                    "visual": visual,
                    "dialogue": dialogue_raw,
                    "lines": parsed_lines,
                    "speakers": speakers,
                    "audio_and_cut": audio_and_cut,
                    "subtitles": matched_subs,
                    "recommended_action": action_id,
                    "recommended_scene": scene_id,
                    "scene_url": assets["scene_urls"].get(scene_id, ""),
                    "action_url": assets["action_urls"].get(action_id, ""),
                    "on_camera_quyouli": False,
                    "key_moment": _KEY_MOMENTS.get(shot_no, ""),
                }
            )

    active_on_camera = on_camera_shots or _DEFAULT_ON_CAMERA_SHOTS
    for shot in shots:
        shot["on_camera_quyouli"] = shot["number"] in active_on_camera

    dur_match = re.search(r"(\d+(?:\.\d+)?)\s*秒", raw_spec)
    fps_match = re.search(r"(\d+)\s*fps", raw_spec, flags=re.IGNORECASE)
    ratio_match = re.search(r"(\d+:\d+)", raw_spec)
    res_match = re.search(r"(\d{3,4}\s*[×xX]\s*\d{3,4})", raw_spec)

    duration_sec = float(dur_match.group(1)) if dur_match else (shots[-1]["end_sec"] if shots else 60.0)
    fps = int(fps_match.group(1)) if fps_match else 25
    aspect_ratio = ratio_match.group(1) if ratio_match else "16:9"
    resolution = res_match.group(1) if res_match else "1920 × 1080"

    return {
        "title": title,
        "subtitle": subtitle,
        "specs": {
            "duration_sec": duration_sec,
            "shot_count": len(shots),
            "act_count": len(acts),
            "subtitle_count": len(subtitles),
            "aspect_ratio": aspect_ratio,
            "resolution": resolution,
            "fps": fps,
            "raw_spec": raw_spec,
        },
        "characters": characters,
        "logline": logline,
        "director_note": director_note,
        "reading_note": reading_note,
        "recording_note": recording_note,
        "acts": acts,
        "shots": shots,
        "production_notes": production_notes,
        "subtitles": subtitles,
        "assets": assets,
        "source_files": {
            "script": FINALS_SCRIPT_REL.as_posix(),
            "subtitles": FINALS_SRT_REL.as_posix(),
        },
    }


def load_finals_showcase(root: Path | None = None) -> dict[str, Any]:
    """Load and parse the QuYouli 60s finals film storyboard & SRT subtitles."""
    resolved_root = root or PROJECT_ROOT
    script_path = resolved_root / FINALS_SCRIPT_REL
    srt_path = resolved_root / FINALS_SRT_REL
    srt_entries = parse_srt(srt_path.read_text(encoding="utf-8")) if srt_path.exists() else []
    if not script_path.exists():
        return parse_finals_markdown("", srt_entries=srt_entries, root=resolved_root)
    md_text = script_path.read_text(encoding="utf-8")
    return parse_finals_markdown(md_text, srt_entries=srt_entries, root=resolved_root)


def load_rich_persona(root: Path | None = None) -> dict[str, Any]:
    """Load the complete QuYouli IP persona profile from config/ip_persona.yaml."""
    resolved_root = root or PROJECT_ROOT
    raw = load_persona(root=resolved_root)
    appearance = raw.get("appearance") or {}
    palette_raw = appearance.get("palette") or {}
    voice = raw.get("voice") or {}
    clone_plan = voice.get("clone_voice_plan") or {}
    personality = raw.get("personality") or {}
    catchphrases = personality.get("catchphrases") or {}
    avatar_spec = appearance.get("avatar_video_spec") or {}

    palette = [
        {
            "key": key,
            "name": str(palette_raw.get(f"{key}_name") or "").strip(),
            "hex": str(palette_raw.get(f"{key}_hex") or "").strip(),
            "usage": _PALETTE_USAGE[key],
        }
        for key in ("primary", "accent", "gold", "paper")
        if palette_raw.get(f"{key}_hex")
    ]

    portrait = resolved_root / "assets" / "avatar" / "quyouli_real.png"
    illustrated = resolved_root / "assets" / "avatar" / "quyouli_portrait.png"

    return {
        "ip_id": str(raw.get("ip_id") or "quzhou-nan-kong-quliyou"),
        "brand_slogan": str(raw.get("brand_slogan") or "南孔圣地·衢州有礼"),
        "name": str(raw.get("name") or "衢有礼"),
        "english_name": str(raw.get("english_name") or "QuYouli"),
        "nickname": str(raw.get("nickname") or "小礼 / 有礼官"),
        "role": str(raw.get("role") or "衢州文旅 AI 数字人首席礼遇官"),
        "positioning": str(raw.get("positioning") or "").strip(),
        "portrait_url": _safe_rel_url(portrait, resolved_root) if portrait.exists() else "",
        "illustrated_portrait_url": _safe_rel_url(illustrated, resolved_root) if illustrated.exists() else "",
        "appearance": {
            "style": str(appearance.get("style") or "").strip(),
            "palette": palette,
            "signature_elements": [str(item).strip() for item in (appearance.get("signature_elements") or []) if str(item).strip()],
            "avatar_video_spec": {
                "target_resolution": str(avatar_spec.get("target_resolution") or "").strip(),
                "base_footage_requirement": str(avatar_spec.get("base_footage_requirement") or "").strip(),
                "image_prompt_cn": str(avatar_spec.get("image_prompt_cn") or "").strip(),
            },
        },
        "voice": {
            "style": str(voice.get("style") or "").strip(),
            "default_provider": str(voice.get("default_provider") or "").strip(),
            "edge_tts_voice": str(voice.get("edge_tts_voice") or "").strip(),
            "edge_tts_rate": str(voice.get("edge_tts_rate") or "").strip(),
            "edge_tts_pitch": str(voice.get("edge_tts_pitch") or "").strip(),
            "sample_script": str(clone_plan.get("sample_script") or "").strip(),
            "recommended_engines": [
                str(item).strip() for item in (clone_plan.get("recommended_engines") or []) if str(item).strip()
            ],
        },
        "personality": {
            "traits": [str(item).strip() for item in (personality.get("traits") or []) if str(item).strip()],
            "catchphrases": {
                "opening": [str(item).strip() for item in (catchphrases.get("opening") or []) if str(item).strip()],
                "closing": [str(item).strip() for item in (catchphrases.get("closing") or []) if str(item).strip()],
            },
        },
        "compliance_guardrails": [
            str(item).strip() for item in (raw.get("compliance_guardrails") or []) if str(item).strip()
        ],
        "ip_matrix": [
            {"name": "南孔爷爷", "role": "厚重儒风 · 城市文化图腾", "current": False},
            {"name": "快乐小鹿", "role": "萌趣吉祥 · 亲和文旅吉祥物", "current": False},
            {"name": str(raw.get("name") or "衢有礼"), "role": "24 岁新中式青年数字礼遇官 · 口播 / 种草 / 导览", "current": True},
        ],
    }


load_ip_profile = load_rich_persona
