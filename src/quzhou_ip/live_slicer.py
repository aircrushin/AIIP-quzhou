"""AI 直播切片模式（AI Live Slicer）核心后端引擎。

提供片源发现、内置「衢有礼」水亭门夜游演示直播回放自动合成、
本地上传校验、可解释多维文旅高光分析、以及 FFmpeg + Pillow 批量竖屏引流切片与封面导出。
"""
from __future__ import annotations

import json
import math
import re
import subprocess
import tempfile
import time
import urllib.parse
import uuid
from functools import lru_cache
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFilter, ImageFont

from quzhou_ip import live_highlight_ai

# 品牌配色（与 visual_renderer / film_layers 保持一致）
BRAND_CELADON = (28, 61, 58)        # #1C3D3A 青瓷黛
BRAND_CELADON_DARK = (18, 41, 39)   # #122927 深青夜色
BRAND_CINNABAR = (184, 59, 42)      # #B83B2A 朱砂红
BRAND_GOLD = (201, 154, 78)         # #C99A4E 流金
BRAND_PAPER = (247, 243, 234)       # #F7F3EA 宣纸暖白

DEMO_SOURCE_ID = "demo:quyouli_live_replay"
DEMO_TITLE = "「衢有礼」水亭门夜游带逛直播回放（演示样片）"
DEMO_DURATION_MS = 56_000

ALLOWED_UPLOAD_EXTS = {".mp4", ".mov", ".m4v"}
MAX_UPLOAD_BYTES = 200 * 1024 * 1024  # 200 MB
MAX_EXPORT_SLICES = 12
MIN_SLICE_MS = 500
MAX_BURNED_SUBTITLE_CARDS = 24
AI_TOP_WINDOWS = 8  # windows per chapter sent to the LLM (rule score x context variety)
AI_RERANK_OFF = "off"
AI_RERANK_MODEL = "model"
AI_RERANK_RULES = "rules"

_ID_PATTERN = re.compile(r"[\w-]{1,160}")
_UPLOAD_ID_PATTERN = re.compile(r"[A-Za-z0-9_-]{4,64}")

PLATFORM_LABELS = {
    "douyin": "抖音",
    "xiaohongshu": "小红书",
    "shipinhao": "视频号",
    "bilibili": "B站",
    "wechat_mp": "公众号",
    "weibo": "微博",
}

# ---------------------------------------------------------------------------
# 内置演示直播回放 4 大高光章节字幕（约 56 秒，16 条完整节奏句）
# ---------------------------------------------------------------------------
DEMO_REPLAY_CUES: list[tuple[int, int, str]] = [
    # 章节 1：开场作揖迎客 + 水亭门蓝调城楼机位攻略 (0–14s)
    (200, 3400, "作揖有礼啦！欢迎来到衢有礼水亭门夜游直播间！"),
    (3600, 7000, "第一次来衢州拍古城夜景，千万别只挤在主街人堆里！"),
    (7200, 10600, "推荐城楼西侧蓝调机位，退后三步就能把飞檐灯笼同框。"),
    (10800, 13800, "傍晚六点半亮灯最出片，赶紧收藏这个水亭门打卡点！"),
    # 章节 2：马站底鲜辣鸭头、炭炉烤饼与微辣/双柚汁避坑测评 (14–28s)
    (14400, 17600, "逛完水亭门饿了怎么吃？直接拐进马站底美食街！"),
    (17800, 21200, "衢州必吃三头一掌和鸭头，外地朋友千万别上来就点中辣！"),
    (21400, 24600, "一定要从微辣试起，再配一瓶冰镇双柚汁和现烤炭炉烤饼。"),
    (24800, 27800, "鲜辣过瘾又解腻，最后来碗薄荷水晶糕简直绝配！"),
    # 章节 3：烂柯山围棋传说与孔氏南宗家庙文化故事 (28–42s)
    (28400, 31600, "为什么说衢州是南孔圣地、世界围棋圣地？听小礼讲两句！"),
    (31800, 35200, "白天先逛孔氏南宗家庙，青砖红墙里藏着八百年儒风礼韵。"),
    (35400, 38600, "下午去烂柯山看天生石梁，王质观棋一局千年的传说就在这里。"),
    (38800, 41800, "再顺路去江郎山或龙游石窟，山水人文一天就能串联！"),
    # 章节 4：直播间互动提问与江浙沪周末 2 天 1 晚路线收尾 (42–56s)
    (42400, 45600, "评论区问周末两天一晚够不够玩？江浙沪高铁出发太合适了！"),
    (45800, 49200, "周六上午逛南宗家庙和烂柯山，晚上水亭门夜游配鲜辣鸭头。"),
    (49400, 52600, "周日去廿八都古镇或者开化钱江源，慢悠悠吸氧再返程！"),
    (52800, 55600, "你更想先冲鸭头还是先拍水亭门？评论区告诉小礼，转发给同行搭子！"),
]

# ---------------------------------------------------------------------------
# 多维文旅高光词典
# ---------------------------------------------------------------------------
HOOK_KEYWORDS: dict[str, int] = {
    "作揖": 6,
    "必吃": 7,
    "怎么点": 7,
    "怎么吃": 7,
    "机位": 7,
    "千万别": 8,
    "第一次": 6,
    "推荐": 5,
    "微辣": 6,
    "周末": 5,
    "攻略": 6,
    "收藏": 6,
    "评论区": 6,
    "出片": 5,
    "打卡": 5,
    "绝配": 5,
    "避坑": 7,
    "为什么": 6,
    "够不够": 6,
    "太合适": 5,
    "过瘾": 5,
}

QUZHOU_TOURISM_KEYWORDS: dict[str, int] = {
    "水亭门": 8,
    "南孔": 8,
    "孔氏南宗家庙": 9,
    "南宗家庙": 8,
    "家庙": 6,
    "鸭头": 8,
    "三头一掌": 9,
    "烤饼": 7,
    "炭炉烤饼": 8,
    "双柚汁": 7,
    "水晶糕": 7,
    "马站底": 8,
    "烂柯山": 9,
    "围棋": 7,
    "江郎山": 8,
    "廿八都": 8,
    "龙游石窟": 8,
    "民居苑": 7,
    "常山": 6,
    "开化": 6,
    "钱江源": 8,
    "根宫佛国": 8,
    "衢州": 5,
    "衢有礼": 6,
    "古城": 5,
    "城楼": 5,
    "飞檐": 5,
    "鲜辣": 6,
    "石梁": 6,
    "王质": 6,
    "儒风": 5,
}

ENGAGEMENT_KEYWORDS: dict[str, int] = {
    "还是": 5,
    "告诉": 5,
    "留言": 5,
    "评论区": 6,
    "转发": 6,
    "同行": 5,
    "搭子": 5,
    "收藏": 4,
    "欢迎": 4,
    "听小礼": 4,
    "问": 3,
}

CATEGORY_RULES: list[tuple[str, tuple[str, ...], str, list[str]]] = [
    (
        "鲜辣种草",
        ("鸭头", "三头一掌", "烤饼", "双柚汁", "水晶糕", "马站底", "鲜辣", "微辣", "美食", "必吃", "怎么吃"),
        "douyin",
        ["#衢州鲜辣美食", "#衢州鸭头", "#马站底", "#衢有礼"],
    ),
    (
        "夜游机位",
        ("水亭门", "机位", "蓝调", "亮灯", "城楼", "夜景", "出片", "飞檐", "灯笼", "打卡"),
        "xiaohongshu",
        ["#水亭门夜游", "#衢州拍照机位", "#古城夜景", "#衢有礼"],
    ),
    (
        "南孔围棋",
        ("南孔", "家庙", "烂柯山", "围棋", "儒风", "传说", "王质", "石梁", "龙游石窟", "江郎山"),
        "shipinhao",
        ["#南孔圣地", "#烂柯山围棋", "#衢州人文", "#衢有礼"],
    ),
    (
        "避坑攻略",
        ("千万别", "避坑", "攻略", "两天一晚", "高铁", "廿八都", "钱江源", "周末", "路线", "返程", "够不够"),
        "xiaohongshu",
        ["#江浙沪周末游", "#衢州攻略", "#两天一晚", "#衢有礼"],
    ),
    (
        "互动高光",
        ("评论区", "转发", "同行", "告诉", "还是", "搭子", "欢迎", "直播间"),
        "douyin",
        ["#衢州文旅", "#衢有礼直播切片", "#南孔圣地衢州有礼"],
    ),
]


# ---------------------------------------------------------------------------
# 路径与基础工具
# ---------------------------------------------------------------------------
def _safe_rel_url(path: Path, root: Path) -> str:
    try:
        rel = path.resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        return ""
    return "/files/" + urllib.parse.quote(rel, safe="/")


def _slicer_root(root: Path) -> Path:
    return root / "output" / "_live_slicer"


def format_srt_timestamp(ms: int) -> str:
    clamped = max(0, int(ms))
    hours = clamped // 3_600_000
    minutes = (clamped // 60_000) % 60
    seconds = (clamped // 1_000) % 60
    millis = clamped % 1_000
    return f"{hours:02d}:{minutes:02d}:{seconds:02d},{millis:03d}"


def _parse_srt_timestamp(stamp: str) -> int:
    parts = re.split(r"[:,.]", stamp.strip())
    if len(parts) != 4:
        raise ValueError(f"无效字幕时间戳: {stamp}")
    h, m, s, ms = (int(p) for p in parts)
    return ((h * 60 + m) * 60 + s) * 1000 + ms


def parse_srt(text: str) -> list[dict[str, Any]]:
    """解析标准 SRT 字幕文本为 [{index, start_ms, end_ms, text}] 列表。"""
    if not text or not text.strip():
        return []
    normalized = text.replace("\r\n", "\n").replace("\r", "\n").lstrip("﻿")
    cues: list[dict[str, Any]] = []
    for block in re.split(r"\n[ \t]*\n", normalized.strip()):
        match = re.search(
            r"^(\d{1,2}:\d{2}:\d{2}[,.]\d{3})\s*-->\s*(\d{1,2}:\d{2}:\d{2}[,.]\d{3})[^\n]*\n(.+)",
            block,
            re.M | re.S,
        )
        if not match:
            continue
        try:
            start_ms = _parse_srt_timestamp(match.group(1))
            end_ms = _parse_srt_timestamp(match.group(2))
        except ValueError:
            continue
        body = " ".join(line.strip() for line in match.group(3).splitlines() if line.strip())
        if not body or end_ms <= start_ms:
            continue
        cues.append(
            {
                "index": len(cues) + 1,
                "start_ms": start_ms,
                "end_ms": end_ms,
                "text": body,
            }
        )
    cues.sort(key=lambda item: (item["start_ms"], item["end_ms"]))
    for idx, cue in enumerate(cues, start=1):
        cue["index"] = idx
    return cues


def render_srt(cues: list[dict[str, Any]]) -> str:
    """将字幕列表格式化为标准 SRT 文本。"""
    blocks: list[str] = []
    for idx, cue in enumerate(cues, start=1):
        text = str(cue.get("text", "")).strip()
        if not text:
            continue
        start_ms = int(cue["start_ms"])
        end_ms = int(cue["end_ms"])
        if end_ms <= start_ms:
            continue
        blocks.append(
            f"{idx}\n{format_srt_timestamp(start_ms)} --> {format_srt_timestamp(end_ms)}\n{text}\n"
        )
    return "\n".join(blocks)


def shift_subtitles(
    cues: list[dict[str, Any]],
    start_ms: int,
    end_ms: int,
) -> list[dict[str, Any]]:
    """截取 [start_ms, end_ms] 内的字幕并把时间轴平移至 0 起步。"""
    shifted: list[dict[str, Any]] = []
    for cue in cues:
        lo = max(int(cue["start_ms"]), start_ms)
        hi = min(int(cue["end_ms"]), end_ms)
        if hi - lo < 80:
            continue
        shifted.append(
            {
                "index": len(shifted) + 1,
                "start_ms": lo - start_ms,
                "end_ms": hi - start_ms,
                "text": str(cue["text"]).strip(),
            }
        )
    return shifted


# ---------------------------------------------------------------------------
# 字体与 Pillow 视觉叠加渲染
# ---------------------------------------------------------------------------
@lru_cache(maxsize=1)
def _discover_system_fonts() -> dict[str, Path]:
    found: dict[str, Path] = {}
    search_roots = [
        (Path("/System/Library/Fonts"), "**/*"),
        (Path("/System/Library/AssetsV2"), "com_apple_MobileAsset_Font*/**/*"),
        (Path("/usr/share/fonts"), "**/*"),
        (Path("/Library/Fonts"), "**/*"),
    ]
    for base, pattern in search_roots:
        if not base.exists():
            continue
        try:
            for candidate in base.glob(pattern):
                if candidate.is_file() and candidate.suffix.lower() in {".ttc", ".ttf", ".otf"}:
                    found.setdefault(candidate.name, candidate)
        except OSError:
            continue
    return found


@lru_cache(maxsize=64)
def _load_cjk_font(px: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    size = max(12, int(px))
    fonts = _discover_system_fonts()
    if bold:
        candidates = [
            ("PingFang.ttc", 7),
            ("PingFang.ttc", 5),
            ("Hiragino Sans GB.ttc", 1),
            ("STHeiti Medium.ttc", 0),
            ("Songti.ttc", 6),
            ("STHEITI.ttf", 0),
            ("NotoSansCJK-Bold.ttc", 0),
            ("NotoSansCJK-Regular.ttc", 0),
            ("Arial Unicode.ttf", 0),
        ]
    else:
        candidates = [
            ("PingFang.ttc", 0),
            ("Hiragino Sans GB.ttc", 0),
            ("STHeiti Light.ttc", 0),
            ("STHeiti Medium.ttc", 0),
            ("Songti.ttc", 0),
            ("STHEITI.ttf", 0),
            ("NotoSansCJK-Regular.ttc", 0),
            ("Arial Unicode.ttf", 0),
        ]
    for name, idx in candidates:
        path = fonts.get(name)
        if not path:
            continue
        for try_idx in (idx, 0):
            try:
                return ImageFont.truetype(str(path), size=size, index=try_idx)
            except OSError:
                continue
    return ImageFont.load_default()


def _wrap_cjk_text(
    draw: ImageDraw.ImageDraw,
    text: str,
    font: ImageFont.FreeTypeFont | ImageFont.ImageFont,
    max_width: int,
    max_lines: int = 2,
) -> list[str]:
    cleaned = re.sub(r"\s+", " ", text.strip())
    if not cleaned:
        return []
    lines: list[str] = []
    current = ""
    for ch in cleaned:
        trial = current + ch
        bbox = draw.textbbox((0, 0), trial, font=font)
        if bbox[2] - bbox[0] <= max_width or not current:
            current = trial
        else:
            lines.append(current)
            current = ch
            if len(lines) >= max_lines:
                break
    if current and len(lines) < max_lines:
        lines.append(current)
    elif current and len(lines) == max_lines:
        # 若仍有剩余字符，安全添加省略号
        last = lines[-1]
        while last and draw.textbbox((0, 0), last + "…", font=font)[2] > max_width:
            last = last[:-1]
        lines[-1] = (last + "…") if last else lines[-1]
    return lines


def _render_demo_hud_png(out_path: Path, width: int = 1280, height: int = 720) -> Path:
    """生成 1280×720 演示直播回放的轻量化国风角标叠加层。"""
    img = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    # 左上角 LIVE 铭牌
    pill_x, pill_y, pill_w, pill_h = 28, 24, 344, 48
    draw.rounded_rectangle(
        (pill_x, pill_y, pill_x + pill_w, pill_y + pill_h),
        radius=24,
        fill=(*BRAND_CELADON_DARK, 215),
        outline=(*BRAND_GOLD, 210),
        width=2,
    )
    # 朱砂红直播圆点 + LIVE 徽标
    draw.rounded_rectangle(
        (pill_x + 10, pill_y + 10, pill_x + 84, pill_y + 38),
        radius=14,
        fill=(*BRAND_CINNABAR, 245),
    )
    font_live = _load_cjk_font(17, bold=True)
    font_title = _load_cjk_font(20, bold=True)
    font_small = _load_cjk_font(16, bold=False)
    draw.text((pill_x + 47, pill_y + 24), "LIVE", font=font_live, fill=BRAND_PAPER, anchor="mm")
    draw.text(
        (pill_x + 98, pill_y + 24),
        "衢有礼 · 文旅直播回放",
        font=font_title,
        fill=BRAND_PAPER,
        anchor="lm",
    )

    # 右上角品牌小签
    rt_w, rt_h = 228, 40
    rt_x, rt_y = width - rt_w - 28, 28
    draw.rounded_rectangle(
        (rt_x, rt_y, rt_x + rt_w, rt_y + rt_h),
        radius=20,
        fill=(*BRAND_CELADON, 195),
        outline=(*BRAND_GOLD, 180),
        width=1,
    )
    draw.text(
        (rt_x + rt_w // 2, rt_y + rt_h // 2),
        "南孔圣地 · 衢州有礼",
        font=font_small,
        fill=BRAND_PAPER,
        anchor="mm",
    )

    # 中间分隔细流金线（760 处区分实景主屏与右侧数字人主播区）
    draw.line([(760, 0), (760, height)], fill=(*BRAND_GOLD, 130), width=2)

    # 右下角数字人标识
    badge_w, badge_h = 230, 34
    bx, by = width - badge_w - 22, height - badge_h - 18
    draw.rounded_rectangle(
        (bx, by, bx + badge_w, by + badge_h),
        radius=17,
        fill=(*BRAND_CELADON_DARK, 195),
        outline=(*BRAND_GOLD, 130),
        width=1,
    )
    draw.text(
        (bx + badge_w // 2, by + badge_h // 2),
        "AI数字人主播 · 衢有礼",
        font=_load_cjk_font(15, bold=False),
        fill=BRAND_PAPER,
        anchor="mm",
    )

    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_path, "PNG")
    return out_path


def _render_slice_chrome_png(
    out_path: Path,
    width: int,
    height: int,
    hook_title: str,
    category: str,
    burn_title_bar: bool,
    show_disclosure: bool,
) -> Path:
    """生成切片顶部国风爆款标题条与底部合规水印透明 PNG 叠加层。"""
    img = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    min_side = min(width, height)
    is_portrait = height > width

    if burn_title_bar and hook_title.strip():
        margin_x = max(14, round(width * (0.055 if is_portrait else 0.045)))
        top_y = max(12, round(height * (0.068 if is_portrait else 0.04)))
        card_w = max(80, width - margin_x * 2)
        title_px = max(16, round(min_side * (0.052 if is_portrait else 0.046)))
        tag_px = max(12, round(min_side * (0.028 if is_portrait else 0.026)))
        font_title = _load_cjk_font(title_px, bold=True)
        font_tag = _load_cjk_font(tag_px, bold=True)

        inner_pad_x = max(14, round(card_w * 0.045))
        lines = _wrap_cjk_text(draw, hook_title.strip(), font_title, card_w - inner_pad_x * 2, max_lines=2)
        line_h = round(title_px * 1.28)
        tag_h = max(24, round(tag_px * 1.65))
        pad_top = max(12, round(min_side * 0.02))
        gap = max(8, round(min_side * 0.014))
        pad_bottom = max(14, round(min_side * 0.022))
        card_h = pad_top + tag_h + gap + line_h * max(1, len(lines)) + pad_bottom

        radius = max(10, round(min_side * 0.026))
        # 青瓷黛半透明铭牌 + 流金边框
        draw.rounded_rectangle(
            (margin_x, top_y, margin_x + card_w, top_y + card_h),
            radius=radius,
            fill=(*BRAND_CELADON, 226),
            outline=(*BRAND_GOLD, 235),
            width=max(2, round(min_side * 0.003)),
        )
        # 内层细金线装饰
        inset = max(4, round(min_side * 0.007))
        if card_w > inset * 4 and card_h > inset * 4:
            draw.rounded_rectangle(
                (margin_x + inset, top_y + inset, margin_x + card_w - inset, top_y + card_h - inset),
                radius=max(6, radius - inset // 2),
                outline=(*BRAND_GOLD, 95),
                width=1,
            )

        # 朱砂红分类标签胶囊
        tag_label = f"衢有礼 · {category or '直播切片'}"
        tag_bbox = draw.textbbox((0, 0), tag_label, font=font_tag)
        tag_w = min(card_w - inner_pad_x * 2, (tag_bbox[2] - tag_bbox[0]) + max(22, round(tag_px * 1.2)))
        tag_x = margin_x + (card_w - tag_w) // 2
        tag_y = top_y + pad_top
        draw.rounded_rectangle(
            (tag_x, tag_y, tag_x + tag_w, tag_y + tag_h),
            radius=tag_h // 2,
            fill=(*BRAND_CINNABAR, 245),
        )
        draw.text(
            (tag_x + tag_w // 2, tag_y + tag_h // 2),
            tag_label,
            font=font_tag,
            fill=BRAND_PAPER,
            anchor="mm",
        )

        # 主标题两行居中渲染
        text_y = tag_y + tag_h + gap
        for line in lines:
            draw.text(
                (width // 2, text_y + line_h // 2),
                line,
                font=font_title,
                fill=BRAND_PAPER,
                stroke_fill=(*BRAND_CELADON_DARK, 220),
                stroke_width=max(1, round(title_px * 0.05)),
                anchor="mm",
            )
            text_y += line_h

    if show_disclosure:
        disc_text = "南孔圣地·衢州有礼 ｜ AI数字人辅助生成"
        disc_px = max(11, round(min_side * (0.025 if is_portrait else 0.022)))
        font_disc = _load_cjk_font(disc_px, bold=False)
        bbox = draw.textbbox((0, 0), disc_text, font=font_disc)
        pill_w = min(width - 20, (bbox[2] - bbox[0]) + max(24, round(disc_px * 1.6)))
        pill_h = max(22, round(disc_px * 1.75))
        px = (width - pill_w) // 2
        py = height - pill_h - max(14, round(height * (0.032 if is_portrait else 0.035)))
        draw.rounded_rectangle(
            (px, py, px + pill_w, py + pill_h),
            radius=pill_h // 2,
            fill=(*BRAND_CELADON_DARK, 195),
            outline=(*BRAND_GOLD, 145),
            width=1,
        )
        draw.text(
            (width // 2, py + pill_h // 2),
            disc_text,
            font=font_disc,
            fill=(*BRAND_PAPER, 235),
            anchor="mm",
        )

    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_path, "PNG")
    return out_path


def _render_subtitle_card_png(
    out_path: Path,
    canvas_w: int,
    canvas_h: int,
    text: str,
) -> tuple[Path, int, int]:
    """渲染单条硬字幕透明卡片 PNG，返回 (path, x, y)。"""
    min_side = min(canvas_w, canvas_h)
    is_portrait = canvas_h > canvas_w
    font_px = max(14, round(min_side * (0.041 if is_portrait else 0.038)))
    font = _load_cjk_font(font_px, bold=True)

    max_box_w = max(80, round(canvas_w * (0.88 if is_portrait else 0.84)))
    pad_x = max(16, round(font_px * 0.7))
    pad_y = max(10, round(font_px * 0.36))

    probe_img = Image.new("RGBA", (max_box_w, 10), (0, 0, 0, 0))
    probe_draw = ImageDraw.Draw(probe_img)
    lines = _wrap_cjk_text(probe_draw, text, font, max_box_w - pad_x * 2, max_lines=2)
    if not lines:
        lines = [text.strip()[:24]]

    line_widths = [probe_draw.textbbox((0, 0), line, font=font)[2] for line in lines]
    box_w = min(max_box_w, max(line_widths) + pad_x * 2)
    line_h = round(font_px * 1.32)
    box_h = line_h * len(lines) + pad_y * 2

    card = Image.new("RGBA", (box_w, box_h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(card)
    draw.rounded_rectangle(
        (0, 0, box_w - 1, box_h - 1),
        radius=max(10, round(font_px * 0.4)),
        fill=(*BRAND_CELADON_DARK, 212),
        outline=(*BRAND_GOLD, 165),
        width=1,
    )
    cur_y = pad_y
    for line in lines:
        draw.text(
            (box_w // 2, cur_y + line_h // 2),
            line,
            font=font,
            fill=BRAND_PAPER,
            stroke_fill=(10, 20, 18, 230),
            stroke_width=max(1, round(font_px * 0.06)),
            anchor="mm",
        )
        cur_y += line_h

    out_path.parent.mkdir(parents=True, exist_ok=True)
    card.save(out_path, "PNG")
    pos_x = max(0, (canvas_w - box_w) // 2)
    bottom_reserve = max(56, round(canvas_h * (0.115 if is_portrait else 0.125)))
    pos_y = max(0, canvas_h - box_h - bottom_reserve)
    return out_path, pos_x, pos_y


def _compose_cover_png(
    raw_frame_path: Path,
    out_cover_path: Path,
    target_w: int,
    target_h: int,
    hook_title: str,
    category: str,
    duration_sec: float,
    show_disclosure: bool,
) -> Path:
    """从真实抽帧合成国风切片封面 PNG。"""
    with Image.open(raw_frame_path) as src_img:
        rgb = src_img.convert("RGB")
        sw, sh = rgb.size
        if target_h > target_w and sw >= sh:
            # 横屏原帧转 9:16 封面：高斯虚化背景 + 居中清晰主画幅
            bg_scale = max(target_w / max(1, sw), target_h / max(1, sh))
            bg = rgb.resize((max(1, round(sw * bg_scale)), max(1, round(sh * bg_scale))), Image.Resampling.LANCZOS)
            left = max(0, (bg.width - target_w) // 2)
            top = max(0, (bg.height - target_h) // 2)
            bg = bg.crop((left, top, left + target_w, top + target_h)).filter(ImageFilter.GaussianBlur(radius=22))
            canvas = Image.blend(bg, Image.new("RGB", (target_w, target_h), BRAND_CELADON_DARK), 0.36).convert("RGBA")

            fg_w = target_w
            fg_h = max(1, round(sh * (target_w / max(1, sw))))
            fg = rgb.resize((fg_w, fg_h), Image.Resampling.LANCZOS).convert("RGBA")
            fg_y = max(0, (target_h - fg_h) // 2 - round(target_h * 0.03))
            canvas.alpha_composite(fg, (0, fg_y))
        else:
            scale = max(target_w / max(1, sw), target_h / max(1, sh))
            resized = rgb.resize((max(1, round(sw * scale)), max(1, round(sh * scale))), Image.Resampling.LANCZOS)
            left = max(0, (resized.width - target_w) // 2)
            top = max(0, (resized.height - target_h) // 2)
            canvas = resized.crop((left, top, left + target_w, top + target_h)).convert("RGBA")

    overlay = Image.new("RGBA", (target_w, target_h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    min_side = min(target_w, target_h)

    # 底部渐暗蒙层，增强文字可读性
    grad_h = round(target_h * 0.44)
    for offset in range(grad_h):
        alpha = int(218 * ((offset / max(1, grad_h)) ** 1.35))
        y = target_h - grad_h + offset
        draw.line([(0, y), (target_w, y)], fill=(*BRAND_CELADON_DARK, alpha))

    # 左上角「衢有礼 · 直播切片」朱砂红角标
    margin = max(16, round(min_side * 0.048))
    badge_px = max(13, round(min_side * 0.032))
    font_badge = _load_cjk_font(badge_px, bold=True)
    badge_text = "衢有礼 · 直播切片"
    b_box = draw.textbbox((0, 0), badge_text, font=font_badge)
    bw = (b_box[2] - b_box[0]) + max(24, round(badge_px * 1.4))
    bh = max(28, round(badge_px * 1.85))
    draw.rounded_rectangle(
        (margin, margin, margin + bw, margin + bh),
        radius=bh // 2,
        fill=(*BRAND_CINNABAR, 242),
        outline=(*BRAND_GOLD, 210),
        width=2,
    )
    draw.text((margin + bw // 2, margin + bh // 2), badge_text, font=font_badge, fill=BRAND_PAPER, anchor="mm")

    # 右上角时长胶囊
    dur_label = f"{max(1, round(duration_sec))}s 高光"
    d_box = draw.textbbox((0, 0), dur_label, font=font_badge)
    dw = (d_box[2] - d_box[0]) + max(22, round(badge_px * 1.2))
    dx = target_w - margin - dw
    draw.rounded_rectangle(
        (dx, margin, dx + dw, margin + bh),
        radius=bh // 2,
        fill=(*BRAND_CELADON_DARK, 215),
        outline=(*BRAND_GOLD, 210),
        width=2,
    )
    draw.text((dx + dw // 2, margin + bh // 2), dur_label, font=font_badge, fill=BRAND_PAPER, anchor="mm")

    # 底部主视觉国风标题卡
    title_px = max(18, round(min_side * 0.064))
    cat_px = max(13, round(min_side * 0.031))
    font_title = _load_cjk_font(title_px, bold=True)
    font_cat = _load_cjk_font(cat_px, bold=True)
    card_w = target_w - margin * 2
    lines = _wrap_cjk_text(draw, hook_title or "衢州文旅高光切片", font_title, card_w - 48, max_lines=2)
    line_h = round(title_px * 1.28)
    cat_h = max(26, round(cat_px * 1.7))
    card_h = 26 + cat_h + 18 + line_h * max(1, len(lines)) + 28
    card_y = target_h - card_h - max(36, round(target_h * (0.085 if target_h > target_w else 0.1)))

    draw.rounded_rectangle(
        (margin, card_y, margin + card_w, card_y + card_h),
        radius=max(14, round(min_side * 0.03)),
        fill=(*BRAND_CELADON, 224),
        outline=(*BRAND_GOLD, 235),
        width=max(2, round(min_side * 0.004)),
    )

    cat_label = category or "文旅高光"
    c_box = draw.textbbox((0, 0), cat_label, font=font_cat)
    cw = (c_box[2] - c_box[0]) + max(24, round(cat_px * 1.4))
    cx = margin + (card_w - cw) // 2
    cy = card_y + 24
    draw.rounded_rectangle(
        (cx, cy, cx + cw, cy + cat_h),
        radius=cat_h // 2,
        fill=(*BRAND_GOLD, 240),
    )
    draw.text((cx + cw // 2, cy + cat_h // 2), cat_label, font=font_cat, fill=BRAND_CELADON_DARK, anchor="mm")

    ty = cy + cat_h + 18
    for line in lines:
        draw.text(
            (target_w // 2, ty + line_h // 2),
            line,
            font=font_title,
            fill=BRAND_PAPER,
            stroke_fill=(*BRAND_CELADON_DARK, 230),
            stroke_width=max(1, round(title_px * 0.05)),
            anchor="mm",
        )
        ty += line_h

    if show_disclosure:
        disc_px = max(11, round(min_side * 0.025))
        font_disc = _load_cjk_font(disc_px, bold=False)
        draw.text(
            (target_w // 2, target_h - max(18, round(target_h * 0.035))),
            "南孔圣地·衢州有礼 ｜ AI数字人辅助生成",
            font=font_disc,
            fill=(*BRAND_PAPER, 225),
            anchor="mm",
        )

    final = Image.alpha_composite(canvas, overlay).convert("RGB")
    out_cover_path.parent.mkdir(parents=True, exist_ok=True)
    final.save(out_cover_path, "PNG")
    return out_cover_path


# ---------------------------------------------------------------------------
# FFmpeg / FFprobe 检测与媒体探测
# ---------------------------------------------------------------------------
@lru_cache(maxsize=1)
def _ffmpeg_has_subtitles_filter() -> bool:
    try:
        proc = subprocess.run(
            ["ffmpeg", "-hide_banner", "-filters"],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        return bool(re.search(r"\bsubtitles\b", proc.stdout))
    except OSError:
        return False


def _probe_media(video_path: Path) -> dict[str, Any]:
    try:
        proc = subprocess.run(
            [
                "ffprobe",
                "-v",
                "error",
                "-show_entries",
                "format=duration:stream=codec_type,width,height,duration,avg_frame_rate",
                "-of",
                "json",
                str(video_path),
            ],
            check=True,
            capture_output=True,
            text=True,
            timeout=20,
        )
        info = json.loads(proc.stdout)
    except (OSError, subprocess.SubprocessError, ValueError) as exc:
        raise RuntimeError("无法读取视频信息，请确认视频文件完整且本机已安装 FFmpeg。") from exc

    streams = info.get("streams") or []
    video_stream = next((s for s in streams if s.get("codec_type") == "video"), None)
    if video_stream is None:
        raise ValueError("文件不包含有效的视频轨。")

    has_audio = any(s.get("codec_type") == "audio" for s in streams)
    has_subtitles = any(s.get("codec_type") == "subtitle" for s in streams)
    width = int(video_stream.get("width") or 0)
    height = int(video_stream.get("height") or 0)

    raw_dur = video_stream.get("duration") or (info.get("format") or {}).get("duration") or 0
    try:
        duration_ms = max(0, round(float(raw_dur) * 1000))
    except (TypeError, ValueError):
        duration_ms = 0

    fps = 25.0
    raw_fps = str(video_stream.get("avg_frame_rate") or "25/1")
    if "/" in raw_fps:
        num, den = raw_fps.split("/", 1)
        try:
            if float(den) > 0 and float(num) > 0:
                fps = float(num) / float(den)
        except ValueError:
            pass

    return {
        "duration_ms": duration_ms,
        "width": width,
        "height": height,
        "fps": round(fps, 3),
        "has_audio": has_audio,
        "has_subtitles": has_subtitles,
    }


def _extract_embedded_subtitles(video_path: Path) -> str:
    try:
        proc = subprocess.run(
            [
                "ffmpeg",
                "-nostdin",
                "-v",
                "error",
                "-i",
                str(video_path),
                "-map",
                "0:s:0",
                "-f",
                "srt",
                "-",
            ],
            check=True,
            capture_output=True,
            encoding="utf-8",
            timeout=25,
        )
        return proc.stdout
    except (OSError, subprocess.SubprocessError):
        return ""


def _detect_silence_boundaries(video_path: Path, duration_ms: int) -> list[int]:
    """使用 FFmpeg silencedetect 探测自然语音停顿点（毫秒），用于无字幕视频智能切片回退。"""
    try:
        proc = subprocess.run(
            [
                "ffmpeg",
                "-nostdin",
                "-i",
                str(video_path),
                "-af",
                "silencedetect=noise=-32dB:d=0.45",
                "-f",
                "null",
                "-",
            ],
            capture_output=True,
            text=True,
            timeout=45,
            check=False,
        )
        stderr = proc.stderr or ""
    except (OSError, subprocess.SubprocessError):
        return []

    points: list[int] = [0]
    for match in re.finditer(r"silence_(?:start|end):\s*([0-9.]+)", stderr):
        try:
            ms = round(float(match.group(1)) * 1000)
        except ValueError:
            continue
        if 500 < ms < duration_ms - 500:
            points.append(ms)
    points.append(duration_ms)
    # 去重并过滤太近的边界
    deduped: list[int] = []
    for pt in sorted(set(points)):
        if not deduped or pt - deduped[-1] >= 1200:
            deduped.append(pt)
    if deduped and deduped[-1] != duration_ms:
        deduped[-1] = duration_ms
    return deduped


# ---------------------------------------------------------------------------
# (A) 片源发现、内置演示回放合成与本地上传
# ---------------------------------------------------------------------------
def _demo_paths(root: Path) -> dict[str, Path]:
    demo_dir = _slicer_root(root) / "demo"
    return {
        "dir": demo_dir,
        "video": demo_dir / "quyouli_live_replay.mp4",
        "srt": demo_dir / "quyouli_live_replay.srt",
        "poster": demo_dir / "quyouli_live_replay_poster.png",
    }


def _demo_source_assets(root: Path) -> dict[str, Path]:
    return {
        "zuoyi": root / "assets" / "avatar" / "actions" / "action_zuoyi_25fps.mp4",
        "recommend": root / "assets" / "avatar" / "actions" / "action_recommend_25fps.mp4",
        "stone": root / "assets" / "avatar" / "actions" / "action_stone_25fps.mp4",
        "explain": root / "assets" / "avatar" / "actions" / "action_explain_25fps.mp4",
        "shuitingmen": root / "assets" / "broll" / "shuitingmen_night.jpg",
        "xianla": root / "assets" / "broll" / "xianla_braised.jpg",
        "kaobing": root / "assets" / "broll" / "quzhou_kaobing.jpg",
        "lanke": root / "assets" / "broll" / "lanke_weiqi.jpg",
        "confucius": root / "assets" / "broll" / "confucius_temple.jpg",
        "bgm": root / "assets" / "audio" / "guofeng_elegant.wav",
    }


def _demo_assets_ready(root: Path) -> bool:
    assets = _demo_source_assets(root)
    return all(p.is_file() for p in assets.values())


def ensure_demo_replay(root: Path) -> dict[str, Any]:
    """确保内置「衢有礼」水亭门夜游演示直播回放存在（56s 16:9 MP4 + SRT + 封面），落盘缓存复用。"""
    paths = _demo_paths(root)
    video_path = paths["video"]
    srt_path = paths["srt"]
    poster_path = paths["poster"]

    if not srt_path.is_file():
        paths["dir"].mkdir(parents=True, exist_ok=True)
        cues = [
            {"index": i, "start_ms": s, "end_ms": e, "text": txt}
            for i, (s, e, txt) in enumerate(DEMO_REPLAY_CUES, start=1)
        ]
        srt_path.write_text(render_srt(cues), encoding="utf-8")

    if not video_path.is_file():
        if not _demo_assets_ready(root):
            raise FileNotFoundError("缺少内置演示素材（assets/avatar/actions、assets/broll、assets/audio），无法合成演示直播回放。")
        assets = _demo_source_assets(root)
        paths["dir"].mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=paths["dir"]) as tmp_dir_str:
            tmp_dir = Path(tmp_dir_str)
            hud_png = _render_demo_hud_png(tmp_dir / "demo_hud.png", 1280, 720)
            tmp_mp4 = tmp_dir / "demo_replay.mp4"

            # 1280x720 模拟专业直播画面：左侧 760x720 衢州实景，右侧 520x720「衢有礼」动作循环
            # 4 段各 14 秒 = 56 秒
            filter_complex = (
                # 实景序列 (共 56s): 14s 水亭门 + 7s 鸭头 + 7s 烤饼 + 7s 烂柯山 + 7s 南宗家庙 + 14s 水亭门夜景
                "[0:v]scale=760:720:force_original_aspect_ratio=increase,crop=760:720,fps=25,setsar=1[b0];"
                "[1:v]scale=760:720:force_original_aspect_ratio=increase,crop=760:720,fps=25,setsar=1[b1];"
                "[2:v]scale=760:720:force_original_aspect_ratio=increase,crop=760:720,fps=25,setsar=1[b2];"
                "[3:v]scale=760:720:force_original_aspect_ratio=increase,crop=760:720,fps=25,setsar=1[b3];"
                "[4:v]scale=760:720:force_original_aspect_ratio=increase,crop=760:720,fps=25,setsar=1[b4];"
                "[5:v]scale=760:720:force_original_aspect_ratio=increase,crop=760:720,fps=25,setsar=1[b5];"
                "[b0][b1][b2][b3][b4][b5]concat=n=6:v=1:a=0[left];"
                # 数字人主播动作序列 (共 56s): 14s 作揖 + 14s 推荐 + 14s 执棋 + 14s 讲解
                "[6:v]scale=520:720:force_original_aspect_ratio=increase,crop=520:720,fps=25,setsar=1,trim=duration=14,setpts=PTS-STARTPTS[h0];"
                "[7:v]scale=520:720:force_original_aspect_ratio=increase,crop=520:720,fps=25,setsar=1,trim=duration=14,setpts=PTS-STARTPTS[h1];"
                "[8:v]scale=520:720:force_original_aspect_ratio=increase,crop=520:720,fps=25,setsar=1,trim=duration=14,setpts=PTS-STARTPTS[h2];"
                "[9:v]scale=520:720:force_original_aspect_ratio=increase,crop=520:720,fps=25,setsar=1,trim=duration=14,setpts=PTS-STARTPTS[h3];"
                "[h0][h1][h2][h3]concat=n=4:v=1:a=0[right];"
                # 合并分屏 + 叠加国风 LIVE 角标
                "[left][right]hstack=inputs=2[base];"
                "[base][10:v]overlay=0:0[vout];"
                # 背景配乐循环至 56s 并淡入淡出
                "[11:a]atrim=duration=56,asetpts=PTS-STARTPTS,volume=0.35,afade=t=in:st=0:d=1,afade=t=out:st=54.5:d=1.5[aout]"
            )

            cmd = [
                "ffmpeg",
                "-nostdin",
                "-y",
                "-v",
                "error",
                # 0..5 实景图输入
                "-loop", "1", "-t", "14", "-i", str(assets["shuitingmen"]),
                "-loop", "1", "-t", "7", "-i", str(assets["xianla"]),
                "-loop", "1", "-t", "7", "-i", str(assets["kaobing"]),
                "-loop", "1", "-t", "7", "-i", str(assets["lanke"]),
                "-loop", "1", "-t", "7", "-i", str(assets["confucius"]),
                "-loop", "1", "-t", "14", "-i", str(assets["shuitingmen"]),
                # 6..9 数字人动作循环输入
                "-stream_loop", "-1", "-t", "14", "-i", str(assets["zuoyi"]),
                "-stream_loop", "-1", "-t", "14", "-i", str(assets["recommend"]),
                "-stream_loop", "-1", "-t", "14", "-i", str(assets["stone"]),
                "-stream_loop", "-1", "-t", "14", "-i", str(assets["explain"]),
                # 10 HUD 叠加层
                "-i", str(hud_png),
                # 11 配乐循环
                "-stream_loop", "-1", "-t", "56", "-i", str(assets["bgm"]),
                # 12 软字幕流
                "-i", str(srt_path),
                "-filter_complex", filter_complex,
                "-map", "[vout]",
                "-map", "[aout]",
                "-map", "12:s:0",
                "-c:v", "libx264",
                "-preset", "ultrafast",
                "-crf", "23",
                "-pix_fmt", "yuv420p",
                "-c:a", "aac",
                "-b:a", "128k",
                "-c:s", "mov_text",
                "-movflags", "+faststart",
                "-t", "56",
                str(tmp_mp4),
            ]
            try:
                subprocess.run(cmd, check=True, capture_output=True, timeout=120)
            except (OSError, subprocess.SubprocessError) as exc:
                raise RuntimeError("合成内置演示直播回放失败，请检查本机 FFmpeg。") from exc
            tmp_mp4.replace(video_path)

    if not poster_path.is_file() and video_path.is_file():
        _extract_poster_frame(video_path, poster_path, time_ms=2500)

    meta = _probe_media(video_path)
    return {
        "source_id": DEMO_SOURCE_ID,
        "kind": "demo",
        "title": DEMO_TITLE,
        "subtitle": "内置演示样片 · 水亭门夜游 / 鸭头烤饼 / 烂柯山南孔 / 周末路线",
        "available": True,
        "cached": True,
        "duration_ms": meta["duration_ms"] or DEMO_DURATION_MS,
        "width": meta["width"] or 1280,
        "height": meta["height"] or 720,
        "has_subtitles": True,
        "video_url": _safe_rel_url(video_path, root),
        "poster_url": _safe_rel_url(poster_path, root) if poster_path.is_file() else "",
        "campaign_id": None,
        "platform": None,
    }


def _extract_poster_frame(video_path: Path, poster_path: Path, time_ms: int = 1000) -> bool:
    poster_path.parent.mkdir(parents=True, exist_ok=True)
    sec = max(0.0, time_ms / 1000.0)
    try:
        subprocess.run(
            [
                "ffmpeg",
                "-nostdin",
                "-y",
                "-v",
                "error",
                "-ss",
                f"{sec:.3f}",
                "-i",
                str(video_path),
                "-frames:v",
                "1",
                str(poster_path),
            ],
            check=True,
            capture_output=True,
            timeout=20,
        )
        return poster_path.is_file()
    except (OSError, subprocess.SubprocessError):
        return False


def _find_sidecar_srt(video_path: Path, platform: str | None = None) -> Path | None:
    candidates: list[Path] = [
        video_path.with_suffix(".srt"),
        video_path.parent / "subtitles.srt",
    ]
    if platform:
        candidates.append(video_path.parent / f"{platform}_voice.srt")
    candidates.extend(sorted(video_path.parent.glob("*_voice.srt")))
    candidates.extend(sorted(video_path.parent.glob("*.srt")))
    for cand in candidates:
        if cand.is_file() and not cand.is_symlink():
            return cand
    return None


def list_live_sources(root: Path) -> list[dict[str, Any]]:
    """列出所有可用直播/长视频片源：内置演示回放、已有作品成片、以及本地上传回放。"""
    sources: list[dict[str, Any]] = []

    # 1. 内置演示回放
    demo_paths = _demo_paths(root)
    demo_cached = demo_paths["video"].is_file()
    demo_available = demo_cached or _demo_assets_ready(root)
    if demo_cached:
        try:
            meta = _probe_media(demo_paths["video"])
        except Exception:
            meta = {"duration_ms": DEMO_DURATION_MS, "width": 1280, "height": 720, "has_subtitles": True}
        sources.append(
            {
                "source_id": DEMO_SOURCE_ID,
                "kind": "demo",
                "title": DEMO_TITLE,
                "subtitle": "内置演示样片 · 4 段高光（水亭门 / 鸭头烤饼 / 烂柯南孔 / 周末路线）",
                "available": True,
                "cached": True,
                "duration_ms": meta["duration_ms"] or DEMO_DURATION_MS,
                "width": meta["width"] or 1280,
                "height": meta["height"] or 720,
                "has_subtitles": True,
                "video_url": _safe_rel_url(demo_paths["video"], root),
                "poster_url": _safe_rel_url(demo_paths["poster"], root) if demo_paths["poster"].is_file() else "",
                "campaign_id": None,
                "platform": None,
            }
        )
    else:
        sources.append(
            {
                "source_id": DEMO_SOURCE_ID,
                "kind": "demo",
                "title": DEMO_TITLE,
                "subtitle": "一键自动合成 56s 演示直播回放（水亭门夜游专场）",
                "available": demo_available,
                "cached": False,
                "duration_ms": DEMO_DURATION_MS if demo_available else 0,
                "width": 1280 if demo_available else 0,
                "height": 720 if demo_available else 0,
                "has_subtitles": demo_available,
                "video_url": "",
                "poster_url": "",
                "campaign_id": None,
                "platform": None,
            }
        )

    # 2. 本地上传片源
    uploads_dir = _slicer_root(root) / "uploads"
    if uploads_dir.is_dir():
        for child in sorted(uploads_dir.iterdir(), key=lambda p: p.stat().st_mtime, reverse=True):
            if not child.is_dir() or child.is_symlink():
                continue
            meta_file = child / "meta.json"
            if not meta_file.is_file():
                continue
            try:
                record = json.loads(meta_file.read_text(encoding="utf-8"))
                video_file = (child / str(record.get("video_name", ""))).resolve()
                video_file.relative_to(child.resolve())
                if not video_file.is_file():
                    continue
            except Exception:
                continue
            poster_file = child / "poster.png"
            srt_file = child / "subtitles.srt"
            sources.append(
                {
                    "source_id": f"upload:{child.name}",
                    "kind": "upload",
                    "title": str(record.get("title") or video_file.stem),
                    "subtitle": f"本地上传 · {record.get('original_filename', video_file.name)}",
                    "available": True,
                    "cached": True,
                    "duration_ms": int(record.get("duration_ms") or 0),
                    "width": int(record.get("width") or 0),
                    "height": int(record.get("height") or 0),
                    "has_subtitles": bool(record.get("has_subtitles") or srt_file.is_file()),
                    "video_url": _safe_rel_url(video_file, root),
                    "poster_url": _safe_rel_url(poster_file, root) if poster_file.is_file() else "",
                    "campaign_id": None,
                    "platform": None,
                }
            )

    # 3. 扫描已有作品成片 output/<campaign_id>/media/<platform>/*_final.mp4
    output_root = root / "output"
    if output_root.is_dir():
        for campaign_dir in sorted(output_root.iterdir(), key=lambda p: p.stat().st_mtime, reverse=True):
            if not campaign_dir.is_dir() or campaign_dir.is_symlink() or campaign_dir.name.startswith((".", "_")):
                continue
            media_dir = campaign_dir / "media"
            if not media_dir.is_dir():
                continue
            campaign_title = campaign_dir.name
            pack_path = campaign_dir / "campaign_pack.json"
            if pack_path.is_file():
                try:
                    pack = json.loads(pack_path.read_text(encoding="utf-8"))
                    topic = pack.get("topic") or {}
                    if isinstance(topic, dict) and topic.get("title"):
                        campaign_title = str(topic["title"])
                except Exception:
                    pass

            for plat_dir in sorted(media_dir.iterdir()):
                if not plat_dir.is_dir() or plat_dir.is_symlink():
                    continue
                platform = plat_dir.name
                finals = sorted(p for p in plat_dir.glob("*_final.mp4") if p.is_file() and not p.is_symlink())
                if not finals:
                    continue
                video_file = finals[0]
                try:
                    meta = _probe_media(video_file)
                except Exception:
                    continue
                sidecar = _find_sidecar_srt(video_file, platform=platform)
                cover_candidates = [
                    plat_dir / f"{platform}_cover.png",
                    *sorted(plat_dir.glob("*_cover.png")),
                ]
                cover_file = next((c for c in cover_candidates if c.is_file()), None)
                plat_label = PLATFORM_LABELS.get(platform, platform)
                sources.append(
                    {
                        "source_id": f"campaign:{campaign_dir.name}:{platform}",
                        "kind": "campaign",
                        "title": f"{campaign_title}（{plat_label}）",
                        "subtitle": f"已有作品成片 · {campaign_dir.name}",
                        "available": True,
                        "cached": True,
                        "duration_ms": meta["duration_ms"],
                        "width": meta["width"],
                        "height": meta["height"],
                        "has_subtitles": bool(sidecar is not None or meta["has_subtitles"]),
                        "video_url": _safe_rel_url(video_file, root),
                        "poster_url": _safe_rel_url(cover_file, root) if cover_file else "",
                        "campaign_id": campaign_dir.name,
                        "platform": platform,
                    }
                )

    return sources


def save_uploaded_source(
    root: Path,
    filename: str,
    video_bytes: bytes,
    srt_text: str | None = None,
    title: str | None = None,
) -> dict[str, Any]:
    """安全保存本地上传的直播回放视频（.mp4/.mov/.m4v，上限 200MB）及可选 SRT 字幕。"""
    raw_name = Path(str(filename or "")).name
    ext = Path(raw_name).suffix.lower()
    if ext not in ALLOWED_UPLOAD_EXTS:
        raise ValueError("仅支持上传 .mp4、.mov 或 .m4v 格式的视频文件。")
    if not video_bytes:
        raise ValueError("上传的视频文件为空。")
    if len(video_bytes) > MAX_UPLOAD_BYTES:
        raise ValueError("上传视频超过 200MB 大小上限。")

    upload_id = f"up_{int(time.time())}_{uuid.uuid4().hex[:8]}"
    upload_dir = _slicer_root(root) / "uploads" / upload_id
    upload_dir.mkdir(parents=True, exist_ok=True)
    video_name = f"source{ext}"
    video_path = upload_dir / video_name
    video_path.write_bytes(video_bytes)

    try:
        meta = _probe_media(video_path)
    except Exception:
        # 清理无效文件
        for item in upload_dir.glob("*"):
            item.unlink(missing_ok=True)
        upload_dir.rmdir()
        raise ValueError("上传的文件不是有效的可播放视频，请重新选择 MP4/MOV 文件。")

    has_srt = False
    if srt_text and srt_text.strip():
        parsed = parse_srt(srt_text)
        if parsed:
            (upload_dir / "subtitles.srt").write_text(render_srt(parsed), encoding="utf-8")
            has_srt = True

    poster_path = upload_dir / "poster.png"
    poster_time = min(2000, max(0, meta["duration_ms"] // 4))
    _extract_poster_frame(video_path, poster_path, time_ms=poster_time)

    display_title = (title or "").strip() or Path(raw_name).stem[:60] or f"本地直播回放 {upload_id}"
    record = {
        "upload_id": upload_id,
        "title": display_title,
        "original_filename": raw_name,
        "video_name": video_name,
        "duration_ms": meta["duration_ms"],
        "width": meta["width"],
        "height": meta["height"],
        "has_subtitles": bool(has_srt or meta["has_subtitles"]),
        "created_at": time.time(),
    }
    (upload_dir / "meta.json").write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")

    return {
        "source_id": f"upload:{upload_id}",
        "kind": "upload",
        "title": display_title,
        "subtitle": f"本地上传 · {raw_name}",
        "available": True,
        "cached": True,
        "duration_ms": meta["duration_ms"],
        "width": meta["width"],
        "height": meta["height"],
        "has_subtitles": record["has_subtitles"],
        "video_url": _safe_rel_url(video_path, root),
        "poster_url": _safe_rel_url(poster_path, root) if poster_path.is_file() else "",
        "campaign_id": None,
        "platform": None,
    }


def _resolve_source(root: Path, source_id: str, auto_prepare_demo: bool = True) -> tuple[Path, dict[str, Any], Path | None]:
    """解析并校验 source_id，返回 (video_path, source_dict, sidecar_srt_path)。"""
    if not isinstance(source_id, str) or not source_id.strip():
        raise ValueError("请先选择一个直播或长视频片源。")
    sid = source_id.strip()

    if sid == DEMO_SOURCE_ID:
        demo_paths = _demo_paths(root)
        if not demo_paths["video"].is_file():
            if auto_prepare_demo:
                src_dict = ensure_demo_replay(root)
            else:
                raise ValueError("演示回放尚未准备完成，请先生成或分析演示回放。")
        else:
            meta = _probe_media(demo_paths["video"])
            src_dict = {
                "source_id": DEMO_SOURCE_ID,
                "kind": "demo",
                "title": DEMO_TITLE,
                "subtitle": "内置演示样片 · 水亭门夜游专场",
                "available": True,
                "cached": True,
                "duration_ms": meta["duration_ms"] or DEMO_DURATION_MS,
                "width": meta["width"] or 1280,
                "height": meta["height"] or 720,
                "has_subtitles": True,
                "video_url": _safe_rel_url(demo_paths["video"], root),
                "poster_url": _safe_rel_url(demo_paths["poster"], root) if demo_paths["poster"].is_file() else "",
                "campaign_id": None,
                "platform": None,
            }
        sidecar = demo_paths["srt"] if demo_paths["srt"].is_file() else None
        return demo_paths["video"], src_dict, sidecar

    if sid.startswith("campaign:"):
        parts = sid.split(":")
        if len(parts) != 3:
            raise ValueError("作品片源编号格式无效。")
        _, campaign_id, platform = parts
        if not _ID_PATTERN.fullmatch(campaign_id) or not _ID_PATTERN.fullmatch(platform):
            raise ValueError("作品编号或平台标识不合法。")
        output_resolved = (root / "output").resolve()
        plat_dir = output_resolved / campaign_id / "media" / platform
        try:
            plat_dir.resolve().relative_to(output_resolved)
        except ValueError as exc:
            raise ValueError("非法的作品路径。") from exc
        if not plat_dir.is_dir():
            raise ValueError("找不到对应的作品目录。")
        preferred = plat_dir / f"{platform}_final.mp4"
        if preferred.is_file() and not preferred.is_symlink():
            video_path = preferred
        else:
            finals = sorted(p for p in plat_dir.glob("*_final.mp4") if p.is_file() and not p.is_symlink())
            if not finals:
                raise ValueError("该作品平台下找不到成片 MP4。")
            video_path = finals[0]
        if video_path.resolve() != video_path:
            raise ValueError("视频路径校验失败。")
        meta = _probe_media(video_path)
        sidecar = _find_sidecar_srt(video_path, platform=platform)
        cover_file = next((c for c in [plat_dir / f"{platform}_cover.png", *sorted(plat_dir.glob("*_cover.png"))] if c.is_file()), None)
        plat_label = PLATFORM_LABELS.get(platform, platform)
        src_dict = {
            "source_id": sid,
            "kind": "campaign",
            "title": f"{campaign_id}（{plat_label}）",
            "subtitle": f"已有作品成片 · {campaign_id}",
            "available": True,
            "cached": True,
            "duration_ms": meta["duration_ms"],
            "width": meta["width"],
            "height": meta["height"],
            "has_subtitles": bool(sidecar is not None or meta["has_subtitles"]),
            "video_url": _safe_rel_url(video_path, root),
            "poster_url": _safe_rel_url(cover_file, root) if cover_file else "",
            "campaign_id": campaign_id,
            "platform": platform,
        }
        return video_path, src_dict, sidecar

    if sid.startswith("upload:"):
        upload_id = sid[len("upload:") :]
        if not _UPLOAD_ID_PATTERN.fullmatch(upload_id):
            raise ValueError("上传片源编号格式无效。")
        uploads_root = (_slicer_root(root) / "uploads").resolve()
        upload_dir = (uploads_root / upload_id).resolve()
        try:
            upload_dir.relative_to(uploads_root)
        except ValueError as exc:
            raise ValueError("非法的上传目录路径。") from exc
        meta_file = upload_dir / "meta.json"
        if not meta_file.is_file():
            raise ValueError("找不到该本地上传视频，请重新上传。")
        record = json.loads(meta_file.read_text(encoding="utf-8"))
        video_path = (upload_dir / str(record.get("video_name", ""))).resolve()
        try:
            video_path.relative_to(upload_dir)
        except ValueError as exc:
            raise ValueError("上传视频路径校验失败。") from exc
        if not video_path.is_file():
            raise ValueError("上传视频文件已丢失，请重新上传。")
        meta = _probe_media(video_path)
        sidecar = upload_dir / "subtitles.srt" if (upload_dir / "subtitles.srt").is_file() else None
        poster_file = upload_dir / "poster.png"
        src_dict = {
            "source_id": sid,
            "kind": "upload",
            "title": str(record.get("title") or video_path.stem),
            "subtitle": f"本地上传 · {record.get('original_filename', video_path.name)}",
            "available": True,
            "cached": True,
            "duration_ms": meta["duration_ms"],
            "width": meta["width"],
            "height": meta["height"],
            "has_subtitles": bool(sidecar is not None or meta["has_subtitles"]),
            "video_url": _safe_rel_url(video_path, root),
            "poster_url": _safe_rel_url(poster_file, root) if poster_file.is_file() else "",
            "campaign_id": None,
            "platform": None,
        }
        return video_path, src_dict, sidecar

    raise ValueError(f"不支持的片源编号: {sid}")


# ---------------------------------------------------------------------------
# (B) AI 高光切片分析引擎（可解释 4 维打分 + NMS 去重 + 标题/文案提炼）
# ---------------------------------------------------------------------------
def _classify_slice(text: str) -> tuple[str, str, list[str]]:
    best_cat = "互动高光"
    best_platform = "douyin"
    best_tags = ["#衢州文旅", "#衢有礼", "#南孔圣地衢州有礼"]
    best_hits = 0
    for category, keywords, platform, tags in CATEGORY_RULES:
        hits = sum(2 if len(kw) >= 3 else 1 for kw in keywords if kw in text)
        if hits > best_hits:
            best_hits = hits
            best_cat = category
            best_platform = platform
            best_tags = list(tags)
    return best_cat, best_platform, best_tags


def _category_profile(category: str) -> tuple[str, list[str]]:
    """Return (platform, hashtags) for a fixed category name, without re-reading the transcript."""
    for name, _keywords, platform, tags in CATEGORY_RULES:
        if name == category:
            return platform, list(tags)
    return "douyin", ["#衢州文旅", "#衢有礼", "#南孔圣地衢州有礼"]


def _extract_hook_title(text: str, category: str, matched_entities: list[str]) -> str:
    """基于命中地标/美食实体与原句钩子提炼 <=16 字的高网感标题条。"""
    if any(k in text for k in ("两天一晚", "周末", "高铁")) and any(k in text for k in ("廿八都", "钱江源", "鸭头", "水亭门")):
        return "江浙沪周末2天1晚！衢州抄作业路线"
    if "水亭门" in text and any(k in text for k in ("机位", "蓝调", "出片", "城楼", "夜景")):
        return "水亭门夜游神仙机位！退三步封神"
    if any(k in text for k in ("鸭头", "三头一掌")) and any(k in text for k in ("微辣", "千万别", "双柚汁", "烤饼")):
        return "衢州鸭头千万别乱点！微辣配双柚汁"
    if "烂柯山" in text and any(k in text for k in ("家庙", "南孔", "围棋")):
        return "南孔家庙+烂柯山：一局千年的衢州"

    # 通用实体提炼
    clean_sentences = [s.strip() for s in re.split(r"[。！？!?；;\n]+", text) if s.strip()]
    if matched_entities:
        primary = matched_entities[0]
        secondary = matched_entities[1] if len(matched_entities) > 1 else ""
        if secondary and len(f"{primary}×{secondary}必看攻略") <= 16:
            if category == "鲜辣种草":
                return f"{primary}配{secondary}！鲜辣必吃"[:16]
            if category == "夜游机位":
                return f"{primary}夜拍机位！{secondary}超绝"[:16]
            return f"{primary}×{secondary}精华攻略"[:16]
        # 寻找包含主实体的短句
        for sent in clean_sentences:
            if primary in sent and 6 <= len(sent) <= 16:
                return sent
        prefix_map = {
            "鲜辣种草": f"衢州必吃{primary}！这样点绝了",
            "夜游机位": f"{primary}出片机位！赶紧收藏",
            "南孔围棋": f"走进{primary}！读懂千年衢州",
            "避坑攻略": f"{primary}游玩避坑！看这一条",
            "互动高光": f"衢有礼带逛{primary}高光时刻",
        }
        return prefix_map.get(category, f"{primary}文旅高光时刻")[:16]

    for sent in clean_sentences:
        if len(sent) >= 6:
            return sent[:16]
    return f"衢有礼·{category}精华片段"[:16]


def score_highlight_window(
    text: str,
    start_ms: int,
    end_ms: int,
    min_sec: float = 10.0,
    max_sec: float = 32.0,
    gap_before_ms: int = 400,
    gap_after_ms: int = 400,
    internal_max_gap_ms: int = 0,
) -> dict[str, Any]:
    """可解释 4 维文旅高光打分器（总分 0-100）。"""
    duration_sec = max(0.5, (end_ms - start_ms) / 1000.0)
    cleaned = re.sub(r"\s+", "", text)
    char_count = len(cleaned)

    # 1. 黄金钩子分 (0-30)
    punct_bonus = min(10, (text.count("？") + text.count("?")) * 4 + (text.count("！") + text.count("!")) * 3)
    hook_hits = [kw for kw in HOOK_KEYWORDS if kw in text]
    hook_kw_score = sum(HOOK_KEYWORDS[kw] for kw in hook_hits)
    hook_score = min(30, punct_bonus + hook_kw_score)

    # 2. 衢州文旅密度分 (0-35)
    tourism_hits = [kw for kw in QUZHOU_TOURISM_KEYWORDS if kw in text]
    # 按权重排序匹配到的文旅实体，便于标题和理由引用
    tourism_hits.sort(key=lambda kw: (-QUZHOU_TOURISM_KEYWORDS[kw], -len(kw)))
    tourism_score = min(35, sum(QUZHOU_TOURISM_KEYWORDS[kw] for kw in tourism_hits))

    # 3. 节奏与完整性分 (0-20)
    if 12.0 <= duration_sec <= 28.0:
        dur_score = 10
    elif min_sec <= duration_sec <= max_sec:
        dur_score = 8
    else:
        dist = min(abs(duration_sec - 12.0), abs(duration_sec - 28.0))
        dur_score = max(3, round(10 - dist * 0.5))

    cps = char_count / duration_sec
    if 2.5 <= cps <= 5.5:
        pace_score = 6
    elif 1.6 <= cps <= 7.0:
        pace_score = 4
    else:
        pace_score = 2

    boundary_score = (
        (3 if gap_before_ms >= 450 else (1 if gap_before_ms >= 200 else 0))
        + (3 if gap_after_ms >= 450 else (1 if gap_after_ms >= 200 else 0))
    )
    cohesion_penalty = 5 if internal_max_gap_ms >= 450 else 0
    rhythm_score = max(0, min(20, dur_score + pace_score + boundary_score - cohesion_penalty))

    # 4. 互动转化分 (0-15)
    engage_hits = [kw for kw in ENGAGEMENT_KEYWORDS if kw in text]
    engagement_score = min(15, sum(ENGAGEMENT_KEYWORDS[kw] for kw in engage_hits) + (3 if ("？" in text or "?" in text) else 0))

    raw_total = hook_score + tourism_score + rhythm_score + engagement_score
    # 映射到直观的 60-99 推荐区间
    final_score = max(60, min(99, round(54 + raw_total * 0.45))) if char_count > 0 else 65

    return {
        "score": int(final_score),
        "raw_total": int(raw_total),
        "breakdown": {
            "hook": int(hook_score),
            "tourism": int(tourism_score),
            "rhythm": int(rhythm_score),
            "engagement": int(engagement_score),
        },
        "hook_hits": hook_hits,
        "tourism_hits": tourism_hits,
        "engage_hits": engage_hits,
    }


def apply_nms(
    candidates: list[dict[str, Any]],
    target_count: int,
    max_overlap_ratio: float = 0.15,
    seed: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """按高光分降序执行非极大值抑制（重叠率 <= max_overlap_ratio），返回按时间排序的 Top-N。

    ``seed`` 为已确定的切片（例如大模型已复评的候选），用于补位选片时避开重叠。
    """
    ordered = sorted(
        candidates,
        key=lambda c: (-int(c["score"]), -int(c.get("raw_total", c["score"])), int(c["start_ms"])),
    )
    selected: list[dict[str, Any]] = list(seed or [])
    for cand in ordered:
        if len(selected) >= target_count:
            break
        c_start, c_end = int(cand["start_ms"]), int(cand["end_ms"])
        c_dur = max(1, c_end - c_start)
        overlapped = False
        for kept in selected:
            k_start, k_end = int(kept["start_ms"]), int(kept["end_ms"])
            inter = max(0, min(c_end, k_end) - max(c_start, k_start))
            if inter > 0:
                ratio = inter / min(c_dur, max(1, k_end - k_start))
                if ratio > max_overlap_ratio:
                    overlapped = True
                    break
        if not overlapped:
            selected.append(cand)
    selected.sort(key=lambda c: (int(c["start_ms"]), int(c["end_ms"])))
    return selected


def _build_slice_copy(hook_title: str, subtitle_preview: str, hashtags: list[str], category: str) -> str:
    summary = subtitle_preview.strip()
    if len(summary) > 72:
        summary = summary[:71].rstrip("，。！？ ") + "…"
    tags_str = " ".join(hashtags[:4])
    body = f"{hook_title}\n{summary}" if summary else f"{hook_title}\n跟「衢有礼」一起解锁衢州{category}精彩瞬间！"
    return f"{body}\n{tags_str}（AI数字人辅助生成）"


def _build_reason(scored: dict[str, Any], category: str, duration_sec: float) -> str:
    parts: list[str] = []
    t_hits = scored["tourism_hits"][:3]
    h_hits = scored["hook_hits"][:2]
    if t_hits:
        parts.append(f"高频命中「{' / '.join(t_hits)}」等衢州核心地标美食")
    if h_hits:
        parts.append(f"含「{'、'.join(h_hits)}」强引流钩子")
    if scored["breakdown"]["engagement"] >= 8:
        parts.append("互动转化引导自然")
    if not parts:
        parts.append(f"语义完整、归属「{category}」主题高光")
    parts.append(f"时长 {duration_sec:.1f}s 契合竖屏完播节奏")
    return "，".join(parts) + "。"


def _candidates_for_ai(
    candidates: list[dict[str, Any]],
    duration_ms: int,
    top_per_chapter: int = AI_TOP_WINDOWS,
    chapters: int = 4,
) -> list[dict[str, Any]]:
    """Pick LLM candidates: best rule-scored windows from each time chapter, so the model can
    overrule the keyword scorer instead of only re-ranking what it already liked."""
    if len(candidates) <= top_per_chapter * chapters:
        return list(candidates)
    span = max(1, duration_ms)
    buckets: dict[int, list[dict[str, Any]]] = {}
    for cand in candidates:
        mid = (int(cand["start_ms"]) + int(cand["end_ms"])) // 2
        bucket = min(chapters - 1, max(0, mid * chapters // span))
        buckets.setdefault(bucket, []).append(cand)
    chosen: list[dict[str, Any]] = []
    for bucket in sorted(buckets):
        rows = sorted(buckets[bucket], key=lambda c: (-int(c["score"]), int(c["start_ms"])))
        chosen.extend(rows[:top_per_chapter])
    return chosen


def _apply_ai_judgement(candidate: dict[str, Any], judged: dict[str, Any]) -> None:
    """Merge one LLM judgement into a candidate in place (rule fields kept for provenance)."""
    candidate["rule_score"] = candidate["score"]
    candidate["score"] = live_highlight_ai.blend_score(int(candidate["score"]), int(judged["score"]))
    candidate["ai_score"] = judged["score"]
    candidate["ai_breakdown"] = judged["breakdown"]
    if judged["complete"]:
        candidate["score_breakdown"] = judged["breakdown"]
    category = judged["category"] or candidate["category"]
    if category != candidate["category"]:
        candidate["category"] = category
        candidate["suggested_platform"], candidate["hashtags"] = _category_profile(category)
    candidate["hook_title"] = judged["title"] or candidate["hook_title"]
    if judged["reason"]:
        candidate["reason"] = judged["reason"]
    candidate["copy_caption"] = _build_slice_copy(
        candidate["hook_title"], candidate["subtitle_preview"], candidate["hashtags"], candidate["category"]
    )
    candidate.pop("raw_total", None)


def rerank_with_ai(
    candidates: list[dict[str, Any]],
    duration_ms: int,
    title: str,
    cfg: Any,
    timeout: float = 60.0,
) -> dict[str, Any]:
    """Run LLM reranking over chapter-diverse candidates. Returns status dict; never raises."""
    sent = _candidates_for_ai(candidates, duration_ms)
    try:
        outcome = live_highlight_ai.judge_windows(cfg, title, sent, timeout=timeout)
    except live_highlight_ai.LiveHighlightAIError as exc:
        return {"status": AI_RERANK_RULES, "model": "", "scored": 0, "error": str(exc)}
    judged: dict[int, dict[str, Any]] = outcome["judged"]
    for idx, cand in enumerate(sent):
        if idx in judged:
            _apply_ai_judgement(cand, judged[idx])
    if not judged:
        return {"status": AI_RERANK_RULES, "model": "", "scored": 0, "error": "大模型没有给出任何有效评分。"}
    return {"status": AI_RERANK_MODEL, "model": outcome["model"], "scored": len(judged), "error": ""}


def parse_ai_config(raw: Any) -> Any:
    """Build a request-scoped StudioAI from the optional `ai` block of an analyze request."""
    from pydantic import SecretStr

    from quzhou_ip.studio_ai import StudioAI

    ai = raw if isinstance(raw, dict) else {}
    provider = str(ai.get("copy_provider") or "").strip()
    if provider != "openrouter":
        raise ValueError("AI 高光复评目前仅支持 OpenRouter，请在设置中把文案服务切换为 OpenRouter。")
    key = str(ai.get("copy_key") or "").strip()
    if not key:
        raise ValueError("启用 AI 高光复评前，请先在设置中填写 OpenRouter 密钥。")
    try:
        cfg = StudioAI(
            copy_provider=provider,
            copy_key=SecretStr(key),
            copy_api=str(ai.get("copy_api") or ""),
            copy_model=str(ai.get("copy_model") or ""),
        )
        target = live_highlight_ai.resolve_target(provider, key, cfg.copy_api, cfg.copy_model)
    except Exception as exc:
        raise ValueError(str(exc) or "AI 高光复评设置无效。") from None
    cfg.copy_api = target[0]
    cfg.copy_model = target[2]
    return cfg


def _ai_rerank_summary(status: dict[str, Any] | None) -> dict[str, Any]:
    status = status or {"status": AI_RERANK_RULES, "model": "", "scored": 0, "error": ""}
    return {
        "status": status["status"],
        "model": status["model"],
        "scored": int(status.get("scored") or 0),
        "error": status.get("error") or "",
    }


def _build_silence_fallback_slices(
    video_path: Path,
    duration_ms: int,
    target_count: int,
    min_sec: float,
    max_sec: float,
    has_audio: bool,
) -> list[dict[str, Any]]:
    """无字幕视频降级分析：优先使用 FFmpeg silencedetect 停顿点切分，否则均匀切分。"""
    boundaries = _detect_silence_boundaries(video_path, duration_ms) if has_audio else []
    min_ms = min(round(min_sec * 1000), max(MIN_SLICE_MS, duration_ms))
    max_ms = max(min_ms, round(max_sec * 1000))
    ideal_ms = min(max_ms, max(min_ms, round((min_ms + max_ms) / 2)))

    raw_windows: list[tuple[int, int, str]] = []
    if len(boundaries) >= 2:
        # 从停顿点组合接近 ideal_ms 的自然区间
        n = len(boundaries)
        for i in range(n - 1):
            for j in range(i + 1, n):
                span = boundaries[j] - boundaries[i]
                if min_ms <= span <= max_ms:
                    raw_windows.append((boundaries[i], boundaries[j], "silence"))
                    break

    if len(raw_windows) < target_count:
        # 均匀补足候选区间
        seg_count = max(1, min(target_count, max(1, duration_ms // max(MIN_SLICE_MS, min_ms))))
        step = duration_ms / seg_count
        for idx in range(seg_count):
            s = round(idx * step)
            e = min(duration_ms, round((idx + 1) * step))
            if e - s > max_ms:
                mid = (s + e) // 2
                s = max(0, mid - ideal_ms // 2)
                e = min(duration_ms, s + ideal_ms)
            if e - s >= MIN_SLICE_MS:
                raw_windows.append((s, e, "uniform"))

    fallback_titles = [
        ("开场高光瞬间", "夜游机位", "xiaohongshu"),
        ("核心种草片段", "鲜辣种草", "douyin"),
        ("文旅亮点精华", "南孔围棋", "shipinhao"),
        ("收尾攻略总结", "避坑攻略", "xiaohongshu"),
    ]
    candidates: list[dict[str, Any]] = []
    for idx, (s, e, mode) in enumerate(raw_windows):
        dur_sec = round((e - s) / 1000.0, 2)
        base_title, cat, plat = fallback_titles[idx % len(fallback_titles)]
        score = 78 if mode == "silence" else 72
        if 12.0 <= dur_sec <= 28.0:
            score += 4
        tags = ["#衢州文旅", "#衢有礼", "#直播切片", f"#{cat}"]
        hook_title = f"衢有礼·{base_title}"
        reason = (
            f"未检测到字幕，已通过音频自然停顿点切分，时长 {dur_sec:.1f}s，适合作为「{cat}」引流切片。"
            if mode == "silence"
            else f"无字幕智能节奏切分，时长 {dur_sec:.1f}s，建议补充标题条后发布。"
        )
        candidates.append(
            {
                "start_ms": s,
                "end_ms": e,
                "duration_sec": dur_sec,
                "score": min(85, score),
                "raw_total": score,
                "score_breakdown": {"hook": 16, "tourism": 18, "rhythm": 16, "engagement": 10},
                "category": cat,
                "hook_title": hook_title,
                "subtitle_preview": "（无字幕原片：已按音频停顿与黄金时长自动切分，可手动微调起止点与标题条）",
                "reason": reason,
                "suggested_platform": plat,
                "hashtags": tags,
                "copy_caption": _build_slice_copy(hook_title, "", tags, cat),
                "cover_time_ms": s + (e - s) // 2,
            }
        )
    selected = apply_nms(candidates, target_count=target_count, max_overlap_ratio=0.15)
    for i, item in enumerate(selected, start=1):
        item.pop("raw_total", None)
        item["slice_id"] = f"slice_{i:02d}"
    return selected


def analyze_livestream(root: Path, payload: dict[str, Any]) -> dict[str, Any]:
    """分析指定片源并返回可解释高光切片候选列表。"""
    if not isinstance(payload, dict):
        raise ValueError("分析请求格式无效。")
    source_id = str(payload.get("source_id") or "").strip()
    target_count = payload.get("target_count", 4)
    min_sec = payload.get("min_sec", 10)
    max_sec = payload.get("max_sec", 32)
    custom_srt = payload.get("custom_srt")
    ai_rerank = str(payload.get("ai_rerank") or AI_RERANK_RULES).strip()
    ai_cfg: Any = None

    try:
        target_count = int(target_count)
        min_sec = float(min_sec)
        max_sec = float(max_sec)
    except (TypeError, ValueError) as exc:
        raise ValueError("切片数量或时长参数无效。") from exc

    if not 1 <= target_count <= 8:
        raise ValueError("目标切片数量需在 1 至 8 之间。")
    if min_sec < 2 or max_sec > 180 or max_sec < min_sec:
        raise ValueError("切片时长范围无效，请确保 2 <= 最短秒数 <= 最长秒数 <= 180。")
    if ai_rerank not in (AI_RERANK_MODEL, AI_RERANK_RULES):
        raise ValueError("AI 高光复评选项无效。")
    if ai_rerank == AI_RERANK_MODEL:
        ai_cfg = parse_ai_config(payload.get("ai"))

    video_path, source_dict, sidecar_srt = _resolve_source(root, source_id, auto_prepare_demo=True)
    meta = _probe_media(video_path)
    duration_ms = meta["duration_ms"]
    if duration_ms < MIN_SLICE_MS:
        raise ValueError("视频时长过短（不足 0.5 秒），无法进行切片分析。")

    # 解析字幕优先级：custom_srt -> 旁路 .srt -> 视频内嵌字幕流 -> 无字幕停顿降级
    subtitle_source = "silence_fallback"
    cues: list[dict[str, Any]] = []
    if isinstance(custom_srt, str) and custom_srt.strip():
        cues = parse_srt(custom_srt)
        if cues:
            subtitle_source = "custom"
    if not cues and sidecar_srt and sidecar_srt.is_file():
        cues = parse_srt(sidecar_srt.read_text(encoding="utf-8", errors="ignore"))
        if cues:
            subtitle_source = "sidecar"
    if not cues and meta["has_subtitles"]:
        extracted = _extract_embedded_subtitles(video_path)
        cues = parse_srt(extracted)
        if cues:
            subtitle_source = "embedded"

    # 裁剪越界字幕时间戳
    cues = [
        {
            "index": idx,
            "start_ms": max(0, min(duration_ms, int(c["start_ms"]))),
            "end_ms": max(0, min(duration_ms, int(c["end_ms"]))),
            "text": c["text"],
        }
        for idx, c in enumerate(cues, start=1)
        if int(c["start_ms"]) < duration_ms and int(c["end_ms"]) > int(c["start_ms"])
    ]

    if not cues:
        slices = _build_silence_fallback_slices(
            video_path=video_path,
            duration_ms=duration_ms,
            target_count=target_count,
            min_sec=min_sec,
            max_sec=max_sec,
            has_audio=meta["has_audio"],
        )
        return {
            "source": source_dict,
            "duration_ms": duration_ms,
            "has_subtitles": False,
            "subtitle_source": subtitle_source,
            "subtitle_count": 0,
            "cues": [],
            "slices": slices,
            "ai_rerank": _ai_rerank_summary(
                {
                    "status": AI_RERANK_RULES,
                    "model": "",
                    "scored": 0,
                    "error": "未检测到字幕，无法进行 AI 高光复评，已按音频停顿切分。" if ai_rerank == AI_RERANK_MODEL else "",
                }
            ),
        }

    effective_min_ms = min(round(min_sec * 1000), max(MIN_SLICE_MS, duration_ms - 100))
    effective_max_ms = max(effective_min_ms, round(max_sec * 1000))
    if target_count > 1:
        budget_ms = round(duration_ms / target_count)
        if budget_ms < effective_max_ms:
            effective_max_ms = max(effective_min_ms, min(effective_max_ms, max(round(effective_min_ms * 1.25), round(budget_ms * 1.15))))

    candidates: list[dict[str, Any]] = []
    n = len(cues)
    for i in range(n):
        start_ms = cues[i]["start_ms"]
        gap_before = start_ms - cues[i - 1]["end_ms"] if i > 0 else 600
        internal_max_gap = 0
        for j in range(i, n):
            if j > i:
                internal_max_gap = max(internal_max_gap, cues[j]["start_ms"] - cues[j - 1]["end_ms"])
            end_ms = cues[j]["end_ms"]
            span_ms = end_ms - start_ms
            if span_ms > effective_max_ms:
                break
            if span_ms < effective_min_ms and not (i == 0 and j == n - 1):
                continue
            gap_after = cues[j + 1]["start_ms"] - end_ms if j + 1 < n else 600
            # 略微向外留白 150ms 让口播起止更自然，但不越过相邻句或视频边界
            pad_start = max(0 if i == 0 else cues[i - 1]["end_ms"], start_ms - 150)
            pad_end = min(duration_ms if j + 1 == n else cues[j + 1]["start_ms"], end_ms + 150)
            if pad_end - pad_start < MIN_SLICE_MS:
                continue

            window_text = " ".join(c["text"] for c in cues[i : j + 1])
            scored = score_highlight_window(
                text=window_text,
                start_ms=pad_start,
                end_ms=pad_end,
                min_sec=min_sec,
                max_sec=max_sec,
                gap_before_ms=gap_before,
                gap_after_ms=gap_after,
                internal_max_gap_ms=internal_max_gap,
            )
            category, suggested_platform, hashtags = _classify_slice(window_text)
            hook_title = _extract_hook_title(window_text, category, scored["tourism_hits"])
            dur_sec = round((pad_end - pad_start) / 1000.0, 2)
            cover_ms = pad_start + round((pad_end - pad_start) * 0.42)
            candidates.append(
                {
                    "start_ms": pad_start,
                    "end_ms": pad_end,
                    "duration_sec": dur_sec,
                    "score": scored["score"],
                    "raw_total": scored["raw_total"],
                    "score_breakdown": scored["breakdown"],
                    "category": category,
                    "hook_title": hook_title,
                    "subtitle_preview": window_text,
                    "reason": _build_reason(scored, category, dur_sec),
                    "suggested_platform": suggested_platform,
                    "hashtags": hashtags,
                    "copy_caption": _build_slice_copy(hook_title, window_text, hashtags, category),
                    "cover_time_ms": cover_ms,
                }
            )

    # 若字幕总跨度非常短导致无常规候选，退回整段字幕作为 1 条切片
    if not candidates:
        s_ms = cues[0]["start_ms"]
        e_ms = min(duration_ms, max(s_ms + MIN_SLICE_MS, cues[-1]["end_ms"]))
        window_text = " ".join(c["text"] for c in cues)
        scored = score_highlight_window(window_text, s_ms, e_ms, min_sec, max_sec)
        category, suggested_platform, hashtags = _classify_slice(window_text)
        hook_title = _extract_hook_title(window_text, category, scored["tourism_hits"])
        dur_sec = round((e_ms - s_ms) / 1000.0, 2)
        candidates.append(
            {
                "start_ms": s_ms,
                "end_ms": e_ms,
                "duration_sec": dur_sec,
                "score": scored["score"],
                "raw_total": scored["raw_total"],
                "score_breakdown": scored["breakdown"],
                "category": category,
                "hook_title": hook_title,
                "subtitle_preview": window_text,
                "reason": _build_reason(scored, category, dur_sec),
                "suggested_platform": suggested_platform,
                "hashtags": hashtags,
                "copy_caption": _build_slice_copy(hook_title, window_text, hashtags, category),
                "cover_time_ms": s_ms + (e_ms - s_ms) // 2,
            }
        )

    rerank_status: dict[str, Any] | None = None
    if ai_rerank == AI_RERANK_MODEL:
        rerank_status = rerank_with_ai(candidates, duration_ms, str(source_dict.get("title") or ""), ai_cfg)

    if rerank_status and rerank_status.get("status") == AI_RERANK_MODEL:
        # Blended scores only exist for judged candidates; mixing them with raw rule scores
        # would let unjudged windows outrank the model's picks. Judged windows come first,
        # and unjudged ones only fill the remaining slots when the model falls short.
        judged = [c for c in candidates if c.get("ai_score") is not None]
        rest = [c for c in candidates if c.get("ai_score") is None]
        selected = apply_nms(judged, target_count=target_count, max_overlap_ratio=0.15)
        if len(selected) < target_count:
            selected = apply_nms(rest, target_count=target_count, max_overlap_ratio=0.15, seed=selected)
    else:
        selected = apply_nms(candidates, target_count=target_count, max_overlap_ratio=0.15)
    for idx, item in enumerate(selected, start=1):
        item.pop("raw_total", None)
        item["slice_id"] = f"slice_{idx:02d}"

    return {
        "source": source_dict,
        "duration_ms": duration_ms,
        "has_subtitles": True,
        "subtitle_source": subtitle_source,
        "subtitle_count": len(cues),
        "cues": cues,
        "slices": selected,
        "ai_rerank": _ai_rerank_summary(rerank_status),
    }


# ---------------------------------------------------------------------------
# (C) 批量引流切片与封面导出引擎
# ---------------------------------------------------------------------------
def validate_export_slices(slices: Any, duration_ms: int) -> list[dict[str, Any]]:
    """严格校验批量导出切片列表（1–12 条，每条 >= 500ms 且不越界）。"""
    if not isinstance(slices, list) or not 1 <= len(slices) <= MAX_EXPORT_SLICES:
        raise ValueError(f"请选择 1 至 {MAX_EXPORT_SLICES} 条切片进行导出。")

    validated: list[dict[str, Any]] = []
    for idx, raw in enumerate(slices, start=1):
        if not isinstance(raw, dict):
            raise ValueError(f"第 {idx} 条切片参数格式无效。")
        start_ms = raw.get("start_ms")
        end_ms = raw.get("end_ms")
        if type(start_ms) is not int or type(end_ms) is not int:
            raise ValueError(f"第 {idx} 条切片的起止时间必须为整数毫秒。")
        if start_ms < 0 or end_ms > duration_ms + 150:
            raise ValueError(f"第 {idx} 条切片时间超出原片范围（0 - {duration_ms}ms）。")
        clamped_end = min(duration_ms, end_ms)
        if clamped_end - start_ms < MIN_SLICE_MS:
            raise ValueError(f"第 {idx} 条切片时长不足 0.5 秒。")

        raw_id = str(raw.get("slice_id") or f"slice_{idx:02d}").strip()
        safe_id = re.sub(r"[^A-Za-z0-9_-]", "", raw_id)[:32] or f"slice_{idx:02d}"
        hook_title = str(raw.get("hook_title") or "").strip()[:40]
        category = str(raw.get("category") or "直播切片").strip()[:16] or "直播切片"
        hashtags_raw = raw.get("hashtags")
        hashtags = (
            [str(tag).strip()[:24] for tag in hashtags_raw if str(tag).strip()][:6]
            if isinstance(hashtags_raw, list)
            else ["#衢州文旅", "#衢有礼", "#直播切片"]
        )
        copy_caption = str(raw.get("copy_caption") or "").strip()
        if not copy_caption:
            copy_caption = _build_slice_copy(hook_title or f"衢有礼·{category}", "", hashtags, category)

        cover_time = raw.get("cover_time_ms")
        if type(cover_time) is int and start_ms <= cover_time <= clamped_end:
            cover_ms = cover_time
        else:
            cover_ms = start_ms + round((clamped_end - start_ms) * 0.42)

        validated.append(
            {
                "slice_id": safe_id,
                "start_ms": start_ms,
                "end_ms": clamped_end,
                "hook_title": hook_title,
                "category": category,
                "hashtags": hashtags,
                "copy_caption": copy_caption,
                "cover_time_ms": cover_ms,
            }
        )
    return validated


def _load_source_cues(
    video_path: Path,
    sidecar_srt: Path | None,
    has_embedded_subs: bool,
    custom_srt: str | None,
) -> list[dict[str, Any]]:
    if isinstance(custom_srt, str) and custom_srt.strip():
        parsed = parse_srt(custom_srt)
        if parsed:
            return parsed
    if sidecar_srt and sidecar_srt.is_file():
        parsed = parse_srt(sidecar_srt.read_text(encoding="utf-8", errors="ignore"))
        if parsed:
            return parsed
    if has_embedded_subs:
        extracted = _extract_embedded_subtitles(video_path)
        parsed = parse_srt(extracted)
        if parsed:
            return parsed
    return []


def _export_single_slice(
    source_video: Path,
    meta: dict[str, Any],
    slice_spec: dict[str, Any],
    all_cues: list[dict[str, Any]],
    batch_dir: Path,
    aspect_mode: str,
    burn_title_bar: bool,
    burn_subtitles: bool,
    generate_cover: bool,
    show_disclosure: bool,
) -> dict[str, Any]:
    src_w = max(2, int(meta["width"] or 1280))
    src_h = max(2, int(meta["height"] or 720))
    has_audio = bool(meta["has_audio"])
    start_ms = slice_spec["start_ms"]
    end_ms = slice_spec["end_ms"]
    start_sec = start_ms / 1000.0
    dur_sec = (end_ms - start_ms) / 1000.0
    sid = slice_spec["slice_id"]

    if aspect_mode == "9:16":
        out_w, out_h = 1080, 1920
    else:
        out_w = max(2, (src_w // 2) * 2)
        out_h = max(2, (src_h // 2) * 2)

    video_dest = batch_dir / f"{sid}.mp4"
    cover_dest = batch_dir / f"{sid}_cover.png"
    srt_dest = batch_dir / f"{sid}.srt"

    shifted_cues = shift_subtitles(all_cues, start_ms, end_ms)
    srt_written = False
    if shifted_cues:
        srt_text = render_srt(shifted_cues)
        if srt_text.strip():
            srt_dest.write_text(srt_text, encoding="utf-8")
            srt_written = True

    with tempfile.TemporaryDirectory(dir=batch_dir) as tmp_dir_str:
        tmp_dir = Path(tmp_dir_str)
        extra_inputs: list[str] = []
        filter_parts: list[str] = []

        # 基础画面裁切 / 9:16 智能虚化背景构图
        if aspect_mode == "9:16" and src_w >= src_h:
            fg_h = max(2, (round(src_h * (out_w / src_w)) // 2) * 2)
            fg_h = min(out_h, fg_h)
            filter_parts.append(
                "[0:v]split=2[vbg][vfg];"
                f"[vbg]scale={out_w}:{out_h}:force_original_aspect_ratio=increase,"
                f"crop={out_w}:{out_h},gblur=sigma=26,eq=brightness=-0.12:saturation=0.82,setsar=1[bg];"
                f"[vfg]scale={out_w}:{fg_h},setsar=1[fg];"
                "[bg][fg]overlay=(W-w)/2:(H-h)/2[canvas0]"
            )
        elif aspect_mode == "9:16":
            filter_parts.append(
                f"[0:v]scale={out_w}:{out_h}:force_original_aspect_ratio=increase,"
                f"crop={out_w}:{out_h},setsar=1[canvas0]"
            )
        else:
            filter_parts.append(f"[0:v]scale={out_w}:{out_h},setsar=1[canvas0]")

        current_v = "[canvas0]"
        next_input_idx = 1

        # 1. 顶部国风标题条 + 底部合规水印叠加层
        if burn_title_bar or show_disclosure:
            chrome_png = _render_slice_chrome_png(
                out_path=tmp_dir / "chrome.png",
                width=out_w,
                height=out_h,
                hook_title=slice_spec["hook_title"],
                category=slice_spec["category"],
                burn_title_bar=burn_title_bar,
                show_disclosure=show_disclosure,
            )
            extra_inputs.extend(["-i", str(chrome_png)])
            next_label = f"[v_chrome]"
            filter_parts.append(f"{current_v}[{next_input_idx}:v]overlay=0:0{next_label}")
            current_v = next_label
            next_input_idx += 1

        # 2. 硬字幕烧录（使用 Pillow 透明字幕卡 + FFmpeg timed overlay，100% 不依赖 libass）
        if burn_subtitles and shifted_cues:
            for c_idx, cue in enumerate(shifted_cues[:MAX_BURNED_SUBTITLE_CARDS]):
                card_path, pos_x, pos_y = _render_subtitle_card_png(
                    out_path=tmp_dir / f"sub_{c_idx:02d}.png",
                    canvas_w=out_w,
                    canvas_h=out_h,
                    text=cue["text"],
                )
                s_t = cue["start_ms"] / 1000.0
                e_t = cue["end_ms"] / 1000.0
                extra_inputs.extend(["-i", str(card_path)])
                next_label = f"[v_sub_{c_idx}]"
                filter_parts.append(
                    f"{current_v}[{next_input_idx}:v]overlay=x={pos_x}:y={pos_y}:enable='between(t,{s_t:.3f},{e_t:.3f})'{next_label}"
                )
                current_v = next_label
                next_input_idx += 1

        # 3. 软字幕轨（外挂 .srt 同步封入 MP4 mov_text）
        srt_input_idx: int | None = None
        if srt_written:
            extra_inputs.extend(["-i", str(srt_dest)])
            srt_input_idx = next_input_idx
            next_input_idx += 1

        tmp_mp4 = tmp_dir / f"{sid}.mp4"
        cmd = [
            "ffmpeg",
            "-nostdin",
            "-y",
            "-v",
            "error",
            "-ss", f"{start_sec:.3f}",
            "-t", f"{dur_sec:.3f}",
            "-i", str(source_video),
            *extra_inputs,
            "-filter_complex", ";".join(filter_parts),
            "-map", current_v,
            *(
                ["-map", "0:a:0", "-c:a", "aac", "-b:a", "160k"]
                if has_audio
                else []
            ),
            *(
                ["-map", f"{srt_input_idx}:s:0", "-c:s", "mov_text"]
                if srt_input_idx is not None
                else []
            ),
            "-c:v", "libx264",
            "-preset", "veryfast",
            "-crf", "20",
            "-pix_fmt", "yuv420p",
            "-movflags", "+faststart",
            str(tmp_mp4),
        ]
        try:
            subprocess.run(cmd, check=True, capture_output=True, timeout=300)
        except (OSError, subprocess.SubprocessError) as exc:
            raise RuntimeError(f"切片 {sid} 导出失败，请检查 FFmpeg 与磁盘空间。") from exc
        tmp_mp4.replace(video_dest)

        # 4. 生成国风封面 PNG（从原片真实帧合成，避免标题条重叠）
        cover_written = False
        if generate_cover:
            raw_frame = tmp_dir / "raw_frame.png"
            if _extract_poster_frame(source_video, raw_frame, time_ms=slice_spec["cover_time_ms"]):
                _compose_cover_png(
                    raw_frame_path=raw_frame,
                    out_cover_path=cover_dest,
                    target_w=out_w,
                    target_h=out_h,
                    hook_title=slice_spec["hook_title"],
                    category=slice_spec["category"],
                    duration_sec=dur_sec,
                    show_disclosure=show_disclosure,
                )
                cover_written = cover_dest.is_file()

    return {
        "slice_id": sid,
        "hook_title": slice_spec["hook_title"],
        "category": slice_spec["category"],
        "start_ms": start_ms,
        "end_ms": end_ms,
        "duration_sec": round(dur_sec, 2),
        "resolution": f"{out_w}x{out_h}",
        "video_path": video_dest,
        "cover_path": cover_dest if cover_written else None,
        "srt_path": srt_dest if srt_written else None,
        "hashtags": slice_spec["hashtags"],
        "copy_caption": slice_spec["copy_caption"],
    }


def export_live_slices(root: Path, payload: dict[str, Any]) -> dict[str, Any]:
    """批量导出选中的高光引流切片 MP4、封面 PNG、SRT 字幕与 manifest.json（非破坏性，绝不修改原片）。"""
    if not isinstance(payload, dict):
        raise ValueError("导出请求格式无效。")
    source_id = str(payload.get("source_id") or "").strip()
    aspect_mode = str(payload.get("aspect_mode") or "9:16").strip()
    if aspect_mode not in {"9:16", "keep"}:
        raise ValueError("画幅模式仅支持 9:16 或 keep。")

    burn_title_bar = bool(payload.get("burn_title_bar", True))
    burn_subtitles = bool(payload.get("burn_subtitles", True))
    generate_cover = bool(payload.get("generate_cover", True))
    show_disclosure = bool(payload.get("show_disclosure", True))
    custom_srt = payload.get("custom_srt")

    source_video, source_dict, sidecar_srt = _resolve_source(root, source_id, auto_prepare_demo=True)
    meta = _probe_media(source_video)
    duration_ms = meta["duration_ms"]
    if duration_ms < MIN_SLICE_MS:
        raise ValueError("原片时长不足 0.5 秒，无法导出切片。")

    validated_slices = validate_export_slices(payload.get("slices"), duration_ms)
    # 去重 slice_id 防止相互覆盖
    seen_ids: set[str] = set()
    for idx, item in enumerate(validated_slices, start=1):
        if item["slice_id"] in seen_ids:
            item["slice_id"] = f"{item['slice_id']}_{idx:02d}"
        seen_ids.add(item["slice_id"])

    all_cues = _load_source_cues(source_video, sidecar_srt, meta["has_subtitles"], custom_srt)

    batch_id = f"batch_{time.strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"
    batch_dir = _slicer_root(root) / "exports" / batch_id
    batch_dir.mkdir(parents=True, exist_ok=True)

    exported_records: list[dict[str, Any]] = []
    for spec in validated_slices:
        raw_out = _export_single_slice(
            source_video=source_video,
            meta=meta,
            slice_spec=spec,
            all_cues=all_cues,
            batch_dir=batch_dir,
            aspect_mode=aspect_mode,
            burn_title_bar=burn_title_bar,
            burn_subtitles=burn_subtitles,
            generate_cover=generate_cover,
            show_disclosure=show_disclosure,
        )
        exported_records.append(
            {
                "slice_id": raw_out["slice_id"],
                "hook_title": raw_out["hook_title"],
                "category": raw_out["category"],
                "start_ms": raw_out["start_ms"],
                "end_ms": raw_out["end_ms"],
                "duration_sec": raw_out["duration_sec"],
                "resolution": raw_out["resolution"],
                "video_url": _safe_rel_url(raw_out["video_path"], root),
                "cover_url": _safe_rel_url(raw_out["cover_path"], root) if raw_out["cover_path"] else "",
                "srt_url": _safe_rel_url(raw_out["srt_path"], root) if raw_out["srt_path"] else "",
                "hashtags": raw_out["hashtags"],
                "copy_caption": raw_out["copy_caption"],
            }
        )

    export_dir_rel = batch_dir.resolve().relative_to(root.resolve()).as_posix()
    result = {
        "batch_id": batch_id,
        "source_id": source_id,
        "source_title": source_dict["title"],
        "export_dir_rel": export_dir_rel,
        "aspect_mode": aspect_mode,
        "total_exported": len(exported_records),
        "slices": exported_records,
    }
    (batch_dir / "manifest.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return result
