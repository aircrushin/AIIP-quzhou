"""Read-only asset catalog, storyboard data model, and path resolution (no render/AI engines)."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from quzhou_ip.config_loader import (
    PROJECT_ROOT,
    load_action_library,
    load_broll_library,
    load_persona,
    load_runtime,
)


class ShotEdit(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    text: str = Field(min_length=1, max_length=60)
    action: str
    scene: str


@dataclass
class ActionClipSpec:
    action_id: str
    label: str
    role: str
    path: Path
    duration_sec: float
    keywords: list[str] = field(default_factory=list)


def resolve_action_clips(
    raw_actions: list[dict[str, Any]],
    root: Path = PROJECT_ROOT,
) -> dict[str, ActionClipSpec]:
    clips: dict[str, ActionClipSpec] = {}
    for item in raw_actions:
        action_id = str(item.get("id", "")).strip()
        raw_path = str(item.get("path", "")).strip()
        if not action_id or not raw_path:
            continue
        path = Path(raw_path)
        resolved = path if path.is_absolute() else (root / path)
        if not resolved.exists():
            continue
        duration = float(item.get("duration_sec", 5.16))
        keywords = [str(kw).strip() for kw in (item.get("keywords") or []) if str(kw).strip()]
        clips[action_id] = ActionClipSpec(
            action_id=action_id,
            label=str(item.get("label", action_id)),
            role=str(item.get("role", "explain")),
            path=resolved,
            duration_sec=duration,
            keywords=keywords,
        )
    return clips


def library(root: Path) -> dict[str, Any]:
    persona = load_persona(root)
    actions = []
    for action in load_action_library(root=root):
        video_path = Path(action['path'])
        if not (root / video_path).is_file():
            continue
        item = {
            'id': action['id'],
            'label': action['label'],
            'url': '/files/' + action['path'],
            'keywords': action['keywords'],
        }
        poster_path = video_path.with_name(f"{video_path.stem}_poster.jpg")
        if (root / poster_path).is_file():
            item['poster'] = '/files/' + poster_path.as_posix()
        actions.append(item)
    return {
        'signature': persona['appearance']['signature_elements'],
        'traits': persona['personality']['traits'],
        'voice_style': persona['voice']['style'],
        'voices': [{'id': key, 'url': f'/files/assets/avatar/voice_auditions/audition_{key}.mp3'}
                   for key in load_runtime(root)['tts']['minimax_speech']['voice_presets']
                   if (root / f'assets/avatar/voice_auditions/audition_{key}.mp3').is_file()],
        'actions': actions,
        'scenes': [{'id': s['id'], 'label': s['title'], 'url': '/files/' + s['media'],
                    'keywords': s.get('keywords', []), 'description': s['subtitle'],
                    'category': s.get('category', ''), 'region': s.get('region', ''),
                    'badge': s.get('badge', '')}
                   for s in load_broll_library(root=root) if (root / s['media']).is_file()],
    }


def split_lines(text: str) -> list[str]:
    # Keep punctuation and all of the original dialogue, including long unbroken sentences.
    lines: list[str] = []
    for part in re.split(r'(?<=[。！？；!?\n])', text.strip()):
        while len(part) > 40:
            cut = max(part.rfind(c, 14, 40) for c in '，、,：') + 1 or 40
            lines.append(part[:cut])
            part = part[cut:]
        if not part:
            continue
        if lines and len(lines[-1]) + len(part) <= 26:
            lines[-1] += part
        else:
            lines.append(part)
    return lines


def read_board(directory: Path, script: dict, assets: dict, voice: str) -> dict | None:
    path = directory / 'board.json'
    if path.is_file():
        return json.loads(path.read_text(encoding='utf-8'))
    lines = split_lines(script.get('spoken_script', ''))
    if not lines or not assets['actions'] or not assets['scenes']:
        return None

    def match(items: list[dict], text: str, fallback: str) -> str:
        def score(item: dict) -> int:
            return sum(len(word) for word in item['keywords'] if word in text)
        best = max(items, key=score)
        return best['id'] if score(best) else fallback

    actions, scenes = assets['actions'], assets['scenes']
    scene = match(scenes, script['title'] + script['spoken_script'], scenes[0]['id'])
    shots = []
    for i, text in enumerate(lines):
        scene = match(scenes, text, scene)
        action = match(actions, text, actions[min(1, len(actions)-1)]['id'])
        if i in (0, len(lines) - 1):
            action = actions[0]['id']
        shots.append(dict(text=text, action=action, scene=scene, locked=False, clip='', mode=''))
    return dict(revision=0, shots=shots, voice=voice, movie='')


def load_carousel_slides(carousel_dir: Path) -> list[dict[str, Any]]:
    """读取已生成的小红书套图列表（优先 manifest，兼容按文件名回退）。"""
    if not carousel_dir.is_dir():
        return []
    manifest_path = carousel_dir / "carousel_manifest.json"
    slides: list[dict[str, Any]] = []
    if manifest_path.is_file():
        try:
            data = json.loads(manifest_path.read_text(encoding="utf-8"))
            for item in data.get("slides") or []:
                filename = str(item.get("filename", "")).strip()
                if not filename or "/" in filename or "\\" in filename or ".." in filename:
                    continue
                file_path = carousel_dir / filename
                if not file_path.is_file():
                    continue
                slides.append(
                    {
                        "index": int(item.get("index", len(slides) + 1)),
                        "role": str(item.get("role", "")),
                        "label": str(item.get("label", f"第 {len(slides) + 1} 图")),
                        "title": str(item.get("title", "")),
                        "filename": filename,
                        "file_path": file_path,
                        "scene_ids": list(item.get("scene_ids") or []),
                    }
                )
        except Exception:
            slides = []
    if slides:
        slides.sort(key=lambda item: item["index"])
        return slides

    for idx, png in enumerate(sorted(carousel_dir.glob("slide_*.png")), start=1):
        slides.append(
            {
                "index": idx,
                "role": "slide",
                "label": f"第 {idx} 图",
                "title": png.stem,
                "filename": png.name,
                "file_path": png,
                "scene_ids": [],
            }
        )
    return slides


def resolve_portrait_path(
    avatar_cfg: dict[str, Any],
    avatar_style: str | None = None,
    root: Path = PROJECT_ROOT,
) -> Path | None:
    portraits = avatar_cfg.get("portraits", {}) or {}
    chosen_style = avatar_style or avatar_cfg.get("style", "realistic")
    candidates: list[str] = []
    if avatar_style and avatar_style in portraits:
        candidates.append(str(portraits[avatar_style]))
    custom_rel = str(avatar_cfg.get("custom_portrait", "")).strip()
    if custom_rel:
        candidates.append(custom_rel)
    if chosen_style in portraits:
        candidates.append(str(portraits[chosen_style]))
    for rel in portraits.values():
        candidates.append(str(rel))
    for rel in candidates:
        if not rel:
            continue
        path = Path(rel)
        resolved = path if path.is_absolute() else (root / path)
        if resolved.exists():
            return resolved
    return None


def resolve_base_video_path(
    avatar_cfg: dict[str, Any],
    avatar_style: str | None = None,
    root: Path = PROJECT_ROOT,
) -> Path | None:
    base_videos = avatar_cfg.get("base_videos", {}) or {}
    chosen_style = avatar_style or avatar_cfg.get("style", "realistic")
    if chosen_style in base_videos:
        rel = str(base_videos[chosen_style] or "").strip()
        if not rel:
            return None
        path = Path(rel)
        resolved = path if path.is_absolute() else (root / path)
        if resolved.exists():
            return resolved
    fallback_rel = str(avatar_cfg.get("base_video", "")).strip()
    if fallback_rel:
        path = Path(fallback_rel)
        resolved = path if path.is_absolute() else (root / path)
        if resolved.exists():
            return resolved
    return None
