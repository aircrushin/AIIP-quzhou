from __future__ import annotations

import json
import os
from datetime import datetime
from pathlib import Path
from typing import Any

import httpx

from quzhou_ip.config_loader import (
    PROJECT_ROOT,
    get_topic,
    load_persona,
    load_platforms,
    load_runtime,
)
from quzhou_ip.campaign_angles import CUSTOM_DETAILS
from quzhou_ip.campaign_templates import estimate_seconds as _estimate_seconds
from quzhou_ip.campaign_templates import render_template
from quzhou_ip.marketing import marketing_brief
from quzhou_ip.studio_ai import StudioAI, rewrite
from quzhou_ip.models import CampaignPack, PlatformScript, SpotInfo, TopicInfo


def build_custom_topic(custom_brief: str, topic_id: str = "custom_topic") -> TopicInfo:
    clean_brief = custom_brief.strip()
    is_food = any(k in clean_brief for k in ("辣", "鸭头", "烤饼", "双柚汁", "美食", "吃", "夜宵", "早市"))
    is_scenic = any(k in clean_brief for k in ("江郎山", "烂柯", "围棋", "丹霞", "登山", "廿八都", "龙游", "开化"))
    category = "美食种草" if is_food else "自然山水与围棋文化" if is_scenic else "定制专题"
    details = [(name, text) for name, text in CUSTOM_DETAILS.items() if name in clean_brief]
    return TopicInfo(
        id=topic_id, title=clean_brief[:28], category=category, season="当季", audience="衢州游客",
        hook=clean_brief, key_spots=[SpotInfo(name=name, highlight=text) for name, text in details],
        food_pairings=[name for name, _ in details if name in ("烤饼", "鸭头", "双柚汁")],
        practical_tips=[], hashtags=["衢州旅行", "南孔圣地衢州有礼"],
    )


def _maybe_polish_with_llm(
    pack: CampaignPack,
    topic: TopicInfo,
    persona: dict[str, Any],
    runtime: dict[str, Any],
) -> CampaignPack:
    llm_mode = runtime.get("llm", {}).get("mode", "template")
    if llm_mode == "template":
        return pack

    prompt = (
        f"你是衢州文旅AI数字人「{persona['name']}」的资深新媒体主编。"
        f"请围绕选题「{topic.title}（{topic.category}）」润色以下多平台口播稿，"
        "避免套话重复，保持「南孔圣地·衢州有礼」调性与真实地名美食，不要虚构政策。"
        f"{marketing_brief(pack.scripts)}"
        f"输入JSON：{pack.model_dump_json(ensure_ascii=False)}。"
        "只输出JSON对象，键为平台名，值为包含 title 和 spoken_script 的对象。"
    )
    timeout_sec = float(runtime.get("llm", {}).get("timeout_sec", 45))
    updates: dict[str, Any] | None = None
    try:
        if llm_mode == "openai_compatible" and os.getenv("OPENAI_API_KEY"):
            base_url = os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
            model = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
            resp = httpx.post(
                f"{base_url}/chat/completions",
                headers={"Authorization": f"Bearer {os.getenv('OPENAI_API_KEY')}"},
                json={
                    "model": model,
                    "messages": [{"role": "user", "content": prompt}],
                    "response_format": {"type": "json_object"},
                },
                timeout=timeout_sec,
            )
            resp.raise_for_status()
            content = resp.json()["choices"][0]["message"]["content"]
            updates = json.loads(content)
        elif llm_mode == "anthropic" and (os.getenv("ANTHROPIC_AUTH_TOKEN") or os.getenv("ANTHROPIC_API_KEY")):
            api_key = os.getenv("ANTHROPIC_AUTH_TOKEN") or os.getenv("ANTHROPIC_API_KEY") or ""
            base_url = os.getenv("ANTHROPIC_BASE_URL", "https://api.anthropic.com").rstrip("/")
            model = os.getenv("ANTHROPIC_MODEL", "claude-3-5-sonnet-latest")
            resp = httpx.post(
                f"{base_url}/v1/messages",
                headers={"x-api-key": api_key, "anthropic-version": "2023-06-01"},
                json={
                    "model": model,
                    "max_tokens": 1800,
                    "messages": [{"role": "user", "content": prompt}],
                },
                timeout=timeout_sec,
            )
            resp.raise_for_status()
            raw_text = "".join(
                blk.get("text", "") for blk in resp.json().get("content", []) if blk.get("type") == "text"
            )
            start = raw_text.find("{")
            end = raw_text.rfind("}")
            if start != -1 and end > start:
                updates = json.loads(raw_text[start : end + 1])
        if isinstance(updates, dict):
            for key, patch in updates.items():
                if key in pack.scripts and isinstance(patch, dict):
                    if patch.get("title"):
                        pack.scripts[key].title = str(patch["title"])
                    if patch.get("spoken_script"):
                        pack.scripts[key].spoken_script = str(patch["spoken_script"])
                        pack.scripts[key].estimated_duration_sec = _estimate_seconds(
                            pack.scripts[key].spoken_script
                        )
    except Exception:
        return pack
    return pack


def generate_campaign_pack(
    topic_id: str | None = None,
    custom_brief: str | None = None,
    selected_platforms: list[str] | None = None,
    root: Path = PROJECT_ROOT,
    studio_ai: StudioAI | None = None,
) -> CampaignPack:
    persona = load_persona(root=root)
    platforms_cfg = load_platforms(root=root)
    runtime = load_runtime(root=root)
    schedule_slots = runtime.get("publish", {}).get("default_schedule_slots", {})

    if custom_brief:
        topic = build_custom_topic(custom_brief=custom_brief, topic_id=topic_id or "custom_topic")
    else:
        topic = get_topic(topic_id or "ancient_city_night", root=root)

    target_keys = selected_platforms or list(platforms_cfg.keys())
    scripts: dict[str, PlatformScript] = {}
    for key in target_keys:
        if key not in platforms_cfg:
            raise ValueError(f"未知平台 '{key}'，支持: {', '.join(platforms_cfg.keys())}")
        scripts[key] = render_template(key, platforms_cfg[key], topic, schedule_slots, brief=custom_brief)

    now = datetime.now()
    campaign_id = f"{now.strftime('%Y%m%d_%H%M%S')}_{topic.id}"
    pack = CampaignPack(
        campaign_id=campaign_id,
        created_at=now.isoformat(timespec="seconds"),
        topic_id=topic.id,
        topic_title=topic.title,
        persona_name=persona["name"],
        brand_slogan=persona["brand_slogan"],
        compliance_notes=persona.get("compliance_guardrails", []),
        scripts=scripts,
    )
    if studio_ai is not None:
        rewrite(pack, studio_ai, persona)
        for script in pack.scripts.values():
            script.estimated_duration_sec = _estimate_seconds(script.spoken_script)
        return pack
    return _maybe_polish_with_llm(pack, topic=topic, persona=persona, runtime=runtime)
