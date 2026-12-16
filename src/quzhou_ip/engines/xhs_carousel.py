from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
import html
import json
import re
from pathlib import Path
from typing import Any

from quzhou_ip.config_loader import (  # noqa: E501
    PROJECT_ROOT,
    load_broll_library,
    load_knowledge,
    load_persona,
)
from quzhou_ip.engines.visual_renderer import _image_to_data_uri, _render_html_to_png
from quzhou_ip.models import CampaignPack, PlatformScript

CAROUSEL_WIDTH = 1080
CAROUSEL_HEIGHT = 1440
CAROUSEL_ASPECT_RATIO = "3:4"
CAROUSEL_RESOLUTION = f"{CAROUSEL_WIDTH}x{CAROUSEL_HEIGHT}"

SLIDE_SPECS: tuple[tuple[str, str, str], ...] = (
    ("cover", "种草封面", "slide_01_cover.png"),
    ("route", "必逛动线", "slide_02_route.png"),
    ("spots", "出片实景", "slide_03_spots.png"),
    ("food", "鲜辣美食", "slide_04_food.png"),
    ("tips", "收藏清单", "slide_05_tips.png"),
)

_FONT_SERIF = "'Noto Serif SC', 'Songti SC', 'STSong', 'Source Han Serif SC', 'SimSun', serif"
_FONT_SANS = "'PingFang SC', 'Hiragino Sans GB', 'Noto Sans SC', 'Microsoft YaHei', sans-serif"

_DEFAULT_FOOD_ITEMS: tuple[dict[str, str], ...] = (
    {
        "name": "衢州三头一掌（鸭头 / 鸭掌）",
        "detail": "老店现卤鲜辣入骨，水亭门与马站底周边随手买来边走边啃。",
        "spice": "鲜辣地道 · 建议微辣起",
        "spice_level": "medium",
        "scene_id": "xianla_braised",
    },
    {
        "name": "炭炉现烤衢州小烤饼",
        "detail": "梅干菜鲜肉馅贴炉现烤，刚出炉外酥里香，夜游暖手刚好。",
        "spice": "微辣入门 · 街头必吃",
        "spice_level": "mild",
        "scene_id": "quzhou_kaobing",
    },
    {
        "name": "冰镇常山双柚汁 / 水晶糕",
        "detail": "胡柚配香柚清甜解腻，吃鲜辣鸭头烤饼公认的最佳解辣搭子。",
        "spice": "清爽解辣 · 人手一瓶",
        "spice_level": "cool",
        "scene_id": "changshan_huyou",
    },
)

_FOOD_SCENE_IDS = ("xianla_braised", "quzhou_kaobing", "changshan_huyou")
_DEFAULT_POLICY_TIP = (
    "涉及「全球免费游衢州」免费开放时段与景区名单，出发前请以「衢州文旅」官方最新公告及预约规则为准。"
)
_DEFAULT_TRANSPORT_TIP = (
    "杭衢/沪昆高铁直达衢州站，杭州出发约 1 小时、上海约 2 小时，很适合周末 2 天 1 晚慢游。"
)


def _clean_text(text: str, max_len: int) -> str:
    cleaned = re.sub(r"\s+", " ", str(text or "")).strip()
    if len(cleaned) <= max_len:
        return cleaned
    return cleaned[: max_len - 1].rstrip("，。、；：！？ ,.;:!") + "…"


def _extract_caption_points(caption_body: str) -> list[str]:
    points: list[str] = []
    for raw_line in (caption_body or "").splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if line.startswith("#") or "AI数字人" in line or line.startswith("（AI"):
            continue
        cleaned = re.sub(r"^(?:\d+[.、）)]|[-*•·]|第[一二三四五六七八九十]+[站步条][:：]?)\s*", "", line).strip()
        if len(cleaned) >= 8:
            points.append(cleaned)
    return points


def _resolve_media_path(item: dict[str, Any], root: Path) -> Path | None:
    rel = str(item.get("media", "")).strip()
    if not rel:
        return None
    path = Path(rel)
    resolved = path if path.is_absolute() else (root / path)
    return resolved if resolved.is_file() else None


def _score_broll_items(
    text_blob: str,
    broll_items: list[dict[str, Any]],
    root: Path,
    headline_blob: str = "",
) -> list[dict[str, Any]]:
    hl = headline_blob or text_blob
    is_night = any(k in hl for k in ("夜游", "夜景", "灯火", "亮灯", "花灯", "蓝调"))
    scored: list[tuple[int, int, dict[str, Any]]] = []
    for idx, item in enumerate(broll_items):
        media_path = _resolve_media_path(item, root)
        if media_path is None:
            continue
        score = 0
        item_id = str(item.get("id", ""))
        title = str(item.get("title", ""))
        region = str(item.get("region", ""))
        if title and title in text_blob:
            score += 36
        if title and headline_blob and title in headline_blob:
            score += 32
        else:
            # 处理「水亭门夜色 · 城楼华灯」这类复合标题：检查首段地名是否在主标题中出现
            primary_seg = re.split(r"[·・\s/]+", title)[0].strip() if title else ""
            if primary_seg:
                if headline_blob and primary_seg in headline_blob:
                    score += 30
                elif len(primary_seg) >= 3 and headline_blob and primary_seg[:3] in headline_blob:
                    score += 28
        if region and region in text_blob:
            score += 8
        body_kw_score = 0
        hl_kw_score = 0
        for kw in item.get("keywords") or []:
            kw_str = str(kw).strip()
            if not kw_str:
                continue
            if kw_str in text_blob:
                body_kw_score = min(36, body_kw_score + 10 + min(len(kw_str) * 2, 14))
            if headline_blob and kw_str in headline_blob:
                hl_kw_score = min(40, hl_kw_score + 22)
        score += body_kw_score + hl_kw_score
        if is_night:
            id_title = f"{item_id} {title}"
            if any(k in id_title for k in ("lantern", "night", "夜", "灯")):
                score += 65
            elif any(k in id_title for k in ("dusk", "暮色")):
                score += 32
        enriched = {**item, "_media_path": media_path, "_score": score}
        scored.append((score, -idx, enriched))
    scored.sort(key=lambda row: (row[0], row[1]), reverse=True)
    return [row[2] for row in scored]


def _pick_scene_for_text(
    text: str,
    ranked_items: list[dict[str, Any]],
    used_ids: set[str],
    prefer_non_food: bool = False,
) -> dict[str, Any] | None:
    best: tuple[int, dict[str, Any]] | None = None
    for item in ranked_items:
        if prefer_non_food and item.get("category") == "鲜辣风味":
            continue
        score = 0
        title = str(item.get("title", ""))
        if title and any(part in text for part in re.split(r"[·\s]+", title) if len(part) >= 2):
            score += 24
        for kw in item.get("keywords") or []:
            kw_str = str(kw).strip()
            if kw_str and kw_str in text:
                score += 12 + len(kw_str)
        if item.get("id") in used_ids:
            score -= 20
        if score > 0 and (best is None or score > best[0]):
            best = (score, item)
    if best is not None:
        return best[1]
    for item in ranked_items:
        if prefer_non_food and item.get("category") == "鲜辣风味":
            continue
        if item.get("id") not in used_ids:
            return item
    return ranked_items[0] if ranked_items else None


def _classify_food_entry(
    raw: str,
    broll_by_id: dict[str, dict[str, Any]],
    fallback_idx: int,
) -> dict[str, Any]:
    text = raw.strip()
    name = text
    detail = ""
    match = re.match(r"^([^（(：:]+)[（(]([^）)]+)[）)]", text)
    if match:
        name = match.group(1).strip()
        detail = match.group(2).strip()
    elif "：" in text:
        name, detail = [part.strip() for part in text.split("：", 1)]

    if any(k in text for k in ("双柚汁", "胡柚", "水晶糕", "发糕", "铜锣糕", "解辣", "清甜")):
        spice = "清爽解辣 · 甜润搭子"
        spice_level = "cool"
        scene_id = "changshan_huyou"
    elif any(k in text for k in ("烤饼", "搁袋饼", "葱花馒头", "气糕", "碳水")):
        spice = "微辣香脆 · 碳水必尝"
        spice_level = "mild"
        scene_id = "quzhou_kaobing"
    else:
        spice = "鲜辣入味 · 可选微辣"
        spice_level = "medium"
        scene_id = "xianla_braised"

    if not detail:
        default_item = _DEFAULT_FOOD_ITEMS[fallback_idx % len(_DEFAULT_FOOD_ITEMS)]
        detail = default_item["detail"]
    scene = broll_by_id.get(scene_id)
    return {
        "name": _clean_text(name, 22),
        "detail": _clean_text(detail, 46),
        "spice": spice,
        "spice_level": spice_level,
        "scene_id": scene_id,
        "media_path": scene["_media_path"] if scene else None,
    }


def build_carousel_plan(
    pack: CampaignPack,
    script: PlatformScript,
    root: Path = PROJECT_ROOT,
) -> dict[str, Any]:
    """构造小红书 5 图种草图文内容方案（封面 / 动线 / 出片实景 / 鲜辣美食 / 收藏清单）。"""
    knowledge = load_knowledge(root=root)
    persona = load_persona(root=root)
    broll_items = load_broll_library(root=root)

    topic_dict: dict[str, Any] | None = None
    for item in knowledge.get("topics") or []:
        if isinstance(item, dict) and item.get("id") == pack.topic_id:
            topic_dict = item
            break

    storyboard_text = " ".join(
        f"{s.get('segment', '')} {s.get('visual', '')} {s.get('broll', '')}"
        for s in (script.storyboard or [])
        if isinstance(s, dict)
    )
    topic_blob = " ".join(
        [
            pack.topic_title,
            script.title,
            script.cover_headline,
            script.cover_subheadline,
            script.spoken_script,
            script.caption_body,
            " ".join(script.hashtags or []),
            storyboard_text,
            str(topic_dict.get("title", "")) if topic_dict else "",
            str(topic_dict.get("hook", "")) if topic_dict else "",
            " ".join(
                f"{sp.get('name', '')} {sp.get('highlight', '')}"
                for sp in (topic_dict.get("key_spots") or [])
            )
            if topic_dict
            else "",
        ]
    )

    headline_blob = f"{pack.topic_title} {script.title} {script.cover_headline} {script.cover_subheadline}"
    ranked = _score_broll_items(topic_blob, broll_items, root, headline_blob=headline_blob)
    broll_by_id = {str(item.get("id")): item for item in ranked}

    is_food_topic = (
        (topic_dict and "美食" in str(topic_dict.get("category", "")))
        or any(k in f"{pack.topic_title} {script.title}" for k in ("辣都", "美食", "吃遍", "鸭头", "烤饼", "寻味"))
    )

    # P1: 主封面图（优先匹配当前主题得分最高的实景图；非纯美食专题避免默认只拿小吃图当首图）
    hero_scene = None
    if ranked:
        if not is_food_topic:
            hero_scene = next((it for it in ranked if it.get("category") != "鲜辣风味"), ranked[0])
        else:
            hero_scene = ranked[0]

    used_ids: set[str] = set()
    if hero_scene:
        used_ids.add(str(hero_scene.get("id")))

    # P2: 必逛动线（3 站）
    route_stops: list[dict[str, Any]] = []
    caption_points = _extract_caption_points(script.caption_body)
    if topic_dict and topic_dict.get("key_spots"):
        for idx, spot in enumerate(topic_dict["key_spots"][:3], start=1):
            name = str(spot.get("name", "")).strip()
            highlight = str(spot.get("highlight", "")).strip()
            scene = _pick_scene_for_text(f"{name} {highlight}", ranked, used_ids)
            if scene:
                used_ids.add(str(scene.get("id")))
            route_stops.append(
                {
                    "step": f"0{idx}",
                    "name": _clean_text(name, 18),
                    "region": str(scene.get("region", "衢州")) if scene else "衢州",
                    "badge": str(scene.get("badge", "推荐打卡")) if scene else "推荐打卡",
                    "highlight": _clean_text(highlight, 52),
                    "tip": _clean_text(str(scene.get("tip", "")), 44) if scene else "",
                    "scene_id": str(scene.get("id", "")) if scene else "",
                    "media_path": scene["_media_path"] if scene else None,
                }
            )
    else:
        # 自定义简报/对话批次：从匹配度最高的实景 + 文案要点合成 3 站清晰动线
        candidates = [it for it in ranked if it.get("id") != (hero_scene.get("id") if hero_scene else "")]
        if hero_scene:
            candidates = [hero_scene, *candidates]
        for idx in range(min(3, len(candidates))):
            scene = candidates[idx]
            used_ids.add(str(scene.get("id")))
            point_text = caption_points[idx] if idx < len(caption_points) else str(scene.get("subtitle", ""))
            route_stops.append(
                {
                    "step": f"0{idx + 1}",
                    "name": _clean_text(str(scene.get("title", f"第 {idx + 1} 站")), 18),
                    "region": str(scene.get("region", "衢州")),
                    "badge": str(scene.get("badge", "衢州实景")),
                    "highlight": _clean_text(point_text or str(scene.get("subtitle", "")), 52),
                    "tip": _clean_text(str(scene.get("tip", "")), 44),
                    "scene_id": str(scene.get("id", "")),
                    "media_path": scene["_media_path"],
                }
            )

    # P3: 出片实景机位（2 组实景，优先挑选 P1/P2 尚未展示的衢州实景，呈现丰富层次）
    spot_cards: list[dict[str, Any]] = []
    hero_id = str(hero_scene.get("id", "")) if hero_scene else ""
    fresh_non_food = [
        it for it in ranked if it.get("id") not in used_ids and it.get("category") != "鲜辣风味"
    ]
    fallback_non_food = [
        it for it in ranked if it.get("id") != hero_id and it.get("category") != "鲜辣风味"
    ]
    spot_pool: list[dict[str, Any]] = []
    for candidate in [*fresh_non_food, *fallback_non_food, *ranked]:
        cid_key = str(candidate.get("id", ""))
        if cid_key and all(str(x.get("id", "")) != cid_key for x in spot_pool):
            spot_pool.append(candidate)
        if len(spot_pool) >= 2:
            break
    for scene in spot_pool[:2]:
        spot_cards.append(
            {
                "title": _clean_text(str(scene.get("title", "衢州实景")), 20),
                "region": str(scene.get("region", "衢州")),
                "category": str(scene.get("category", "古城文脉")),
                "badge": _clean_text(str(scene.get("badge", "实景推荐")), 18),
                "subtitle": _clean_text(str(scene.get("subtitle", "")), 44),
                "tip": _clean_text(str(scene.get("tip", "")), 56),
                "scene_id": str(scene.get("id", "")),
                "media_path": scene["_media_path"],
            }
        )

    # P4: 鲜辣美食与辣度指南（3 道特色 + 3 张实景食拍）
    food_cards: list[dict[str, Any]] = []
    raw_foods = list(topic_dict.get("food_pairings") or []) if topic_dict else []
    for idx, raw_food in enumerate(raw_foods[:3]):
        food_cards.append(_classify_food_entry(str(raw_food), broll_by_id, idx))
    while len(food_cards) < 3:
        default_item = _DEFAULT_FOOD_ITEMS[len(food_cards)]
        scene = broll_by_id.get(default_item["scene_id"])
        food_cards.append(
            {
                **default_item,
                "media_path": scene["_media_path"] if scene else None,
            }
        )

    food_photos: list[dict[str, Any]] = []
    for sid in _FOOD_SCENE_IDS:
        scene = broll_by_id.get(sid)
        if scene:
            food_photos.append(
                {
                    "scene_id": sid,
                    "title": _clean_text(str(scene.get("title", "")), 12),
                    "media_path": scene["_media_path"],
                }
            )

    # P5: 出行贴士与合规清单（4 条）
    tips: list[dict[str, str]] = []
    transport = str(knowledge.get("transport_highlight") or _DEFAULT_TRANSPORT_TIP).strip()
    tips.append({"tag": "高铁直达", "text": _clean_text(transport, 66)})

    raw_tips = list(topic_dict.get("practical_tips") or []) if topic_dict else []
    for pt in raw_tips[:2]:
        tips.append({"tag": "省心玩法", "text": _clean_text(str(pt), 66)})
    if len(tips) < 3 and caption_points:
        for pt in caption_points:
            if len(tips) >= 3:
                break
            tips.append({"tag": "小礼提示", "text": _clean_text(pt, 66)})
    if len(tips) < 3:
        tips.append(
            {
                "tag": "辣度友好",
                "text": "衢州风味偏鲜辣，不常吃辣先点微辣，配冰镇常山双柚汁或水晶糕最舒服。",
            }
        )
    policy_cfg = knowledge.get("policy_highlight") or {}
    policy_name = str(policy_cfg.get("name") or "全球免费游衢州").strip()
    policy_disclaimer = str(policy_cfg.get("disclaimer") or _DEFAULT_POLICY_TIP).strip()
    policy_text = (
        policy_disclaimer
        if policy_name in policy_disclaimer
        else f"涉及「{policy_name}」等惠民政策，{policy_disclaimer}"
    )
    tips.append({"tag": "官方核对", "text": _clean_text(policy_text, 76)})

    headline = _clean_text(script.cover_headline or script.title or pack.topic_title, 20)
    subheadline = _clean_text(
        script.cover_subheadline or (topic_dict.get("hook") if topic_dict else "") or script.title,
        34,
    )
    cta = _clean_text(
        script.cta or "码住收藏不迷路，有问题评论区问小礼，看到必回！",
        44,
    )
    hashtags = [str(tag).lstrip("#") for tag in (script.hashtags or []) if str(tag).strip()]
    if not hashtags:
        hashtags = ["南孔圣地衢州有礼", "衢州旅游攻略", "江浙沪周末去哪儿"]

    region_label = str(hero_scene.get("region", "衢州")) if hero_scene else "衢州"
    season_label = str(topic_dict.get("season", "四季皆宜")) if topic_dict else "当季推荐"
    audience_label = _clean_text(
        str(topic_dict.get("audience", "江浙沪周末游 · 文化美食")) if topic_dict else "周末微度假",
        22,
    )

    return {
        "campaign_id": pack.campaign_id,
        "topic_id": pack.topic_id,
        "topic_title": pack.topic_title,
        "persona_name": pack.persona_name or str(persona.get("name", "衢有礼")),
        "brand_slogan": pack.brand_slogan or str(persona.get("brand_slogan", "南孔圣地·衢州有礼")),
        "headline": headline,
        "subheadline": subheadline,
        "cta": cta,
        "hashtags": hashtags[:6],
        "region_label": region_label,
        "season_label": season_label,
        "audience_label": audience_label,
        "hero_scene": hero_scene,
        "route_stops": route_stops,
        "spot_cards": spot_cards,
        "food_cards": food_cards,
        "food_photos": food_photos,
        "tips": tips[:4],
    }


def _safe_uri(path: Path | None) -> str:
    if path and path.is_file():
        return _image_to_data_uri(path)
    return ""


def _common_css() -> str:
    return f"""
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{
    width: {CAROUSEL_WIDTH}px;
    height: {CAROUSEL_HEIGHT}px;
    overflow: hidden;
    position: relative;
    font-family: {_FONT_SANS};
    background: #F6F2E9;
    color: #182927;
    -webkit-font-smoothing: antialiased;
  }}
  .serif {{ font-family: {_FONT_SERIF}; }}
  .paper-bg {{
    background:
      radial-gradient(circle at 92% 6%, rgba(201,154,78,0.16), transparent 36%),
      radial-gradient(circle at 8% 94%, rgba(28,61,58,0.09), transparent 40%),
      #F6F2E9;
  }}
  .page-frame {{
    position: absolute;
    inset: 24px;
    border: 1.5px solid rgba(28,61,58,0.16);
    border-radius: 28px;
    pointer-events: none;
    z-index: 20;
  }}
  .slide-header {{
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 16px;
  }}
  .kicker-row {{
    display: flex;
    align-items: center;
    gap: 12px;
  }}
  .page-pill {{
    display: inline-flex;
    align-items: center;
    justify-content: center;
    padding: 8px 18px;
    border-radius: 999px;
    background: #B83B2A;
    color: #FAF6EE;
    font-size: 20px;
    font-weight: 700;
    letter-spacing: 2px;
  }}
  .kicker-label {{
    font-size: 22px;
    font-weight: 700;
    color: #1C3D3A;
    letter-spacing: 2px;
  }}
  .mini-host {{
    display: inline-flex;
    align-items: center;
    gap: 10px;
    padding: 6px 16px 6px 6px;
    border-radius: 999px;
    background: rgba(255,255,255,0.85);
    border: 1.5px solid rgba(28,61,58,0.14);
  }}
  .mini-host img {{
    width: 44px;
    height: 44px;
    border-radius: 50%;
    object-fit: cover;
    object-position: center 14%;
    border: 2px solid #C99A4E;
  }}
  .mini-host span {{
    font-size: 19px;
    font-weight: 600;
    color: #1C3D3A;
  }}
  .seal-vertical {{
    writing-mode: vertical-rl;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    padding: 12px 7px;
    border-radius: 8px;
    background: #B83B2A;
    color: #FBF7EF;
    font-family: {_FONT_SERIF};
    font-size: 19px;
    font-weight: 700;
    letter-spacing: 4px;
    border: 1.5px solid rgba(251,247,239,0.65);
    box-shadow: 0 8px 20px rgba(184,59,42,0.28);
  }}
"""


def _render_slide_01_cover(plan: dict[str, Any], portrait_uri: str) -> str:
    hero = plan.get("hero_scene")
    hero_uri = _safe_uri(hero["_media_path"]) if hero else portrait_uri
    headline = html.escape(plan["headline"])
    subheadline = html.escape(plan["subheadline"])
    region = html.escape(plan["region_label"])
    slogan = html.escape(plan["brand_slogan"])
    persona = html.escape(plan["persona_name"])
    scene_caption = html.escape(str(hero.get("title", "衢州实景"))) if hero else "南孔古城"
    title_size = 86 if len(plan["headline"]) <= 10 else 74 if len(plan["headline"]) <= 14 else 64
    tags_html = "".join(
        f'<span class="cover-tag">#{html.escape(tag)}</span>' for tag in plan["hashtags"][:3]
    )
    host_img = f'<img src="{portrait_uri}" alt="{persona}"/>' if portrait_uri else ""

    return f"""<!doctype html>
<html lang="zh-CN">
<head><meta charset="utf-8"/><style>
  {_common_css()}
  body {{ background: #0E1F1E; color: #FAF6EE; }}
  .hero-photo {{
    position: absolute;
    inset: 0;
    width: 100%;
    height: 100%;
    object-fit: cover;
    object-position: center 42%;
  }}
  .scrim {{
    position: absolute;
    inset: 0;
    background:
      linear-gradient(180deg, rgba(11,26,25,0.62) 0%, rgba(11,26,25,0.12) 28%, rgba(11,26,25,0.20) 52%, rgba(11,26,25,0.88) 76%, rgba(9,20,19,0.97) 100%);
  }}
  .inner-frame {{
    position: absolute;
    inset: 26px;
    border: 1.5px solid rgba(235,214,172,0.34);
    border-radius: 26px;
    pointer-events: none;
  }}
  .wrap {{
    position: relative;
    z-index: 3;
    height: 100%;
    padding: 58px 60px 54px;
    display: flex;
    flex-direction: column;
    justify-content: space-between;
  }}
  .top-row {{
    display: flex;
    align-items: center;
    justify-content: space-between;
  }}
  .loc-pill {{
    display: inline-flex;
    align-items: center;
    gap: 10px;
    padding: 12px 24px;
    border-radius: 999px;
    background: rgba(16,38,36,0.78);
    border: 1.5px solid rgba(235,214,172,0.52);
    font-size: 23px;
    font-weight: 600;
    letter-spacing: 2px;
    color: #FAF6EE;
  }}
  .loc-dot {{
    width: 10px;
    height: 10px;
    border-radius: 50%;
    background: #E2B466;
  }}
  .right-badges {{
    display: flex;
    align-items: center;
    gap: 12px;
  }}
  .scene-chip {{
    padding: 10px 20px;
    border-radius: 999px;
    background: rgba(255,255,255,0.14);
    border: 1px solid rgba(255,255,255,0.28);
    font-size: 20px;
    color: #F6EFE2;
  }}
  .bottom-block {{
    display: flex;
    flex-direction: column;
    gap: 24px;
  }}
  .host-banner {{
    display: inline-flex;
    align-items: center;
    gap: 18px;
    align-self: flex-start;
    padding: 10px 24px 10px 10px;
    border-radius: 999px;
    background: rgba(246,242,233,0.95);
    color: #182927;
    box-shadow: 0 14px 36px rgba(0,0,0,0.34);
  }}
  .host-banner img {{
    width: 78px;
    height: 78px;
    border-radius: 50%;
    object-fit: cover;
    object-position: center 14%;
    border: 3px solid #C99A4E;
  }}
  .host-meta {{ display: flex; flex-direction: column; gap: 3px; }}
  .host-title {{ font-size: 24px; font-weight: 800; color: #1C3D3A; }}
  .host-sub {{ font-size: 18px; color: #6B5335; font-weight: 600; }}
  .accent-line {{
    width: 76px;
    height: 6px;
    border-radius: 999px;
    background: linear-gradient(90deg, #B83B2A 0%, #E2B466 100%);
  }}
  h1 {{
    font-family: {_FONT_SERIF};
    font-size: {title_size}px;
    line-height: 1.15;
    letter-spacing: 3px;
    color: #FFFDF8;
    text-shadow: 0 12px 32px rgba(0,0,0,0.52);
  }}
  .sub {{
    font-size: 31px;
    line-height: 1.48;
    color: #F1DFBE;
    font-weight: 500;
  }}
  .footer-bar {{
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 16px;
    padding-top: 18px;
    border-top: 1px solid rgba(235,214,172,0.28);
  }}
  .cover-tags {{ display: flex; flex-wrap: wrap; gap: 10px; }}
  .cover-tag {{
    padding: 8px 18px;
    border-radius: 999px;
    background: rgba(255,255,255,0.12);
    border: 1px solid rgba(235,214,172,0.38);
    font-size: 20px;
    color: #F9F4E8;
  }}
  .swipe-cue {{
    white-space: nowrap;
    font-size: 21px;
    font-weight: 700;
    color: #E8C988;
    letter-spacing: 1px;
  }}
</style></head>
<body>
  <img class="hero-photo" src="{hero_uri}" alt="{scene_caption}"/>
  <div class="scrim"></div>
  <div class="inner-frame"></div>
  <div class="wrap">
    <div class="top-row">
      <div class="loc-pill"><span class="loc-dot"></span>浙江 · 衢州 · {region}</div>
      <div class="right-badges">
        <span class="scene-chip">{scene_caption}</span>
        <span class="page-pill">01 / 05</span>
      </div>
    </div>
    <div class="bottom-block">
      <div class="host-banner">
        {host_img}
        <div class="host-meta">
          <div class="host-title">{persona} · 亲测种草攻略</div>
          <div class="host-sub">{slogan} · 作揖有礼啦</div>
        </div>
      </div>
      <div class="accent-line"></div>
      <h1>{headline}</h1>
      <div class="sub">{subheadline}</div>
      <div class="footer-bar">
        <div class="cover-tags">{tags_html}</div>
        <div class="swipe-cue">左滑抄作业 →</div>
      </div>
    </div>
  </div>
</body></html>"""


def _render_slide_02_route(plan: dict[str, Any], portrait_uri: str) -> str:
    persona = html.escape(plan["persona_name"])
    topic_title = html.escape(_clean_text(plan["topic_title"], 22))
    season = html.escape(plan["season_label"])
    audience = html.escape(plan["audience_label"])
    host_img = f'<img src="{portrait_uri}" alt="{persona}"/>' if portrait_uri else ""

    cards_html = []
    for stop in plan["route_stops"][:3]:
        photo_uri = _safe_uri(stop.get("media_path"))
        img_block = (
            f'<img src="{photo_uri}" alt="{html.escape(stop["name"])}"/>'
            if photo_uri
            else '<div class="photo-fallback">衢州实景</div>'
        )
        tip_html = (
            f'<div class="stop-tip"><span>小礼贴士</span>{html.escape(stop["tip"])}</div>'
            if stop.get("tip")
            else ""
        )
        cards_html.append(
            f"""
            <article class="stop-card">
              <div class="stop-photo">
                {img_block}
                <span class="step-tag">STOP {html.escape(stop['step'])}</span>
              </div>
              <div class="stop-body">
                <div class="stop-meta">
                  <span class="region-chip">{html.escape(stop['region'])}</span>
                  <span class="badge-chip">{html.escape(_clean_text(stop['badge'], 14))}</span>
                </div>
                <h3>{html.escape(stop['name'])}</h3>
                <p class="stop-desc">{html.escape(stop['highlight'])}</p>
                {tip_html}
              </div>
            </article>"""
        )

    return f"""<!doctype html>
<html lang="zh-CN">
<head><meta charset="utf-8"/><style>
  {_common_css()}
  .wrap {{
    position: relative;
    z-index: 2;
    height: 100%;
    padding: 56px 56px 52px;
    display: flex;
    flex-direction: column;
    gap: 24px;
  }}
  .title-block {{
    display: flex;
    align-items: flex-end;
    justify-content: space-between;
    gap: 20px;
    padding-bottom: 18px;
    border-bottom: 2px dashed rgba(28,61,58,0.16);
  }}
  .title-block h2 {{
    font-family: {_FONT_SERIF};
    font-size: 56px;
    line-height: 1.15;
    color: #162F2D;
    letter-spacing: 2px;
  }}
  .title-sub {{
    margin-top: 8px;
    font-size: 23px;
    color: #5C6B68;
  }}
  .season-pill {{
    padding: 10px 20px;
    border-radius: 14px;
    background: #1C3D3A;
    color: #F4E4C1;
    font-size: 20px;
    font-weight: 600;
    white-space: nowrap;
  }}
  .stops {{
    flex: 1;
    display: flex;
    flex-direction: column;
    justify-content: space-between;
    gap: 20px;
  }}
  .stop-card {{
    flex: 1;
    display: grid;
    grid-template-columns: 310px 1fr;
    gap: 24px;
    background: #FFFFFF;
    border: 1.5px solid rgba(28,61,58,0.12);
    border-radius: 24px;
    padding: 18px;
    box-shadow: 0 12px 28px rgba(24,41,39,0.06);
    overflow: hidden;
  }}
  .stop-photo {{
    position: relative;
    border-radius: 16px;
    overflow: hidden;
    background: #1C3D3A;
  }}
  .stop-photo img {{
    width: 100%;
    height: 100%;
    object-fit: cover;
    display: block;
  }}
  .photo-fallback {{
    width: 100%;
    height: 100%;
    display: flex;
    align-items: center;
    justify-content: center;
    color: #F6F2E9;
    font-size: 22px;
  }}
  .step-tag {{
    position: absolute;
    top: 12px;
    left: 12px;
    padding: 6px 14px;
    border-radius: 999px;
    background: rgba(16,38,36,0.88);
    color: #F2D89F;
    font-size: 18px;
    font-weight: 700;
    letter-spacing: 1px;
  }}
  .stop-body {{
    display: flex;
    flex-direction: column;
    justify-content: center;
    gap: 10px;
    min-width: 0;
  }}
  .stop-meta {{ display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }}
  .region-chip {{
    padding: 4px 14px;
    border-radius: 999px;
    background: #EAF2F0;
    color: #1C3D3A;
    font-size: 18px;
    font-weight: 700;
  }}
  .badge-chip {{
    padding: 4px 14px;
    border-radius: 999px;
    background: #FBF1DF;
    color: #8C6021;
    font-size: 18px;
    font-weight: 600;
  }}
  .stop-body h3 {{
    font-family: {_FONT_SERIF};
    font-size: 36px;
    color: #132826;
    line-height: 1.2;
  }}
  .stop-desc {{
    font-size: 23px;
    line-height: 1.45;
    color: #394C49;
  }}
  .stop-tip {{
    margin-top: 2px;
    font-size: 19px;
    line-height: 1.42;
    color: #63533E;
    background: #FAF5EB;
    border-left: 4px solid #C99A4E;
    padding: 8px 12px;
    border-radius: 0 10px 10px 0;
  }}
  .stop-tip span {{
    font-weight: 700;
    color: #B83B2A;
    margin-right: 8px;
  }}
  .rail-bar {{
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding: 18px 24px;
    border-radius: 18px;
    background: #1C3D3A;
    color: #FAF6EE;
    font-size: 21px;
  }}
  .rail-bar strong {{ color: #EED091; }}
</style></head>
<body class="paper-bg">
  <div class="page-frame"></div>
  <div class="wrap">
    <div class="slide-header">
      <div class="kicker-row">
        <span class="page-pill">02 / 05</span>
        <span class="kicker-label">小礼带逛 · 必逛动线手账</span>
      </div>
      <div class="mini-host">{host_img}<span>{persona}</span></div>
    </div>
    <div class="title-block">
      <div>
        <h2>顺路不绕腿，这样逛最省心</h2>
        <div class="title-sub">{topic_title} · 适合 {audience}</div>
      </div>
      <div class="season-pill">{season}</div>
    </div>
    <div class="stops">{''.join(cards_html)}</div>
    <div class="rail-bar">
      <span><strong>高铁贴士</strong>｜杭衢 / 沪昆高铁直达衢州站，杭州约 1 小时、上海约 2 小时</span>
      <span>左滑看出片机位 →</span>
    </div>
  </div>
</body></html>"""


def _render_slide_03_spots(plan: dict[str, Any], portrait_uri: str) -> str:
    persona = html.escape(plan["persona_name"])
    host_img = f'<img src="{portrait_uri}" alt="{persona}"/>' if portrait_uri else ""
    spots = plan["spot_cards"]
    first = spots[0] if len(spots) >= 1 else None
    second = spots[1] if len(spots) >= 2 else first

    def _photo_card(spot: dict[str, Any] | None, tall: bool) -> str:
        if not spot:
            return ""
        uri = _safe_uri(spot.get("media_path"))
        return f"""
        <article class="spot-panel {'tall' if tall else 'split'}">
          <div class="spot-img-box">
            <img src="{uri}" alt="{html.escape(spot['title'])}"/>
            <div class="img-loc">{html.escape(spot['region'])} · {html.escape(spot['category'])}</div>
          </div>
          <div class="spot-note">
            <div class="spot-badge">{html.escape(spot['badge'])}</div>
            <h3>{html.escape(spot['title'])}</h3>
            <p class="spot-sub">{html.escape(spot['subtitle'])}</p>
            <div class="cam-tip"><strong>机位建议：</strong>{html.escape(spot['tip'])}</div>
          </div>
        </article>"""

    return f"""<!doctype html>
<html lang="zh-CN">
<head><meta charset="utf-8"/><style>
  {_common_css()}
  .wrap {{
    position: relative;
    z-index: 2;
    height: 100%;
    padding: 56px 56px 52px;
    display: flex;
    flex-direction: column;
    gap: 22px;
  }}
  .headline-row {{
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 16px;
  }}
  .headline-row h2 {{
    font-family: {_FONT_SERIF};
    font-size: 54px;
    color: #162F2D;
    letter-spacing: 2px;
  }}
  .headline-row p {{
    margin-top: 6px;
    font-size: 22px;
    color: #5D6E6B;
  }}
  .gallery {{
    flex: 1;
    display: flex;
    flex-direction: column;
    gap: 22px;
  }}
  .spot-panel {{
    background: #FFFFFF;
    border: 1.5px solid rgba(28,61,58,0.12);
    border-radius: 26px;
    overflow: hidden;
    box-shadow: 0 14px 30px rgba(24,41,39,0.07);
  }}
  .spot-panel.tall {{
    flex: 1.12;
    display: flex;
    flex-direction: column;
  }}
  .spot-panel.tall .spot-img-box {{
    position: relative;
    height: 360px;
    overflow: hidden;
  }}
  .spot-panel.split {{
    flex: 0.96;
    display: grid;
    grid-template-columns: 455px 1fr;
  }}
  .spot-panel.split .spot-img-box {{
    position: relative;
    height: 100%;
    overflow: hidden;
  }}
  .spot-img-box img {{
    width: 100%;
    height: 100%;
    object-fit: cover;
    display: block;
  }}
  .img-loc {{
    position: absolute;
    bottom: 16px;
    left: 16px;
    padding: 7px 16px;
    border-radius: 999px;
    background: rgba(16,38,36,0.84);
    color: #F8F3E8;
    font-size: 19px;
    font-weight: 600;
    border: 1px solid rgba(235,214,172,0.45);
  }}
  .spot-note {{
    padding: 22px 26px;
    display: flex;
    flex-direction: column;
    justify-content: center;
    gap: 10px;
  }}
  .spot-badge {{
    align-self: flex-start;
    padding: 4px 14px;
    border-radius: 999px;
    background: #FBF0DC;
    color: #93621E;
    font-size: 18px;
    font-weight: 700;
  }}
  .spot-note h3 {{
    font-family: {_FONT_SERIF};
    font-size: 36px;
    color: #152D2B;
    line-height: 1.2;
  }}
  .spot-sub {{
    font-size: 22px;
    color: #425653;
    line-height: 1.45;
  }}
  .cam-tip {{
    margin-top: 4px;
    padding: 12px 16px;
    border-radius: 14px;
    background: #F5F1E6;
    font-size: 20px;
    line-height: 1.45;
    color: #2A3D3A;
  }}
  .cam-tip strong {{ color: #B83B2A; }}
  .bottom-note {{
    display: flex;
    justify-content: space-between;
    align-items: center;
    font-size: 20px;
    color: #5C6D6A;
    padding-top: 4px;
  }}
</style></head>
<body class="paper-bg">
  <div class="page-frame"></div>
  <div class="wrap">
    <div class="slide-header">
      <div class="kicker-row">
        <span class="page-pill">03 / 05</span>
        <span class="kicker-label">衢州实景 · 出片机位赏析</span>
      </div>
      <div class="mini-host">{host_img}<span>{persona}</span></div>
    </div>
    <div class="headline-row">
      <div>
        <h2>手机直出也好看的实景打卡点</h2>
        <p>实景来自衢州本地授权素材库 · 蓝调时刻与清幽古建最出片</p>
      </div>
      <div class="seal-vertical">衢有礼</div>
    </div>
    <div class="gallery">
      {_photo_card(first, True)}
      {_photo_card(second, False)}
    </div>
    <div class="bottom-note">
      <span>穿搭建议：浅色新中式 / 宋韵素雅色系与古城灯火最搭</span>
      <span>左滑看鲜辣美食与辣度分级 →</span>
    </div>
  </div>
</body></html>"""


def _render_slide_04_food(plan: dict[str, Any], portrait_uri: str) -> str:
    persona = html.escape(plan["persona_name"])
    host_img = f'<img src="{portrait_uri}" alt="{persona}"/>' if portrait_uri else ""

    mosaic_html = []
    for photo in plan["food_photos"][:3]:
        uri = _safe_uri(photo.get("media_path"))
        mosaic_html.append(
            f"""
            <div class="food-thumb">
              <img src="{uri}" alt="{html.escape(photo['title'])}"/>
              <span>{html.escape(photo['title'])}</span>
            </div>"""
        )

    dish_rows = []
    level_class = {"mild": "lv-mild", "medium": "lv-med", "cool": "lv-cool"}
    for idx, food in enumerate(plan["food_cards"][:3], start=1):
        cls = level_class.get(food.get("spice_level", "medium"), "lv-med")
        dish_rows.append(
            f"""
            <article class="dish-card">
              <div class="dish-idx">0{idx}</div>
              <div class="dish-main">
                <div class="dish-head">
                  <h3>{html.escape(food['name'])}</h3>
                  <span class="spice-pill {cls}">{html.escape(food['spice'])}</span>
                </div>
                <p>{html.escape(food['detail'])}</p>
              </div>
            </article>"""
        )

    return f"""<!doctype html>
<html lang="zh-CN">
<head><meta charset="utf-8"/><style>
  {_common_css()}
  .wrap {{
    position: relative;
    z-index: 2;
    height: 100%;
    padding: 56px 56px 52px;
    display: flex;
    flex-direction: column;
    gap: 22px;
  }}
  .food-hero-title h2 {{
    font-family: {_FONT_SERIF};
    font-size: 56px;
    color: #1A2B29;
    letter-spacing: 2px;
  }}
  .food-hero-title p {{
    margin-top: 6px;
    font-size: 23px;
    color: #6B4D38;
  }}
  .mosaic {{
    display: grid;
    grid-template-columns: repeat(3, 1fr);
    gap: 16px;
    height: 290px;
  }}
  .food-thumb {{
    position: relative;
    border-radius: 22px;
    overflow: hidden;
    border: 2px solid rgba(201,154,78,0.35);
    box-shadow: 0 12px 26px rgba(24,41,39,0.09);
  }}
  .food-thumb img {{
    width: 100%;
    height: 100%;
    object-fit: cover;
    display: block;
  }}
  .food-thumb span {{
    position: absolute;
    left: 12px;
    right: 12px;
    bottom: 12px;
    padding: 7px 12px;
    border-radius: 12px;
    background: rgba(16,38,36,0.82);
    color: #FAF6EE;
    font-size: 19px;
    font-weight: 600;
    text-align: center;
  }}
  .spice-meter {{
    display: grid;
    grid-template-columns: repeat(3, 1fr);
    gap: 12px;
    padding: 16px 18px;
    border-radius: 20px;
    background: #FFFFFF;
    border: 1.5px solid rgba(184,59,42,0.18);
  }}
  .meter-step {{
    display: flex;
    flex-direction: column;
    gap: 4px;
    padding: 10px 14px;
    border-radius: 14px;
  }}
  .meter-step strong {{ font-size: 21px; }}
  .meter-step span {{ font-size: 17px; opacity: 0.85; }}
  .m-mild {{ background: #FFF5E6; color: #9C5A14; }}
  .m-hot {{ background: #FDECE9; color: #A62F20; }}
  .m-cool {{ background: #EAF5F1; color: #19564D; }}
  .dishes {{
    flex: 1;
    display: flex;
    flex-direction: column;
    justify-content: space-between;
    gap: 16px;
  }}
  .dish-card {{
    flex: 1;
    display: flex;
    align-items: center;
    gap: 20px;
    padding: 20px 24px;
    border-radius: 22px;
    background: #FFFFFF;
    border: 1.5px solid rgba(28,61,58,0.12);
    box-shadow: 0 10px 24px rgba(24,41,39,0.05);
  }}
  .dish-idx {{
    width: 62px;
    height: 62px;
    border-radius: 18px;
    background: #1C3D3A;
    color: #F3D9A4;
    display: flex;
    align-items: center;
    justify-content: center;
    font-family: {_FONT_SERIF};
    font-size: 28px;
    font-weight: 700;
    flex-shrink: 0;
  }}
  .dish-main {{ flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 8px; }}
  .dish-head {{ display: flex; align-items: center; justify-content: space-between; gap: 12px; flex-wrap: wrap; }}
  .dish-head h3 {{ font-family: {_FONT_SERIF}; font-size: 31px; color: #152D2B; }}
  .spice-pill {{
    padding: 5px 14px;
    border-radius: 999px;
    font-size: 17px;
    font-weight: 700;
    white-space: nowrap;
  }}
  .lv-mild {{ background: #FFF3DE; color: #9C5A14; }}
  .lv-med {{ background: #FCE8E4; color: #B83B2A; }}
  .lv-cool {{ background: #E6F4F0; color: #1C5A50; }}
  .dish-main p {{ font-size: 22px; line-height: 1.45; color: #3D514E; }}
  .food-footer {{
    padding: 16px 22px;
    border-radius: 18px;
    background: #EFE7D7;
    color: #463726;
    font-size: 20px;
    display: flex;
    justify-content: space-between;
    align-items: center;
  }}
  .food-footer strong {{ color: #B83B2A; }}
</style></head>
<body class="paper-bg">
  <div class="page-frame"></div>
  <div class="wrap">
    <div class="slide-header">
      <div class="kicker-row">
        <span class="page-pill">04 / 05</span>
        <span class="kicker-label">浙西辣都 · 鲜辣美食与辣度指南</span>
      </div>
      <div class="mini-host">{host_img}<span>{persona}</span></div>
    </div>
    <div class="food-hero-title">
      <h2>鲜辣不燥，吃前先看辣度搭子</h2>
      <p>外地朋友放心冲：从微辣起步，一口冰镇双柚汁立刻回甘</p>
    </div>
    <div class="mosaic">{''.join(mosaic_html)}</div>
    <div class="spice-meter">
      <div class="meter-step m-mild"><strong>微辣入门</strong><span>烤饼 · 搁袋饼 · 鲜香微麻</span></div>
      <div class="meter-step m-hot"><strong>鲜辣地道</strong><span>三头一掌 · 卤香越啃越上头</span></div>
      <div class="meter-step m-cool"><strong>解辣搭子</strong><span>常山双柚汁 · 薄荷水晶糕</span></div>
    </div>
    <div class="dishes">{''.join(dish_rows)}</div>
    <div class="food-footer">
      <span><strong>小礼点单口诀</strong>：先选微辣尝鲜，多人同行每样少点一份多尝品类</span>
      <span>左滑领清单 →</span>
    </div>
  </div>
</body></html>"""


def _render_slide_05_tips(plan: dict[str, Any], portrait_uri: str) -> str:
    persona = html.escape(plan["persona_name"])
    slogan = html.escape(plan["brand_slogan"])
    cta = html.escape(plan["cta"])
    host_img = f'<img src="{portrait_uri}" alt="{persona}"/>' if portrait_uri else ""

    tips_html = []
    for idx, tip in enumerate(plan["tips"][:4], start=1):
        tips_html.append(
            f"""
            <div class="tip-row">
              <div class="tip-num">0{idx}</div>
              <div class="tip-content">
                <span class="tip-tag">{html.escape(tip['tag'])}</span>
                <p>{html.escape(tip['text'])}</p>
              </div>
            </div>"""
        )

    tags_html = "".join(
        f'<span class="end-tag">#{html.escape(tag)}</span>' for tag in plan["hashtags"][:6]
    )

    return f"""<!doctype html>
<html lang="zh-CN">
<head><meta charset="utf-8"/><style>
  {_common_css()}
  .wrap {{
    position: relative;
    z-index: 2;
    height: 100%;
    padding: 54px 56px 48px;
    display: flex;
    flex-direction: column;
    gap: 22px;
  }}
  .hero-card {{
    display: grid;
    grid-template-columns: 230px 1fr;
    gap: 28px;
    align-items: center;
    padding: 28px 32px;
    border-radius: 28px;
    background: linear-gradient(135deg, #132C2A 0%, #1C3D3A 62%, #244F4A 100%);
    color: #FAF6EE;
    box-shadow: 0 18px 40px rgba(19,44,42,0.20);
    position: relative;
    overflow: hidden;
  }}
  .arch-portrait {{
    width: 220px;
    height: 278px;
    border-radius: 110px 110px 22px 22px;
    overflow: hidden;
    border: 3px solid #C99A4E;
    box-shadow: 0 12px 28px rgba(0,0,0,0.32);
  }}
  .arch-portrait img {{
    width: 100%;
    height: 100%;
    object-fit: cover;
    object-position: center 14%;
    display: block;
  }}
  .hero-copy {{ display: flex; flex-direction: column; gap: 14px; }}
  .hero-badge {{
    align-self: flex-start;
    padding: 6px 16px;
    border-radius: 999px;
    background: rgba(184,59,42,0.92);
    color: #FAF6EE;
    font-size: 18px;
    font-weight: 700;
    letter-spacing: 2px;
  }}
  .hero-copy h2 {{
    font-family: {_FONT_SERIF};
    font-size: 46px;
    line-height: 1.2;
    color: #FFFDF8;
  }}
  .hero-quote {{
    font-size: 24px;
    line-height: 1.5;
    color: #F0DFBC;
  }}
  .checklist {{
    flex: 1;
    display: flex;
    flex-direction: column;
    justify-content: space-between;
    gap: 14px;
  }}
  .tip-row {{
    flex: 1;
    display: flex;
    align-items: center;
    gap: 18px;
    padding: 18px 22px;
    border-radius: 20px;
    background: #FFFFFF;
    border: 1.5px solid rgba(28,61,58,0.12);
  }}
  .tip-num {{
    width: 52px;
    height: 52px;
    border-radius: 14px;
    background: #EDF4F2;
    color: #1C3D3A;
    font-family: {_FONT_SERIF};
    font-size: 24px;
    font-weight: 700;
    display: flex;
    align-items: center;
    justify-content: center;
    flex-shrink: 0;
  }}
  .tip-content {{ display: flex; flex-direction: column; gap: 5px; min-width: 0; }}
  .tip-tag {{
    align-self: flex-start;
    padding: 3px 12px;
    border-radius: 999px;
    background: #FBF1DF;
    color: #8C5E1F;
    font-size: 16px;
    font-weight: 700;
  }}
  .tip-content p {{
    font-size: 21px;
    line-height: 1.44;
    color: #243735;
  }}
  .tags-panel {{
    display: flex;
    flex-wrap: wrap;
    gap: 10px;
  }}
  .end-tag {{
    padding: 8px 18px;
    border-radius: 999px;
    background: #EAF2F0;
    color: #1C3D3A;
    font-size: 20px;
    font-weight: 600;
  }}
  .compliance-foot {{
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding-top: 12px;
    border-top: 1px solid rgba(28,61,58,0.14);
    font-size: 17px;
    color: #677673;
  }}
</style></head>
<body class="paper-bg">
  <div class="page-frame"></div>
  <div class="wrap">
    <div class="slide-header">
      <div class="kicker-row">
        <span class="page-pill">05 / 05</span>
        <span class="kicker-label">行前必看 · 收藏直接抄作业</span>
      </div>
      <div class="seal-vertical" style="writing-mode:horizontal-tb;padding:7px 16px;">{slogan}</div>
    </div>
    <section class="hero-card">
      <div class="arch-portrait">{host_img}</div>
      <div class="hero-copy">
        <span class="hero-badge">衢州文旅 AI 首席礼遇官 · {persona}</span>
        <h2>行作揖礼，迎天下客</h2>
        <div class="hero-quote">“{cta}”</div>
      </div>
    </section>
    <section class="checklist">{''.join(tips_html)}</section>
    <div class="tags-panel">{tags_html}</div>
    <footer class="compliance-foot">
      <span>AI数字人辅助生成 · 实景图片均含 CC 署名溯源</span>
      <span>保存整套图文 · 去小红书一键发笔记</span>
    </footer>
  </div>
</body></html>"""


def render_slide_html(role: str, plan: dict[str, Any], portrait_uri: str) -> str:
    if role == "cover":
        return _render_slide_01_cover(plan, portrait_uri)
    if role == "route":
        return _render_slide_02_route(plan, portrait_uri)
    if role == "spots":
        return _render_slide_03_spots(plan, portrait_uri)
    if role == "food":
        return _render_slide_04_food(plan, portrait_uri)
    if role == "tips":
        return _render_slide_05_tips(plan, portrait_uri)
    raise ValueError(f"未知套图页角色: {role}")


def _slide_title_and_scenes(role: str, plan: dict[str, Any]) -> tuple[str, list[str]]:
    if role == "cover":
        hero = plan.get("hero_scene")
        return plan["headline"], [str(hero["id"])] if hero and hero.get("id") else []
    if role == "route":
        return "必逛动线手账", [s["scene_id"] for s in plan["route_stops"] if s.get("scene_id")]
    if role == "spots":
        return "出片实景机位", [s["scene_id"] for s in plan["spot_cards"] if s.get("scene_id")]
    if role == "food":
        return "鲜辣美食与辣度指南", [p["scene_id"] for p in plan["food_photos"] if p.get("scene_id")]
    return "行前贴士与合规清单", []


def render_xhs_carousel(
    pack: CampaignPack,
    script: PlatformScript,
    output_dir: Path,
    edge_browser_path: str,
    portrait_path: Path | None = None,
    root: Path = PROJECT_ROOT,
) -> dict[str, Any]:
    """将小红书文案与衢州实景库合成为 5 张 3:4（1080x1440）小红书种草套图。"""
    output_dir.mkdir(parents=True, exist_ok=True)
    plan = build_carousel_plan(pack=pack, script=script, root=root)
    if portrait_path is None:
        candidate = root / "assets" / "avatar" / "quyouli_real.png"
        portrait_path = candidate if candidate.is_file() else None
    portrait_uri = _safe_uri(portrait_path)

    tasks: list[tuple[int, str, str, Path, str]] = []
    for idx, (role, label, filename) in enumerate(SLIDE_SPECS, start=1):
        page_html = render_slide_html(role, plan, portrait_uri)
        tasks.append((idx, role, label, output_dir / filename, page_html))

    def _render_one(task: tuple[int, str, str, Path, str]) -> dict[str, Any]:
        idx, role, label, png_path, page_html = task
        _render_html_to_png(
            html_content=page_html,
            output_png=png_path,
            width=CAROUSEL_WIDTH,
            height=CAROUSEL_HEIGHT,
            edge_browser_path=edge_browser_path,
        )
        title, scene_ids = _slide_title_and_scenes(role, plan)
        return {
            "index": idx,
            "role": role,
            "label": label,
            "title": title,
            "filename": png_path.name,
            "path": str(png_path),
            "scene_ids": scene_ids,
        }

    with ThreadPoolExecutor(max_workers=2) as pool:
        slides = list(pool.map(_render_one, tasks))
    slides.sort(key=lambda item: item["index"])

    manifest = {
        "campaign_id": pack.campaign_id,
        "platform": script.platform,
        "topic_id": pack.topic_id,
        "topic_title": pack.topic_title,
        "aspect_ratio": CAROUSEL_ASPECT_RATIO,
        "resolution": CAROUSEL_RESOLUTION,
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "slides": [
            {
                "index": s["index"],
                "role": s["role"],
                "label": s["label"],
                "title": s["title"],
                "filename": s["filename"],
                "scene_ids": s["scene_ids"],
            }
            for s in slides
        ],
    }
    manifest_path = output_dir / "carousel_manifest.json"
    tmp_manifest = output_dir / "carousel_manifest.json.tmp"
    tmp_manifest.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp_manifest.replace(manifest_path)

    return {
        "carousel_dir": str(output_dir),
        "manifest_path": str(manifest_path),
        "slides": slides,
    }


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
