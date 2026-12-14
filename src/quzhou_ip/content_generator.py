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
    load_knowledge,
    load_persona,
    load_platforms,
    load_runtime,
)
from quzhou_ip.marketing import marketing_brief
from quzhou_ip.studio_ai import StudioAI, rewrite
from quzhou_ip.models import CampaignPack, PlatformScript, SpotInfo, TopicInfo


def build_custom_topic(custom_brief: str, topic_id: str = "custom_topic") -> TopicInfo:
    clean_brief = custom_brief.strip()
    is_food = any(k in clean_brief for k in ("辣", "鸭头", "烤饼", "双柚汁", "美食", "吃", "夜宵", "早市"))
    is_scenic = any(k in clean_brief for k in ("江郎山", "烂柯", "围棋", "丹霞", "登山", "廿八都", "龙游", "开化"))
    if is_food:
        category = "美食种草"
        spots = [
            SpotInfo(name="马站底美食街", highlight="地道炭水与夜宵聚集地，一条老街吃遍鲜辣衢州"),
            SpotInfo(name="衢州古城·水亭门", highlight="边逛千年城楼灯火边打卡老店卤味与手作甜品"),
            SpotInfo(name="松园菜场与老城区早市", highlight="炭炉烤饼、搁袋饼与龙游发糕热气腾腾出炉"),
        ]
        foods = ["衢州三头一掌（微辣友好）", "炭炉现烤衢州烤饼", "冰镇常山双柚汁"]
    elif is_scenic:
        category = "自然山水与围棋文化"
        spots = [
            SpotInfo(name="烂柯山（世界围棋圣地）", highlight="打卡天生石梁与观棋烂柯千年典故"),
            SpotInfo(name="江郎山（世界自然遗产）", highlight="仰望三爿丹霞巨石，一线天徒步震撼出片"),
            SpotInfo(name="廿八都古镇", highlight="青石板古巷与清代老宅交织，现尝热乎铜锣糕"),
        ]
        foods = ["廿八都铜锣糕", "江山白鹅与山野笋干煲", "冰镇常山双柚汁"]
    else:
        category = "定制专题"
        spots = [
            SpotInfo(name="衢州古城·水亭门", highlight="千年儒风与夜晚灯火交织，新中式拍照很出片"),
            SpotInfo(name="孔氏南宗家庙", highlight="打卡「南孔圣地·衢州有礼」文化核心地标"),
            SpotInfo(name="鲜辣老街寻味", highlight="一站式尝遍衢州鸭头、炭炉烤饼与常山双柚汁"),
        ]
        foods = ["衢州三头一掌（微辣友好）", "炭炉现烤衢州烤饼", "冰镇常山双柚汁"]

    return TopicInfo(
        id=topic_id,
        title=clean_brief[:28],
        category=category,
        season="当季",
        audience="全国及江浙沪游客",
        hook=f"江浙沪宝藏小城衢州又放大招啦！{clean_brief}，跟着衢有礼一次逛明白！",
        key_spots=spots,
        food_pairings=foods,
        practical_tips=[
            "高铁直达衢州站，打车进古城仅十余分钟",
            "具体景区免费开放政策与预约时间以「衢州文旅」官方最新公告为准",
        ],
        hashtags=["南孔圣地衢州有礼", "衢州旅游", "鲜辣衢州", "江浙沪周末游", "衢州攻略", "宝藏小城"],
    )


def _estimate_seconds(spoken_text: str) -> int:
    char_count = len([ch for ch in spoken_text if not ch.isspace()])
    return max(12, round(char_count / 3.8))


def _join_spots_fit(spots: list[SpotInfo], max_chars: int = 16) -> str:
    picked: list[str] = []
    for spot in spots:
        candidate = "、".join([*picked, spot.name])
        if picked and len(candidate) > max_chars:
            break
        picked.append(spot.name)
    return "、".join(picked) if picked else "水亭门古城"


def _short_headline(title: str, max_chars: int = 14) -> str:
    if len(title) <= max_chars:
        return title
    head = title.split("：")[0].split("｜")[0].strip()
    return head if len(head) <= max_chars else head[:max_chars]


def _build_storyboard(topic: TopicInfo, platform: str) -> list[dict[str, str]]:
    spots = topic.key_spots
    first_spot = spots[0].name if len(spots) > 0 else "水亭门古城"
    second_spot = spots[1].name if len(spots) > 1 else "烂柯山"
    food = topic.food_pairings[0] if topic.food_pairings else "衢州三头一掌"
    return [
        {
            "segment": "0-4秒 黄金钩子",
            "visual": "数字人「衢有礼」正面行作揖礼 + 顶部「南孔圣地·衢州有礼」角标弹出",
            "broll": f"{first_spot}航拍/灯火快切",
        },
        {
            "segment": "4-18秒 核心地标种草",
            "visual": "数字人画中画/半身讲解 + 景点关键词花字卡片",
            "broll": f"{first_spot}、{second_spot}实景空镜轮播",
        },
        {
            "segment": "18-32秒 美食与避坑干货",
            "visual": "数字人切换轻快语气介绍鲜辣美食与辣度贴士",
            "broll": f"{food}特写 + 炭炉烤饼出炉 + 双柚汁解辣镜头",
        },
        {
            "segment": "结尾 收口引导互动",
            "visual": f"数字人微笑作揖收尾 + {platform}专属引导贴片（收藏/转发/关注）",
            "broll": "衢州古城夜景远景 + 「南孔圣地·衢州有礼」落版",
        },
    ]


def _build_douyin_spoken_script(topic: TopicInfo, name: str, cta: str) -> str:
    first_spot = topic.key_spots[0] if topic.key_spots else SpotInfo(name="水亭门古城", highlight="夜游很出片")
    second_spot = topic.key_spots[1] if len(topic.key_spots) > 1 else first_spot
    primary_food = topic.food_pairings[0] if topic.food_pairings else "衢州三头一掌"

    if topic.id == "xianla_food_tour" or "美食" in topic.category:
        return (
            f"作揖有礼啦！我是衢州文旅推荐官{name}。"
            f"总有人以为浙江只有清甜江南，来到衢州这座「浙西辣都」，味蕾立刻被重新定义！"
            f"清晨先钻进老城区早市和松园菜场，趁热咬一口刚出炭炉的衢州烤饼，外酥里香满口梅干菜肉汁；"
            f"夜幕降临直奔马站底美食街，老店现卤的三头一掌鲜辣入骨，微辣起步就越啃越上头，"
            f"再猛灌一口冰镇常山双柚汁清爽解辣，这才是江浙沪最过瘾的周末碳水江湖！"
            f"出行前记得留意衢州文旅官方公告。南孔圣地，衢州有礼，{cta}"
        )
    if topic.id == "lanke_go_mountain" or "围棋" in topic.category or "山水" in topic.category:
        return (
            f"作揖有礼啦！我是衢州文旅推荐官{name}，你们看我发髻上的围棋玉簪，就源自衢州烂柯山。"
            f"「山中方一日，世上已千年」的烂柯奇观就在眼前，穿过天生石梁仿佛步入东方仙侠画卷；"
            f"第二天把脚步交给江郎山，仰望三爿丹霞巨石拔地而起，挑战一线天每一步都是武侠大片；"
            f"下山拐进廿八都古镇，在青石板老巷尝一块热乎香甜的铜锣糕，配一瓶常山双柚汁正好解乏。"
            f"全球免费游衢州等惠民开放日程以衢州文旅官方公告为准。南孔圣地，衢州有礼，{cta}"
        )
    if topic.id == "longyou_kaihua_art" or "奇观" in topic.category or "艺术" in topic.category:
        return (
            f"作揖有礼啦！我是衢州文旅推荐官{name}。"
            f"如果你已经逛腻了人挤人的热门古镇，这条衢州小众 5A 慢游线一定会让你眼前一亮。"
            f"先走进被誉为地下千年未解之谜的龙游石窟，看巨型石室规整凿痕，洞内常年恒温超适合亲子研学；"
            f"午后去龙游民居苑慢拍徽派老宅，再奔赴开化根宫佛国，看巨木化作震撼艺术殿堂；"
            f"路上别错过松软清甜的龙游发糕和开化清水鱼。"
            f"具体惠民开放政策请以衢州文旅官方公告为准。南孔圣地，衢州有礼，{cta}"
        )
    if topic.id == "ancient_city_night" or "夜游" in topic.category:
        return (
            f"作揖有礼啦！我是衢州文旅推荐官{name}。"
            f"{topic.hook}"
            f"下午四点先走进{first_spot.name}，在古柏红墙间静听八百年南孔儒风；"
            f"待天色步入蓝调，水亭门城楼与老巷花灯次第亮起，顺着古城墙步道慢逛北门街，穿一袭新中式随手都是大片；"
            f"逛饿了就近点一份现卤三头一掌，配冰镇常山双柚汁，把文化与烟火一次收入囊中。"
            f"惠民免费开放时间以衢州文旅官方公告为准。南孔圣地，衢州有礼，{cta}"
        )
    return (
        f"作揖有礼啦！我是衢州文旅推荐官{name}。"
        f"{topic.hook}"
        f"行程小礼帮你顺好了：先去{first_spot.name}感受核心看点，再去{second_spot.name}沉浸慢逛；"
        f"地道风味锁定{primary_food}，微辣友好，配冰镇常山双柚汁最解辣！"
        f"惠民免费开放时间以衢州文旅官方公告为准。南孔圣地，衢州有礼，{cta}"
    )


def _build_xiaohongshu_spoken_script(topic: TopicInfo, name: str, spots_detail: str, foods_text: str, cta: str) -> str:
    if topic.id == "xianla_food_tour" or "美食" in topic.category:
        return (
            f"姐妹们作揖有礼啦，我是你们的衢州吃货向导{name}！"
            f"高铁一小时杀到浙西辣都，24 小时从早市炭炉烤饼一路吃到马站底深夜卤味有多爽？"
            f"攻略直接抄：{spots_detail}。"
            f"三头一掌记得先选微辣，配上冰镇常山双柚汁或薄荷水晶糕，鲜香过瘾又不呛口！{cta}"
        )
    if topic.id == "lanke_go_mountain" or "围棋" in topic.category or "山水" in topic.category:
        return (
            f"姐妹们作揖有礼啦，我是你们的衢州云导游{name}！"
            f"想拍仙侠感丹霞大片又不想人挤人？这条烂柯山加江郎山两天一晚路线直接封神！"
            f"行程节奏帮你排好：{spots_detail}。"
            f"徒步记得穿防滑鞋，古镇里热乎乎的廿八都铜锣糕和冰镇双柚汁一定要试！"
            f"出发前记得看衢州文旅官方公告确认免费开放日程。{cta}"
        )
    return (
        f"姐妹们作揖有礼啦，我是你们的衢州云导游{name}！"
        f"{topic.hook}"
        f"懒人版直接抄作业：{spots_detail}。"
        f"吃货一定要留肚子给{foods_text}，辣度可以提前跟老板说微辣哦！"
        f"记得提前看衢州文旅官方公告确认免费开放日程。{cta}"
    )


def _render_platform_template(
    platform_key: str,
    platform_cfg: dict[str, Any],
    topic: TopicInfo,
    persona: dict[str, Any],
    knowledge: dict[str, Any],
    schedule_slots: dict[str, str],
) -> PlatformScript:
    name = persona["name"]
    brand = persona["brand_slogan"]
    spots_text = "、".join(spot.name for spot in topic.key_spots)
    spots_short = _join_spots_fit(topic.key_spots, max_chars=16)
    spots_detail = "；".join(f"{spot.name}（{spot.highlight}）" for spot in topic.key_spots)
    foods_text = "、".join(topic.food_pairings)
    tips_text = "；".join(topic.practical_tips)
    policy_note = knowledge.get("policy_highlight", {}).get("disclaimer", "")
    hashtags = topic.hashtags[: int(platform_cfg.get("hashtag_count", 5))]
    tag_line = " ".join(f"#{tag}" for tag in hashtags)
    cta = platform_cfg["cta"]

    if platform_key == "douyin":
        title = f"{topic.title}｜高铁1h直达的宝藏小城"[:30]
        cover_headline = _short_headline(topic.title, max_chars=12)
        cover_subheadline = f"{name}带你玩转{spots_short}"
        spoken_script = _build_douyin_spoken_script(topic=topic, name=name, cta=cta)
        caption_body = (
            f"{topic.hook}\n"
            f"📍 打卡顺序：{spots_text}\n"
            f"🌶️ 必吃清单：{foods_text}\n"
            f"💡 小礼贴士：{tips_text}\n"
            f"👉 {cta}\n{tag_line}"
        )
    elif platform_key == "xiaohongshu":
        title = f"劝你周末去衢州！{topic.title.split('：')[0]}"[:20]
        cover_headline = f"衢州抄作业攻略"
        cover_subheadline = f"{topic.category} · {spots_short}"
        spoken_script = _build_xiaohongshu_spoken_script(
            topic=topic,
            name=name,
            spots_detail=spots_detail,
            foods_text=foods_text,
            cta=cta,
        )
        bullet_spots = "\n".join(
            f"{idx}. **{spot.name}**：{spot.highlight}" for idx, spot in enumerate(topic.key_spots, start=1)
        )
        bullet_foods = "\n".join(f"- {item}" for item in topic.food_pairings)
        bullet_tips = "\n".join(f"- {item}" for item in topic.practical_tips)
        caption_body = (
            f"作揖有礼啦，我是衢州文旅数字人{name}✨\n\n"
            f"{topic.hook}\n\n"
            f"【推荐路线】\n{bullet_spots}\n\n"
            f"【鲜辣必吃】\n{bullet_foods}\n\n"
            f"【避坑与实用贴士】\n{bullet_tips}\n- {policy_note}\n\n"
            f"{cta}\n{tag_line}"
        )
    elif platform_key == "shipinhao":
        title = f"{brand}｜{topic.title}，周末带家人慢游好去处"[:36]
        cover_headline = _short_headline(topic.title, max_chars=12)
        cover_subheadline = f"{brand} · 轻松慢游推荐"
        spoken_script = (
            f"各位贵客安好，我是衢州文旅推荐官{name}，先给您行个作揖礼。"
            f"如果想找一座有文化底蕴、节奏舒缓、交通又方便的城市，衢州一定值得放进清单。"
            f"{knowledge.get('transport_highlight', '')}"
            f"今天推荐的主题是{topic.title}：{spots_detail}。"
            f"游玩之余，尝一尝{foods_text}，鲜香入味，老少皆宜也能选择微辣口味。"
            f"出行前记得查看衢州文旅官方公告了解当期惠民政策。{cta}"
        )
        caption_body = (
            f"行作揖礼，迎天下客。\n"
            f"【本期亮点】{spots_detail}\n"
            f"【地道风味】{foods_text}\n"
            f"【出行提示】{tips_text}；{policy_note}\n"
            f"{cta}\n{tag_line}"
        )
    elif platform_key == "bilibili":
        title = f"【衢州文旅】{topic.title}：一座被低估的南孔古城有多好逛？"[:40]
        cover_headline = f"硬核逛吃衢州"
        cover_subheadline = topic.title if len(topic.title) <= 20 else _short_headline(topic.title, max_chars=18)
        spoken_script = (
            f"哈喽各位观众老爷，作揖有礼啦！我是衢州文旅AI推荐官{name}。"
            f"{topic.hook}"
            f"很多人只知道浙江温婉江南，但衢州藏着全国仅存两座孔氏家庙之一的南孔文脉，还有围棋烂柯传说和实打实的浙西鲜辣江湖。"
            f"今天一条视频讲清{topic.title}：{spots_detail}。"
            f"干饭环节推荐{foods_text}，亲测解辣神器是冰镇常山双柚汁。"
            f"实用信息我都整理在简介和评论区置顶啦，{cta}"
        )
        caption_body = (
            f"本期由衢州文旅AI数字人「{name}」带你深度解锁【{topic.title}】！\n"
            f"⏱️ 内容导览：\n"
            + "\n".join(f"- {spot.name}：{spot.highlight}" for spot in topic.key_spots)
            + f"\n🍜 美食推荐：{foods_text}\n"
            + f"📌 温馨提示：{tips_text}（{policy_note}）\n"
            + f"{cta}\n{tag_line}"
        )
    elif platform_key == "wechat_mp":
        title = f"{brand}｜{topic.title}，一篇看懂交通美食与路线"[:32]
        cover_headline = _short_headline(topic.title, max_chars=14)
        cover_subheadline = f"{brand} · 官方出行指南"
        spoken_script = (
            f"各位贵客安好，我是衢州文旅推荐官{name}。欢迎查收本期《{topic.title}》深度出行手册。"
        )
        spots_md = "\n\n".join(
            f"### {idx}. {spot.name}\n{spot.highlight}。" for idx, spot in enumerate(topic.key_spots, start=1)
        )
        foods_md = "\n".join(f"- **{food}**" for food in topic.food_pairings)
        tips_md = "\n".join(f"- {tip}" for tip in topic.practical_tips)
        caption_body = (
            f"# {title}\n\n"
            f"> 作揖有礼啦！我是衢州文旅 AI 数字人推荐官 **{name}**，带您轻松游遍「{brand}」。\n\n"
            f"## 为什么推荐这条路线\n{topic.hook}\n\n"
            f"{knowledge.get('transport_highlight', '')}\n\n"
            f"## 核心打卡点\n\n{spots_md}\n\n"
            f"## 鲜辣风味清单\n{foods_md}\n\n"
            f"## 出行实用贴士\n{tips_md}\n- {policy_note}\n\n"
            f"---\n*本文由衢州文旅 AI 数字人「{name}」辅助策划生成。{cta}*\n"
        )
    else:  # weibo & fallback
        title = f"#{topic.hashtags[0]}# {topic.title}"[:80]
        cover_headline = _short_headline(topic.title, max_chars=12)
        cover_subheadline = f"{brand} · 今日推荐"
        spoken_script = (
            f"作揖有礼啦，我是{name}！{topic.hook} 必逛{spots_text}，必吃{foods_text}！"
        )
        weibo_tags = " ".join(f"#{tag}#" for tag in hashtags)
        caption_body = (
            f"{weibo_tags} {topic.hook} "
            f"推荐路线：{spots_text}；美食锁定：{foods_text}。"
            f"{cta}（AI数字人「{name}」邀您感受南孔圣地·衢州有礼）"
        )

    return PlatformScript(
        platform=platform_key,
        platform_label=platform_cfg["label"],
        aspect_ratio=platform_cfg["aspect_ratio"],
        resolution=platform_cfg["resolution"],
        title=title,
        cover_headline=cover_headline,
        cover_subheadline=cover_subheadline,
        spoken_script=spoken_script,
        caption_body=caption_body,
        hashtags=hashtags,
        cta=cta,
        estimated_duration_sec=_estimate_seconds(spoken_script),
        storyboard=_build_storyboard(topic, platform_cfg["label"]),
        publish_channel=platform_cfg.get("publish_channel", ""),
        scheduled_time=schedule_slots.get(platform_key, "19:00"),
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
    knowledge = load_knowledge(root=root)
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
        scripts[key] = _render_platform_template(
            platform_key=key,
            platform_cfg=platforms_cfg[key],
            topic=topic,
            persona=persona,
            knowledge=knowledge,
            schedule_slots=schedule_slots,
        )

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
