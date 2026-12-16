"""Offline six-channel drafts: structured practical travel guides for built-in topics,
with strict no-hallucination boundaries for custom briefs.
"""
from typing import Any

from quzhou_ip.campaign_angles import ANGLES, CUSTOM_DETAILS, Angle
from quzhou_ip.models import PlatformScript, TopicInfo


VIDEO_CHANNELS = {"douyin", "xiaohongshu", "shipinhao", "bilibili"}
DISCLOSURE = "（AI数字人辅助生成）"


def estimate_seconds(text: str) -> int:
    return max(12, round(sum(not ch.isspace() for ch in text) / 3.8))


def custom_angle(brief: str) -> Angle:
    matches = sorted((key for key in CUSTOM_DETAILS if key in brief), key=brief.index)
    if matches:
        subject = matches[0] if matches[0].startswith("衢州") else f"衢州{matches[0]}"
    else:
        subject = "衢州旅行"
    points = tuple((key, CUSTOM_DETAILS[key]) for key in matches[:3]) or (
        ("选一个地点", "先选一个想带大家去的地方，别急着把行程排满。"),
        ("留一个镜头", "找一处能拍到的细节，再想想它能回答游客的哪个问题。"),
    )
    return Angle(
        subject, f"{subject}随手记",
        (f"{subject}，先看什么？", f"{subject}｜先挑一个看点", f"和同行人聊聊{subject}",
         f"{subject}：从一个实景细节看起", f"准备去{subject}，先看些什么？", f"说起{subject}，你先想到什么？"),
        points, (), "开放、拍摄要求或活动安排，出发前请查相关场馆、主办方或衢州文旅公告。",
        "你想先带同行的人看看什么？", ("衢州旅行", "南孔圣地衢州有礼"),
        "先从简报指定的地点确认实景；未核实的活动、优惠和行程不写进发布稿。",
    )


def _route_summary(topic: TopicInfo) -> str:
    if not topic.itinerary:
        return ""
    return " → ".join(stop.spot for stop in topic.itinerary)


def _format_xhs_guide(angle: Angle, topic: TopicInfo, cta: str) -> str:
    has_structured_guide = bool(topic.itinerary)
    opener = f"准备去{angle.place}？这份实用攻略先收好：" if has_structured_guide else f"准备去{angle.place}？先收好这几个看点："
    blocks: list[str] = [opener]

    meta_bits = [bit for bit in (topic.region, topic.duration_label, topic.season if has_structured_guide else "") if bit]
    if meta_bits:
        blocks.append(f"📍 区域与节奏：{' ｜ '.join(meta_bits)}")

    blocks.append("\n".join(
        f"{i}. {label}：{text}" for i, (label, text) in enumerate(angle.points, start=1)
    ))

    if topic.itinerary:
        timeline_lines = ["【动线时间表】"]
        for stop in topic.itinerary:
            tip_suffix = f"（{stop.tip}）" if stop.tip else ""
            timeline_lines.append(f"- {stop.time_slot} {stop.spot}：{stop.activity}{tip_suffix}")
        blocks.append("\n".join(timeline_lines))

    if topic.food_pairings or topic.spice_guide:
        food_lines = ["【吃喝与辣度提示】"]
        if topic.food_pairings:
            food_lines.append(f"推荐风味：{'；'.join(topic.food_pairings[:3])}")
        if topic.spice_guide:
            food_lines.append(f"辣度提示：{topic.spice_guide}")
        blocks.append("\n".join(food_lines))

    if topic.transport_note or topic.pitfall_tips:
        tip_lines = ["【交通与避坑贴士】"]
        if topic.transport_note:
            tip_lines.append(f"交通衔接：{topic.transport_note}")
        for idx, pitfall in enumerate(topic.pitfall_tips, start=1):
            tip_lines.append(f"避坑{idx}：{pitfall}")
        tip_lines.append(f"小礼提醒：{angle.tip}")
        blocks.append("\n".join(tip_lines))
    else:
        blocks.append(angle.tip)

    blocks.append(cta)
    return "\n\n".join(blocks)


def _format_wechat_guide(angle: Angle, topic: TopicInfo, first: tuple[str, str], rest: list[tuple[str, str]], cta: str) -> str:
    blocks: list[str] = [
        f"如果你准备和家人或朋友去{angle.place}，不必把每处都排进同一天。小礼把可以一起看的细节写在这里。"
    ]

    if topic.itinerary or topic.region or topic.duration_label:
        overview_items = []
        if topic.region:
            overview_items.append(f"- **覆盖区域**：{topic.region}")
        if topic.duration_label:
            overview_items.append(f"- **建议时长**：{topic.duration_label}（{topic.season}）")
        if topic.audience:
            overview_items.append(f"- **适合人群**：{topic.audience}")
        if topic.transport_note:
            overview_items.append(f"- **交通衔接**：{topic.transport_note}")
        if topic.budget_note:
            overview_items.append(f"- **预算与节奏**：{topic.budget_note}")
        if overview_items:
            blocks.append("## 行程速览\n\n" + "\n".join(overview_items))

    blocks.append(f"## 第一眼，留意什么？\n\n{first[1]}")

    if topic.itinerary:
        rows = [
            "| 时段 | 点位 | 怎么逛 | 小贴士 |",
            "| --- | --- | --- | --- |",
            *(
                f"| {stop.time_slot} | {stop.spot} | {stop.activity} | {stop.tip or '按同行节奏慢游'} |"
                for stop in topic.itinerary
            ),
        ]
        blocks.append("## 动线时间表\n\n" + "\n".join(rows))

    if rest:
        blocks.append("## 同行的人还想看什么？\n\n" + "\n\n".join(
            f"**{label}**：{text}" for label, text in rest
        ))

    if topic.food_pairings or topic.spice_guide:
        food_parts = []
        if topic.food_pairings:
            food_parts.append("\n".join(f"- {item}" for item in topic.food_pairings))
        if topic.spice_guide:
            food_parts.append(f"**辣度提示**：{topic.spice_guide}")
        blocks.append("## 沿途风味与辣度建议\n\n" + "\n\n".join(food_parts))

    check_lines = [angle.tip]
    for pitfall in topic.pitfall_tips:
        check_lines.append(f"- {pitfall}")
    blocks.append("## 出发前要核对什么？\n\n" + "\n".join(check_lines))
    blocks.append(cta)
    return "\n\n".join(blocks)


def render_template(
    channel: str, config: dict[str, Any], topic: TopicInfo, schedule: dict[str, str], *, brief: str | None,
) -> PlatformScript:
    angle = custom_angle(brief) if brief else ANGLES.get(topic.id)
    if angle is None:
        angle = custom_angle(topic.title)
    dy, red, wx, bili, article, wb = angle.hooks
    first, *rest = angle.points
    points = [text for _, text in angle.points]
    route = _route_summary(topic)

    if channel == "douyin":
        title = dy
        cta = angle.invitation
        lines = [dy, "见面有礼，我是小礼。", *points, cta]
        dy_parts = [f"{dy}\n{points[0]}"]
        if route:
            dy_parts.append(f"顺路动线（{topic.duration_label or '推荐节奏'}）：{route}")
        if topic.spice_guide:
            dy_parts.append(f"吃喝贴士：{topic.spice_guide}")
        dy_parts.append(cta)
        body = "\n\n".join(dy_parts)
    elif channel == "xiaohongshu":
        title = red
        cta = "先收好这几个看点，下次和同行人慢慢挑。"
        lines = [red if red.endswith("？") else f"{red}。", *points, cta]
        body = _format_xhs_guide(angle, topic, cta)
    elif channel == "shipinhao":
        title = wx
        cta = "把这段留给想和你一起逛衢州的人吧。"
        scene_intro, scene_close = angle.companion
        lines = [f"{wx}。", scene_intro or "同行的人走得慢一点，也有时间看看身边。", *points,
                 scene_close or "作个揖，下次见面，小礼再给你们带路。", cta]
        wx_parts = [f"{wx}。\n{scene_intro or points[0]}"]
        if route:
            wx_parts.append(f"慢游动线参考：{route}")
        if topic.transport_note:
            wx_parts.append(f"出行提示：{topic.transport_note}")
        wx_parts.append(cta)
        body = "\n\n".join(wx_parts)
    elif channel == "bilibili":
        title = bili
        cta = "弹幕里说说，你会把镜头对准哪里？"
        detail_intro, detail_closeup, detail_context = angle.analysis
        lines = [bili if bili.endswith("？") else f"{bili}。",
                 detail_intro or "我是小礼，先不急着下结论，咱们从画面找线索。",
                 detail_closeup or points[0], detail_context or "同一个地方，远看轮廓，近看纹理。",
                 *points[1:], cta]
        sections = "\n".join(f"{i:02d}｜{label}" for i, (label, _) in enumerate(angle.points, start=1))
        bili_parts = [f"{bili}\n先看画面，再说能从画面确认什么。", f"本期看点\n{sections}"]
        if route:
            bili_parts.append(f"实景动线参考\n{route}")
        bili_parts.append(cta)
        body = "\n\n".join(bili_parts)
    elif channel == "wechat_mp":
        title = article
        cta = "出发前，把想看的一处和同行人商量好。"
        lines = [f"想带家人去{angle.place}，先挑一处慢慢看。"]
        body = _format_wechat_guide(angle, topic, first, rest, cta)
    elif channel == "weibo":
        title = wb
        cta = angle.invitation
        lines = [wb]
        wb_lines = [wb, points[0]]
        if route:
            prefix = f"{topic.region}·{topic.duration_label}" if topic.region and topic.duration_label else "顺路动线"
            wb_lines.append(f"【{prefix}】{route}")
        body = "\n".join(wb_lines) + f"\n\n{' '.join(f'#{tag}#' for tag in angle.tags[:2])}"
    else:
        raise ValueError(f"没有为平台 {channel!r} 配置本地稿件模板")

    storyboard = []
    if angle.scenes:
        storyboard.append({"segment": "实景取材", "visual": "先给实景，再请小礼作揖或摊掌讲解" if channel in VIDEO_CHANNELS else "图文按观察顺序选图",
                           "broll": " → ".join(angle.scenes)})
    if angle.pickup:
        storyboard.append({"segment": "补拍与核对", "visual": "不以相似画面代替", "broll": angle.pickup})
    spoken = "\n".join(lines)
    return PlatformScript(
        platform=channel, platform_label=config["label"], aspect_ratio=config["aspect_ratio"], resolution=config["resolution"],
        title=title[:config["title_max_len"]], cover_headline=angle.cover, cover_subheadline=title[:24],
        spoken_script=spoken, caption_body=f"{body}\n\n{DISCLOSURE}", hashtags=list(angle.tags[:config["hashtag_count"]]), cta=cta,
        estimated_duration_sec=estimate_seconds(spoken), storyboard=storyboard,
        publish_channel=config.get("publish_channel", ""), scheduled_time=schedule.get(channel, "19:00"),
    )
