"""Campaign store and overview serialization shared by HTTP routes and MCP tools."""
from __future__ import annotations

import json
import re
import sys
import urllib.parse
import uuid
from pathlib import Path
from typing import Any

from quzhou_ip.config_loader import (
    PROJECT_ROOT,
    list_topics,
    load_action_library,
    load_broll_library,
    load_persona,
    load_runtime,
    macos_avatar_provider,
)
from quzhou_ip.engines.action_choreographer import resolve_action_clips
from quzhou_ip.engines.xhs_carousel import load_carousel_slides
from quzhou_ip.storyboard import library, read_board


def safe_rel_url(path: Path, root: Path) -> str:
    rel = path.resolve().relative_to(root.resolve()).as_posix()
    return "/files/" + urllib.parse.quote(rel, safe="/")


_safe_rel_url = safe_rel_url


def trash_campaign(root: Path, cid: str) -> None:
    output = root / 'output'
    if not re.fullmatch(r'[A-Za-z0-9_-][A-Za-z0-9_.-]*', cid) or output.is_symlink():
        raise FileNotFoundError
    source = output / cid
    pack = source / 'campaign_pack.json'
    if source.is_symlink() or pack.is_symlink() or not pack.is_file():
        raise FileNotFoundError
    trash = output / '.trash'
    if trash.is_symlink():
        raise PermissionError
    trash.mkdir(exist_ok=True)
    source.rename(trash / f'{cid}_{uuid.uuid4().hex}')


def list_campaigns_summary(root: Path = PROJECT_ROOT) -> list[dict[str, Any]]:
    output_root = root / "output"
    if not output_root.exists():
        return []
    items: list[dict[str, Any]] = []
    for child in sorted(output_root.iterdir(), key=lambda p: p.stat().st_mtime, reverse=True):
        if not child.is_dir():
            continue
        pack_path = child / "campaign_pack.json"
        if not pack_path.exists():
            continue
        try:
            pack = json.loads(pack_path.read_text(encoding="utf-8"))
        except Exception:
            continue
        media_dir = child / "media"
        video_platforms: list[str] = []
        has_actions = False
        if media_dir.exists():
            for pdir in sorted(media_dir.iterdir()):
                if not pdir.is_dir():
                    continue
                if (pdir / f"{pdir.name}_final.mp4").exists():
                    video_platforms.append(pdir.name)
                if (pdir / f"{pdir.name}_final_action_plan.json").exists():
                    has_actions = True
        items.append(
            {
                "campaign_id": child.name,
                "topic_id": pack.get("topic_id", ""),
                "topic_title": pack.get("topic_title", child.name),
                "created_at": pack.get("created_at", ""),
                "video_platforms": video_platforms,
                "has_actions": has_actions,
            }
        )
    return items


def serialize_carousel_slides(carousel_dir: Path, root: Path) -> list[dict[str, Any]]:
    slides = load_carousel_slides(carousel_dir)
    return [
        {
            "index": s["index"],
            "role": s["role"],
            "label": s["label"],
            "title": s["title"],
            "filename": s["filename"],
            "url": safe_rel_url(s["file_path"], root),
            "scene_ids": s["scene_ids"],
        }
        for s in slides
    ]


_serialize_carousel_slides = serialize_carousel_slides


def load_campaign_detail(campaign_id: str, root: Path = PROJECT_ROOT) -> dict[str, Any] | None:
    if not re.fullmatch(r"[A-Za-z0-9_.-]+", campaign_id):
        return None
    cdir = root / "output" / campaign_id
    pack_path = cdir / "campaign_pack.json"
    if not pack_path.exists():
        return None
    pack = json.loads(pack_path.read_text(encoding="utf-8"))
    platforms_out: dict[str, Any] = {}
    assets = library(root)
    for key, script in (pack.get("scripts") or {}).items():
        pdir = cdir / "media" / key
        video_path = pdir / f"{key}_final.mp4"
        cover_path = pdir / f"{key}_cover.png"
        action_plan_path = pdir / f"{key}_final_action_plan.json"
        director_plan_path = pdir / f"{key}_final_director_plan.json"
        carousel_slides = serialize_carousel_slides(pdir / "carousel", root)
        platforms_out[key] = {
            "script": script,
            "board": read_board(pdir / 'storyboard', script, assets, pack.get('studio_voice', 'warm_bestie'))
                     if key != 'wechat_mp' else None,
            "video_url": safe_rel_url(video_path, root) if video_path.exists() else "",
            "video_path": str(video_path) if video_path.exists() else "",
            "cover_url": safe_rel_url(cover_path, root) if cover_path.exists() else "",
            "carousel_slides": carousel_slides,
            "carousel_zip_url": (
                f"/api/campaigns/{urllib.parse.quote(campaign_id)}/carousel.zip?platform={urllib.parse.quote(key)}"
                if carousel_slides
                else ""
            ),
            "action_plan": (
                json.loads(action_plan_path.read_text(encoding="utf-8"))
                if action_plan_path.exists()
                else None
            ),
            "director_plan": (
                json.loads(director_plan_path.read_text(encoding="utf-8"))
                if director_plan_path.exists()
                else None
            ),
        }
    showcase_path = root / "output" / "award_showcase" / "quyouli_award_showcase_60s.mp4"
    return {
        "campaign_id": campaign_id,
        "topic_id": pack.get("topic_id", ""),
        "topic_title": pack.get("topic_title", ""),
        "render_note": next(iter(pack.get('compliance_notes') or []), '') if pack.get('topic_id') == 'chat' else '',
        "created_at": pack.get("created_at", ""),
        "brand_slogan": pack.get("brand_slogan", "南孔圣地·衢州有礼"),
        "persona_name": pack.get("persona_name", "衢有礼"),
        "platforms": platforms_out,
        "showcase_url": safe_rel_url(showcase_path, root) if showcase_path.exists() else "",
    }


def build_overview_payload(root: Path = PROJECT_ROOT) -> dict[str, Any]:
    persona = load_persona(root=root)
    runtime = load_runtime(root=root)
    topics = [t.model_dump() for t in list_topics(root=root)]
    actions = resolve_action_clips(load_action_library(root=root), root=root)
    brolls = load_broll_library(root=root)
    portrait = root / "assets" / "avatar" / "quyouli_real.png"
    showcase = root / "output" / "award_showcase" / "quyouli_award_showcase_60s.mp4"
    mt_dir = Path(runtime.get("avatar", {}).get("musetalk", {}).get("repo_dir", ""))
    ditto_cfg = runtime.get("avatar", {}).get("ditto", {})
    ditto_dir = Path(ditto_cfg.get("repo_dir", ""))
    ditto_weights = Path(ditto_cfg.get("data_root", ditto_dir / "checkpoints" / "ditto_pytorch"))
    return {
        "library": library(root),
        "persona": {
            "name": persona.get("name", "衢有礼"),
            "brand_slogan": persona.get("brand_slogan", "南孔圣地·衢州有礼"),
            "role": persona.get("role", "衢州文旅AI首席推荐官"),
            "portrait_url": safe_rel_url(portrait, root) if portrait.exists() else "",
        },
        "capabilities": {
            "macos": sys.platform == "darwin",
            "macos_provider": macos_avatar_provider(runtime["avatar"]) if sys.platform == "darwin" else None,
            "musetalk_ready": mt_dir.exists(),
            "ditto_ready": ditto_dir.exists() and ditto_weights.exists(),
            "action_count": len(actions),
            "action_ids": list(actions.keys()),
            "broll_count": len(brolls),
            "audio_design_enabled": bool(
                runtime.get("video", {}).get("cinematic_edit", {}).get("audio_design", {}).get("enabled", True)
            ),
            "showcase_url": safe_rel_url(showcase, root) if showcase.exists() else "",
            "live_slicer": True,
        },
        "topics": topics,
        "campaigns": list_campaigns_summary(root=root),
    }
