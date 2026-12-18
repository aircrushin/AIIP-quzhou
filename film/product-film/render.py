#!/usr/bin/env python3
"""《衢有礼内容工坊》30 秒产品展示片 · 渲染器。

三段结构：
  01 本地跑，成本几乎为零       —— 真实数字人素材 + 成本对照
  02 Skill + MCP，在帝王蟹里调用 —— 实时调用本机 MCP 得到真实分镜结果
  03 24h 实时互动数字人直播      —— 真实 CDP 录屏（火山 FlowAct-R1）

输出：film/product-film/out/quyouli-product-30s.mp4（1920×1080 / 30fps / H.264）
"""
from __future__ import annotations

import argparse
import json
import math
import subprocess
import sys
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

W, H, FPS = 1920, 1080, 30
ROOT = Path(__file__).resolve().parents[2]
WORK = Path(__file__).resolve().parent / 'work'
OUT = Path(__file__).resolve().parent / 'out'

# —— 品牌色 ——
INK = (10, 17, 18)
CELADON = (28, 61, 58)
VERMILION = (184, 59, 42)
GOLD = (201, 154, 78)
PAPER = (247, 242, 233)
MIST = (214, 226, 222)

F_SERIF_BLACK = ('/System/Library/Fonts/Supplemental/Songti.ttc', 0)
F_SERIF_BOLD = ('/System/Library/Fonts/Supplemental/Songti.ttc', 1)
F_SERIF_LIGHT = ('/System/Library/Fonts/Supplemental/Songti.ttc', 3)
F_SANS_BOLD = ('/System/Library/Fonts/Hiragino Sans GB.ttc', 2)
F_SANS = ('/System/Library/Fonts/Hiragino Sans GB.ttc', 0)
F_NUM = ('/System/Library/Fonts/Supplemental/Didot.ttc', 2)


@lru_cache(maxsize=256)
def font(face, size):
    path, index = face
    return ImageFont.truetype(path, size, index=index)


# —— 缓动 ——
def clamp(v, lo=0.0, hi=1.0):
    return max(lo, min(hi, v))


def ease_out(t):
    t = clamp(t)
    return 1 - (1 - t) ** 3


def ease_io(t):
    t = clamp(t)
    return 4 * t ** 3 if t < 0.5 else 1 - (-2 * t + 2) ** 3 / 2


def back_out(t):
    t = clamp(t)
    c = 1.70158
    return 1 + (c + 1) * (t - 1) ** 3 + c * (t - 1) ** 2


def ramp(t, start, dur):
    return clamp((t - start) / dur)


def fade(t, start, dur=0.4, out=None):
    """淡入（out 给定时在 out 处淡出）。"""
    a = ease_out(ramp(t, start, dur))
    if out is not None:
        a *= 1 - ease_io(ramp(t, out, 0.35))
    return a


# —— 基础合成 ——
def vgrad(w, h, top, bottom):
    """两色竖向渐变（纯 Pillow）。"""
    col = Image.new('RGB', (1, 256))
    d = ImageDraw.Draw(col)
    for y in range(256):
        k = y / 255
        d.point((0, y), fill=tuple(int(top[i] + (bottom[i] - top[i]) * k) for i in range(3)))
    return col.resize((w, h), Image.BILINEAR)


def glow(size, color, alpha=90, blur=120):
    layer = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    cx, cy = size
    d.ellipse([cx - blur * 2, cy - blur * 2, cx + blur * 2, cy + blur * 2], fill=(*color, alpha))
    return layer.filter(ImageFilter.GaussianBlur(blur))


_GRAIN = None


def _grain_layer():
    """一张可循环的细颗粒噪点（Pillow），用来给数码感画面加胶片颗粒。"""
    global _GRAIN
    if _GRAIN is None:
        import random
        random.seed(7)
        small = Image.new('L', (W // 2, H // 2))
        px = small.load()
        for y in range(H // 2):
            for x in range(W // 2):
                px[x, y] = 118 + int(random.gauss(0, 12))
        small = small.resize((W, H), Image.BILINEAR)
        _GRAIN = Image.merge('RGB', (small, small, small))
    return _GRAIN


def add_grain(img, strength=0.04):
    """细颗粒：只把极轻微的噪声叠到画面上（低强度，保对比度）。"""
    return Image.blend(img.convert('RGB'), _grain_layer(), strength)


def vignette(img, strength=0.45):
    """四角压暗：中心保持原色，越靠边越暗。"""
    m = Image.new('L', (W, H), 0)
    d = ImageDraw.Draw(m)
    # 中心椭圆填 255（不压暗），外圈向 0 过渡
    d.ellipse([-W * 0.15, -H * 0.15, W * 1.15, H * 1.15], fill=255)
    d.ellipse([-W * 0.35, -H * 0.35, W * 1.35, H * 1.35], fill=0)
    m = m.filter(ImageFilter.GaussianBlur(min(W, H) * 0.22))
    # 把蒙版整体抬到 [1-strength, 1]，即最暗处只压到 (1-strength)
    lo = int(255 * (1 - clamp(strength)))
    m = m.point(lambda v: lo + int((255 - lo) * v / 255))
    dark = Image.new('RGB', (W, H), (0, 0, 0))
    return Image.composite(img.convert('RGB'), dark, m)


def ken_burns(src: Image.Image, t, dur, z0=1.0, z1=1.06, pan=(0, 0), anchor=(0.5, 0.5)):
    """整幅推拉。anchor 指定初始取景中心（0–1，相对画面），pan 在其基础上偏移。"""
    z = z0 + (z1 - z0) * ease_io(clamp(t / dur))
    w, h = src.size
    cw, ch = w / z, h / z
    cx = w * anchor[0] + pan[0] * (w - cw) / 2
    cy = h * anchor[1] + pan[1] * (h - ch) / 2
    cx = clamp(cx, cw / 2, w - cw / 2)
    cy = clamp(cy, ch / 2, h - ch / 2)
    box = (cx - cw / 2, cy - ch / 2, cx + cw / 2, cy + ch / 2)
    return src.resize((W, H), Image.LANCZOS, box=box).convert('RGB')


def rounded(img, radius):
    mask = Image.new('L', img.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, img.size[0] - 1, img.size[1] - 1], radius, fill=255)
    out = img.convert('RGBA')
    out.putalpha(mask)
    return out


def shadowed(card, blur=40, spread=(0, 22), alpha=150):
    pad = blur * 2
    canvas = Image.new('RGBA', (card.size[0] + pad * 2, card.size[1] + pad * 2), (0, 0, 0, 0))
    sh = Image.new('RGBA', card.size, (0, 0, 0, alpha))
    sh.putalpha(card.getchannel('A').filter(ImageFilter.GaussianBlur(blur)))
    canvas.alpha_composite(sh, (pad + spread[0], pad + spread[1]))
    canvas.alpha_composite(card, (pad, pad))
    return canvas, pad


def paste_scaled(base, layer, xy, scale=1.0, alpha=1.0):
    if scale <= 0.001 or alpha <= 0.001:
        return
    if scale != 1.0:
        layer = layer.resize((max(1, int(layer.width * scale)), max(1, int(layer.height * scale))), Image.LANCZOS)
    if alpha < 1.0:
        a = layer.getchannel('A').point(lambda v: int(v * alpha))
        layer = layer.copy()
        layer.putalpha(a)
    base.alpha_composite(layer, (int(xy[0]), int(xy[1])))


def text(draw, xy, s, face, size, fill, anchor='la', spacing=0, stroke=0, stroke_fill=None):
    f = font(face, size)
    if spacing:
        x, y = xy
        for ch in s:
            draw.text((x, y), ch, font=f, fill=fill, anchor=anchor, stroke_width=stroke, stroke_fill=stroke_fill)
            x += f.getlength(ch) + spacing
        return x
    draw.text(xy, s, font=f, fill=fill, anchor=anchor, stroke_width=stroke, stroke_fill=stroke_fill)
    return xy[0] + f.getlength(s)


def text_w(s, face, size, spacing=0):
    f = font(face, size)
    return f.getlength(s) + spacing * max(0, len(s) - 1)


def wrap(s, face, size, max_w):
    """按像素宽度折行（中文按字断，够用）。"""
    f = font(face, size)
    lines, cur = [], ''
    for ch in s:
        if f.getlength(cur + ch) > max_w and cur:
            lines.append(cur)
            cur = ch
        else:
            cur += ch
    if cur:
        lines.append(cur)
    return lines


def wipe_reveal(layer, t, start, dur, direction='left'):
    """从左向右擦出（用于标题）。"""
    p = ease_io(ramp(t, start, dur))
    if p <= 0:
        return None
    if p >= 1:
        return layer
    out = layer.copy()
    mask = Image.new('L', layer.size, 0)
    ImageDraw.Draw(mask).rectangle([0, 0, int(layer.width * p), layer.height], fill=255)
    out.putalpha(Image.composite(layer.getchannel('A'), Image.new('L', layer.size, 0), mask))
    return out


def seigaiha(base, alpha=16, step=70, color=GOLD, t=0.0):
    """淡淡的海浪纹（宣纸底纹）。"""
    layer = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    r = step
    for row, y in enumerate(range(-r, H + r * 2, r // 2)):
        off = (row % 2) * r
        for x in range(-r * 2 + off, W + r * 2, r * 2):
            for k in range(3):
                rr = r - k * (r // 3)
                d.arc([x - rr, y - rr // 2, x + rr, y + rr // 2 * 1.6], 180, 360, fill=(*color, alpha), width=2)
    return layer


# ———————————————————————————————— 素材 ————————————————————————————————
def load_heroes():
    heroes = {}
    heroes['zuoyi'] = Image.open(WORK / 'assets' / 'zuoyi_clean.png').convert('RGB')
    heroes['idle'] = Image.open(WORK / 'assets' / 'explain_clean.png').convert('RGB')
    return heroes


def live_frames():
    """真实录屏帧（1920×1080），带时间戳。"""
    d = WORK / 'rec' / 'volc'
    ts = json.load(open(d / 'timestamps.json'))
    t0 = float(ts[0]['t'])
    return [(float(r['t']) - t0, d / r['f'].replace('.json', '.jpg')) for r in ts if (d / r['f'].replace('.json', '.jpg')).exists()]


def live_at(frames, t):
    """按相对时间取录屏帧。"""
    lo, hi = 0, len(frames) - 1
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if frames[mid][0] <= t:
            lo = mid
        else:
            hi = mid - 1
    return Image.open(frames[lo][1]).convert('RGB')


# ———————————————————————————————— 片头 0–3.4s ————————————————————————————————
def scene_open(t, heroes):
    """黑场起：左侧标题，右侧小礼作揖（柔边人像卡），慢推。"""
    src = heroes['zuoyi']
    canvas = vgrad(W, H, (20, 40, 38), (7, 11, 12)).convert('RGBA')
    canvas.alpha_composite(seigaiha(canvas, alpha=9))
    canvas.alpha_composite(glow((W - 520, 330), GOLD, 34, 220))

    # 右侧人像：3:4 源，铺满右半幅，左缘羽化融进底色
    ph_w, ph_h = 980, 1080
    z = 1.0 + 0.06 * ease_io(clamp(t / 3.4))
    cw = src.width / z
    chh = cw * ph_h / ph_w
    cy = clamp(src.height * 0.40, chh / 2, src.height - chh / 2)
    panel = src.crop((src.width / 2 - cw / 2, cy - chh / 2, src.width / 2 + cw / 2, cy + chh / 2)).resize((ph_w, ph_h), Image.LANCZOS).convert('RGBA')
    # 羽化蒙版：左缘水平渐隐，上下留一点暗边（一维渐变，避免逐像素循环）
    hg = Image.new('L', (ph_w, 1))
    hp = hg.load()
    for xx in range(ph_w):
        hp[xx, 0] = int(255 * clamp((xx - ph_w * 0.02) / (ph_w * 0.42)) ** 1.3)
    vg = Image.new('L', (1, ph_h))
    vp = vg.load()
    for yy in range(ph_h):
        vp[0, yy] = int(255 * clamp(min(yy, ph_h - yy) / 120.0))
    m = Image.eval(hg.resize((ph_w, ph_h), Image.NEAREST), lambda v: v)
    m = Image.composite(m, Image.new('L', (ph_w, ph_h), 0), vg.resize((ph_w, ph_h), Image.NEAREST))
    panel.putalpha(m)
    # 轻微提亮人物，压暗边缘
    px0 = W - ph_w + int((1 - ease_out(ramp(t, 0.0, 1.2))) * 50)
    canvas.alpha_composite(panel, (px0, 0))
    # 画面右侧再叠一层青瓷色，统一色调
    tint = Image.new('RGBA', (W, H), (*CELADON, 46))
    canvas.alpha_composite(tint)

    # 标题层
    title = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(title)
    x0, y0 = 132, 372
    # 竖排小字
    vert = fade(t, 0.35, 0.5)
    if vert > 0:
        lab = Image.new('RGBA', (40, 260), (0, 0, 0, 0))
        dd = ImageDraw.Draw(lab)
        for i, ch in enumerate('衢州文旅·AI 数字人 IP'):
            dd.text((20, i * 22), ch, font=font(F_SERIF_LIGHT, 15), fill=(*MIST, int(255 * vert)), anchor='ma')
        canvas.alpha_composite(lab, (86, y0 + 6))

    words = ['一个能被认出的', '衢州人。']
    for i, w in enumerate(words):
        size = 88 if i == 0 else 112
        face = F_SERIF_BOLD if i == 0 else F_SERIF_BLACK
        a = fade(t, 0.25 + i * 0.22, 0.55)
        dy = (1 - ease_out(ramp(t, 0.25 + i * 0.22, 0.6))) * 26
        if a > 0:
            col = (*PAPER, int(255 * a)) if i == 0 else (*GOLD, int(255 * a))
            d.text((x0, y0 + i * 140 + dy), w, font=font(face, size), fill=col)

    # 品牌条
    a = fade(t, 1.35, 0.6)
    if a > 0:
        d.rectangle([x0, y0 + 284, x0 + 62 * ease_out(ramp(t, 1.35, 0.6)), y0 + 288], fill=(*VERMILION, int(255 * a)))
        d.text((x0, y0 + 312), '衢有礼  QuYouli · 南孔圣地，衢州有礼', font=font(F_SANS, 28), fill=(*MIST, int(210 * a)))

    # 关键词
    keys = ['形象', '本地', '可调用']
    for i, k in enumerate(keys):
        a = fade(t, 1.75 + i * 0.12, 0.4)
        if a <= 0:
            continue
        bx = x0 + i * 132
        d.rounded_rectangle([bx, y0 + 376, bx + 112, y0 + 420], 22, outline=(*GOLD, int(190 * a)), width=2)
        d.text((bx + 56, y0 + 398), k, font=font(F_SANS, 24), fill=(*PAPER, int(230 * a)), anchor='mm')
    canvas.alpha_composite(title)
    return canvas.convert('RGB')


# ———————————————————————————————— 01 本地性价比 3.4–9.4s ————————————————————————————————
def scene_cost(t, heroes):
    """宣纸底 + 实拍卡 + 成本对照。"""
    dur = 6.0
    tt = t - 3.4
    # 底色：青瓷黛→墨 的斜向渐变
    bg = vgrad(W, H, (18, 36, 34), (8, 13, 14)).convert('RGBA')
    bg.alpha_composite(seigaiha(bg, alpha=10, t=tt))
    # 右下方暖光
    bg.alpha_composite(glow((W - 240, H - 120), GOLD, 46, 160))
    # 左侧实拍：同一段素材的讲解动作（真实数字人视频帧）
    x0 = 104
    pad_card = 18
    card_w, card_h = 560, 760
    cw, chh = card_w - pad_card * 2, card_h - pad_card * 2
    still = heroes['idle']
    # 在整段素材上做一个缓慢推近，避免静止
    box_w = still.width / 1.1
    box_h = box_w * chh / cw
    cx = still.width * 0.5
    cy = still.height * 0.40
    crop = still.crop((cx - box_w / 2, cy - box_h / 2, cx + box_w / 2, cy + box_h / 2)).resize((cw, chh), Image.LANCZOS)
    card = Image.new('RGBA', (card_w, card_h), (*PAPER, 255))
    inner = rounded(crop.convert('RGBA'), 26)
    card.alpha_composite(inner, (pad_card, pad_card))
    # 卡片上盖一个品牌小标签
    d = ImageDraw.Draw(card)
    d.rounded_rectangle([pad_card + 22, pad_card + 22, pad_card + 22 + 186, pad_card + 22 + 46], 23, fill=(*INK, 190))
    d.text((pad_card + 22 + 93, pad_card + 22 + 23), '同一个形象 · 本地生成', font=font(F_SANS, 19), fill=(*PAPER, 240), anchor='mm')
    # 卡片脚注：复用开源
    # 脚注条：半透明墨色底，压在图下沿
    d.rounded_rectangle([pad_card + 12, card_h - 92, card_w - pad_card - 12, card_h - 16], 18, fill=(*INK, 205))
    d.text((pad_card + 32, card_h - 72), '开源模型：MuseTalk · Wav2Lip · LiveTalking', font=font(F_SANS, 17), fill=(*PAPER, 240))
    d.text((pad_card + 32, card_h - 42), '自有 RTX 4060 Ti / 本机 Mac · 素材不外传', font=font(F_SANS, 17), fill=(*GOLD, 245))

    card_s, pad = shadowed(card, blur=48, spread=(0, 26), alpha=140)
    k = back_out(ramp(tt, 0.05, 0.9))
    slide = (1 - ease_out(ramp(tt, 0.05, 1.0))) * -70
    paste_scaled(bg, card_s, (x0 - pad + slide, (H - card_h) / 2 - pad + (1 - k) * 30), scale=0.86 + 0.14 * k, alpha=ease_out(ramp(tt, 0.05, 0.5)))

    # 右侧：标题与对照
    rx = 800
    layer = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)

    a = fade(tt, 0.2, 0.5)
    if a > 0:
        d.text((rx, 200), '01 · 本地性价比', font=font(F_SANS_BOLD, 26), fill=(*GOLD, int(255 * a)))
    # 大标题分两行擦出
    for i, s in enumerate(['本地跑，', '成本几乎为零。']):
        st = 0.35 + i * 0.28
        a = fade(tt, st, 0.5)
        if a <= 0:
            continue
        dy = (1 - ease_out(ramp(tt, st, 0.6))) * 30
        size = 92 if i == 0 else 100
        col = (*PAPER, int(255 * a)) if i == 0 else (*GOLD, int(255 * a))
        d.text((rx, 252 + i * 118 + dy), s, font=font(F_SERIF_BLACK if i else F_SERIF_BOLD, size), fill=col)

    a = fade(tt, 1.15, 0.5)
    if a > 0:
        d.text((rx, 512), 'API 边际成本 ¥0 · 复用自有硬件与开源模型', font=font(F_SANS, 28), fill=(*MIST, int(225 * a)))

    # 对照表
    rows = [
        ('单条文旅宣传视频', '¥5,000 – 15,000', '¥0（本地生成）'),
        ('六端全案交付', '3 – 5 天', '3 – 6 分钟'),
        ('改配乐 / 换实景', '重新剪辑渲染', '约 20 秒 · 0 额度'),
    ]
    row_y = 588
    for i, (label, old, new) in enumerate(rows):
        st = 1.35 + i * 0.3
        a = fade(tt, st, 0.45)
        if a <= 0:
            continue
        dx = (1 - ease_out(ramp(tt, st, 0.5))) * 40
        y = row_y + i * 108
        # 卡片底
        d.rounded_rectangle([rx + dx, y, rx + 1010 + dx, y + 92], 18, fill=(255, 255, 255, int(16 * a)))
        d.text((rx + 30 + dx, y + 46), label, font=font(F_SANS_BOLD, 25), fill=(*PAPER, int(240 * a)), anchor='lm')
        # 传统（删除线）
        d.text((rx + 330 + dx, y + 46), old, font=font(F_SANS, 24), fill=(*MIST, int(120 * a)), anchor='lm')
        ow = font(F_SANS, 24).getlength(old)
        d.line([rx + 330 + dx, y + 46, rx + 330 + dx + ow, y + 46], fill=(*MIST, int(110 * a)), width=2)
        # 箭头
        d.text((rx + 610 + dx, y + 46), '→', font=font(F_SANS, 26), fill=(*GOLD, int(200 * a)), anchor='lm')
        # 新值
        d.text((rx + 660 + dx, y + 46), new, font=font(F_SANS_BOLD, 27), fill=(*GOLD, int(255 * a)), anchor='lm')

    a = fade(tt, 2.55, 0.5)
    if a > 0:
        d.text((rx, 944), '口径：¥0 指 API 边际成本，不含硬件折旧与电费；3–6 分钟为项目文档记载的端到端最好成绩。',
               font=font(F_SANS, 17), fill=(*MIST, int(150 * a)))
    bg.alpha_composite(layer)
    return bg.convert('RGB')


# ———————————————————————————————— 02 Skill + MCP 9.4–18.2s ————————————————————————————————
def clawhive_card():
    """帝王蟹对话窗口（示意界面）：@衢有礼 → 本机 MCP 分镜结果。"""
    card_w, card_h = 1010, 860
    c = Image.new('RGBA', (card_w, card_h), (22, 26, 34, 255))
    d = ImageDraw.Draw(c)
    # 窗口栏
    d.rounded_rectangle([0, 0, card_w, 72], 22, fill=(30, 35, 45, 255))
    d.rectangle([0, 52, card_w, 72], fill=(30, 35, 45, 255))
    for i, col in enumerate([(255, 95, 86), (255, 189, 46), (39, 201, 63)]):
        d.ellipse([24 + i * 26, 26, 40 + i * 26, 42], fill=(*col, 255))
    d.text((card_w / 2, 36), '帝王蟹（ClawHive）· 企业工作群', font=font(F_SANS_BOLD, 22), fill=(230, 236, 240, 255), anchor='mm')
    # 分隔
    d.line([0, 72, card_w, 72], fill=(52, 58, 70, 255), width=1)

    # 用户消息
    uy = 106
    d.text((44, uy), '柯城文旅 · 运营', font=font(F_SANS_BOLD, 18), fill=(160, 172, 186, 255))
    d.rounded_rectangle([44, uy + 30, 960, uy + 122], 16, fill=(58, 74, 106, 255))
    msg = ['@衢有礼 这周突然降温，帮柯城文旅拍一条 30 秒抖音，', '推水亭门夜游配热乎烤饼和鸭头，直接给工坊分镜和动作编排。']
    for i, line in enumerate(msg):
        d.text((66, uy + 48 + i * 34), line, font=font(F_SANS, 24), fill=(236, 241, 246, 255))

    # 小礼头像 + 名称
    ay = 268
    av = Image.open(WORK / 'assets' / 'avatar.png').convert('RGB').resize((56, 56), Image.LANCZOS)
    mask = Image.new('L', (56, 56), 0)
    ImageDraw.Draw(mask).ellipse([0, 0, 55, 55], fill=255)
    c.paste(av, (44, ay), mask)
    d.text((114, ay + 4), '衢有礼', font=font(F_SANS_BOLD, 20), fill=(*GOLD, 255))
    d.rounded_rectangle([188, ay + 2, 316, ay + 30], 14, fill=(96, 80, 50, 255), outline=(*GOLD, 255), width=1)
    d.text((252, ay + 16), 'Skill 已挂载', font=font(F_SANS, 15), fill=(255, 226, 170, 255), anchor='mm')
    d.rounded_rectangle([326, ay + 2, 430, ay + 30], 14, fill=(38, 86, 76, 255), outline=(96, 210, 180, 255), width=1)
    d.text((378, ay + 16), 'MCP 在线', font=font(F_SANS, 15), fill=(150, 240, 212, 255), anchor='mm')
    return c


def scene_mcp(t, heroes, storyboard):
    dur = 8.8
    tt = t - 9.4
    bg = vgrad(W, H, (14, 22, 26), (7, 11, 13)).convert('RGBA')
    bg.alpha_composite(glow((300, 200), (72, 200, 170), 38, 180))
    layer = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)

    # 左侧文案
    lx = 104
    a = fade(tt, 0.1, 0.5)
    if a > 0:
        d.text((lx, 210), '02 · Skill + MCP', font=font(F_SANS_BOLD, 26), fill=(*GOLD, int(255 * a)))
    for i, s in enumerate(['一个 Skill 包，', '在帝王蟹里', '就能调用她。']):
        st = 0.25 + i * 0.24
        a = fade(tt, st, 0.5)
        if a <= 0:
            continue
        dy = (1 - ease_out(ramp(tt, st, 0.6))) * 26
        col = (*PAPER, int(255 * a)) if i < 2 else (*GOLD, int(255 * a))
        d.text((lx, 262 + i * 96 + dy), s, font=font(F_SERIF_BOLD if i < 2 else F_SERIF_BLACK, 78 if i < 2 else 86), fill=col)

    a = fade(tt, 1.05, 0.5)
    if a > 0:
        d.text((lx, 596), '挂载一次，六县市区与商户零提示词接单。', font=font(F_SANS, 27), fill=(*MIST, int(230 * a)))

    # 流水线
    steps = [
        ('出题', '自然语言指令'),
        ('分镜', 'studio_storyboard'),
        ('确认', '人工点确认'),
        ('渲染', '本机工坊队列'),
        ('回看', '作品库'),
    ]
    py = 676
    sw = 196
    for i, (name, sub) in enumerate(steps):
        st = 1.25 + i * 0.17
        a = fade(tt, st, 0.4)
        if a <= 0:
            continue
        bx = lx + i * (sw + 30)
        hot = i == 1 and tt > 2.5
        border = (*GOLD, int(255 * a)) if hot else (255, 255, 255, int(70 * a))
        fill = (201, 154, 78, int(44 * a)) if hot else (255, 255, 255, int(14 * a))
        d.rounded_rectangle([bx, py, bx + sw, py + 104], 16, fill=fill, outline=border, width=2)
        d.text((bx + sw / 2, py + 38), name, font=font(F_SANS_BOLD, 28), fill=(*PAPER, int(245 * a)), anchor='mm')
        d.text((bx + sw / 2, py + 74), sub, font=font(F_SANS, 16), fill=(*MIST, int(170 * a)), anchor='mm')
        if i < len(steps) - 1:
            a2 = fade(tt, st + 0.12, 0.3)
            d.line([bx + sw + 6, py + 52, bx + sw + 24, py + 52], fill=(*GOLD, int(180 * a2)), width=2)
            # 箭头用多边形画，避免字体缺字
            ax, ay = bx + sw + 16, py + 52
            d.polygon([(ax - 5, ay - 8), (ax + 6, ay), (ax - 5, ay + 8)], fill=(*GOLD, int(230 * a2)))

    # MCP 真实调用记录（来自 tools/list 与 tools/call）
    a = fade(tt, 2.2, 0.5)
    if a > 0:
        box = [lx, 812, lx + 760, 992]
        d.rounded_rectangle(box, 16, fill=(0, 0, 0, int(70 * a)), outline=(255, 255, 255, int(34 * a)), width=1)
        mono = F_SANS
        d.text((lx + 24, 834), 'quyouli-studio MCP · tools/list → 7 个工具', font=font(mono, 17), fill=(140, 236, 206, int(230 * a)))
        d.text((lx + 24, 864), 'tools/call  studio_storyboard', font=font(mono, 17), fill=(*GOLD, int(240 * a)))
        shot = storyboard['draft']['shots'][0]
        d.text((lx + 24, 896), f'→ {len(storyboard["draft"]["shots"])} 镜已排 · 第 1 镜 {shot["action"]} / {shot["scene"]}', font=font(mono, 17), fill=(*PAPER, int(220 * a)))
        d.text((lx + 24, 928), '→ 渲染需人工确认，不在对话里直接出片', font=font(mono, 17), fill=(*MIST, int(180 * a)))
        d.text((lx + 24, 960), '→ 四条合规红线随包：政策 / 辣度 / 史实 / AIGC 标识', font=font(mono, 17), fill=(*MIST, int(180 * a)))
    bg.alpha_composite(layer)

    # 右侧帝王蟹窗口：回复先画进卡片坐标系，再整体贴到画面上
    card = clawhive_card()
    cw_card, ch_card = card.size
    d = ImageDraw.Draw(card)
    rx = 44 + 70               # 卡片内：头像右侧正文列
    col_w = cw_card - 44 - rx - 16
    ry = 350
    reply_a = fade(tt, 1.1, 0.5)
    if reply_a > 0:
        d.text((rx, ry), storyboard['reply'], font=font(F_SANS, 20), fill=(226, 234, 238, int(235 * reply_a)))
        ry2 = ry + 44
        shots = storyboard['draft']['shots'][:4]
        row_h = 76  # 每镜：标签行 + 正文行
        # 面板底色 = 卡片底色与白色 7% 预混（不透明，缩放时不发白）
        panel_bg = tuple(int(c + (255 - c) * 0.07) for c in (22, 26, 34))
        d.rounded_rectangle([rx - 14, ry2 - 10, rx + col_w + 8, ry2 + 8 + len(shots) * row_h], 14, fill=(*panel_bg, 255))
        for i, sh in enumerate(shots):
            st = 1.45 + i * 0.42
            a = fade(tt, st, 0.35)
            if a <= 0:
                continue
            yy = ry2 + 10 + i * row_h
            d.ellipse([rx + 6, yy + 10, rx + 18, yy + 22], fill=(*GOLD, int(240 * a)))
            d.text((rx + 30, yy), f'{i + 1:02d}   {sh["action"]} · {sh["scene"]}',
                   font=font(F_SANS, 15), fill=(140, 236, 206, int(225 * a)))
            line = wrap(sh['text'], F_SANS, 20, col_w - 30)
            d.text((rx + 30, yy + 26), line[0], font=font(F_SANS, 20), fill=(*PAPER, int(240 * a)))
        # 渲染确认按钮
        a = fade(tt, 3.5, 0.4)
        if a > 0:
            by = ry2 + 24 + len(shots) * row_h
            d.rounded_rectangle([rx + col_w - 228, by, rx + col_w + 8, by + 50], 25, fill=(*VERMILION, int(235 * a)))
            d.text((rx + col_w - 110, by + 25), '确认渲染到本机工坊', font=font(F_SANS_BOLD, 18), fill=(*PAPER, int(255 * a)), anchor='mm')

    pad_s, pad = shadowed(rounded(card, 22), blur=50, spread=(0, 30), alpha=170)
    k = back_out(ramp(tt, 0.05, 0.9))
    cx = 840 - pad + (1 - ease_out(ramp(tt, 0.05, 1.0))) * 60
    cy = 110 - pad + (1 - k) * 26
    paste_scaled(bg, pad_s, (cx, cy), scale=0.92 + 0.08 * k, alpha=ease_out(ramp(tt, 0.05, 0.5)))
    return bg.convert('RGB')


# ———————————————————————————————— 03 24h 实时直播 18.2–27.4s ————————————————————————————————
LIVE_SEG = (15.4, 29.6)  # 录屏中会话已建立且人物持续在线的稳定一段（相对时间）


def scene_live(t, frames):
    dur = 9.2
    tt = t - 18.2
    # 背景：真实录屏整幅做暗化背景
    src_t = LIVE_SEG[0] + (LIVE_SEG[1] - LIVE_SEG[0]) * clamp(tt / dur)
    full = live_at(frames, src_t)
    bg = full.filter(ImageFilter.GaussianBlur(26))
    bg = Image.blend(bg.convert('RGB'), Image.new('RGB', (W, H), (6, 10, 12)), 0.58).convert('RGBA')
    bg.alpha_composite(glow((W - 120, H // 2), VERMILION, 52, 200))

    # 左侧文案区底衬：左侧墨色渐隐，保证文字压得住背景
    scrim = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    m = Image.new('L', (W, 1))
    pm = m.load()
    for xx in range(W):
        pm[xx, 0] = int(225 * clamp(1 - (xx / W - 0.02) / 0.56) ** 1.1)
    scrim.putalpha(m.resize((W, H), Image.NEAREST))
    scrim = Image.composite(Image.new('RGBA', (W, H), (7, 11, 12, 255)), Image.new('RGBA', (W, H), (0, 0, 0, 0)), scrim.getchannel('A'))
    bg.alpha_composite(scrim)

    # 左侧文案
    layer = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    lx = 104
    a = fade(tt, 0.15, 0.5)
    if a > 0:
        d.text((lx, 214), '03 · 24h 实时互动直播', font=font(F_SANS_BOLD, 26), fill=(*GOLD, int(255 * a)))
    for i, s in enumerate(['她听得见，', '也答得上。']):
        st = 0.3 + i * 0.24
        a = fade(tt, st, 0.5)
        if a <= 0:
            continue
        dy = (1 - ease_out(ramp(tt, st, 0.6))) * 26
        col = (*PAPER, int(255 * a)) if i == 0 else (*GOLD, int(255 * a))
        d.text((lx, 256 + i * 116 + dy), s, font=font(F_SERIF_BOLD if i == 0 else F_SERIF_BLACK, 80 if i == 0 else 90), fill=col)
    a = fade(tt, 0.95, 0.5)
    if a > 0:
        d.text((lx, 516), '火山 FlowAct-R1 实时数字人 · RTC 音频驱动', font=font(F_SANS, 27), fill=(*MIST, int(230 * a)))
        d.text((lx, 556), '实时口型 · 麦克风对话 · 观众评论与礼物', font=font(F_SANS, 27), fill=(*MIST, int(200 * a)))

    # 三个数据/能力点
    pts = [('0 人工值守', '7×24 常驻直播间'), ('秒级响应', '开口即答，口型同步'), ('真实录屏', '火山实时会话 · 无合成')]
    for i, (k1, k2) in enumerate(pts):
        st = 1.25 + i * 0.35
        a = fade(tt, st, 0.45)
        if a <= 0:
            continue
        dy = (1 - ease_out(ramp(tt, st, 0.5))) * 20
        y = 626 + i * 86 + dy
        d.rounded_rectangle([lx, y, lx + 640, y + 74], 16, fill=(255, 255, 255, int(14 * a)), outline=(255, 255, 255, int(40 * a)))
        d.text((lx + 28, y + 37), k1, font=font(F_SANS_BOLD, 26), fill=(*GOLD, int(250 * a)), anchor='lm')
        d.text((lx + 290, y + 37), k2, font=font(F_SANS, 21), fill=(*MIST, int(210 * a)), anchor='lm')

    # 角标：实时录屏
    a = fade(tt, 0.6, 0.4)
    if a > 0:
        blink = 0.6 + 0.4 * (0.5 + 0.5 * math.sin(tt * 5))
        d.rounded_rectangle([lx, 930, lx + 262, 976], 23, fill=(*VERMILION, int(220 * a)))
        d.ellipse([lx + 22, 946, lx + 38, 962], fill=(255, 255, 255, int(255 * a * blink)))
        d.text((lx + 50, 953), '真实录屏 · 实时会话中', font=font(F_SANS_BOLD, 20), fill=(*PAPER, int(255 * a)), anchor='lm')
    bg.alpha_composite(layer)

    # 右侧竖屏：真实录屏裁切（缩放淡入）
    cx0, cy0, cw0, ch0 = 1152, 74, 434, 886
    # 逐帧截取竖屏区域；加圆角
    panel = full.crop((cx0, cy0, cx0 + cw0, cy0 + ch0)).convert('RGBA')
    panel = rounded(panel, 34)
    # 亮边
    ring = Image.new('RGBA', panel.size, (0, 0, 0, 0))
    ImageDraw.Draw(ring).rounded_rectangle([0, 0, panel.size[0] - 1, panel.size[1] - 1], 34, outline=(255, 255, 255, 70), width=2)
    panel.alpha_composite(ring)
    panel_s, pad = shadowed(panel, blur=44, spread=(0, 26), alpha=180)
    k = back_out(ramp(tt, 0.1, 1.0))
    # 落到画面中央偏右的位置
    target_x = 1420 - (cw0 + pad * 2) / 2
    target_y = (H - (ch0 + pad * 2)) / 2
    paste_scaled(bg, panel_s, (target_x + (1 - k) * 120, target_y + (1 - k) * 40), scale=0.9 + 0.1 * k, alpha=ease_out(ramp(tt, 0.1, 0.6)))

    # 竖屏外叠一行实时弹幕式标签，指向屏幕
    a = fade(tt, 2.0, 0.5)
    if a > 0:
        layer2 = Image.new('RGBA', (W, H), (0, 0, 0, 0))
        d = ImageDraw.Draw(layer2)
        label = '麦克风已开启 · 直接对话'
        tw = text_w(label, F_SANS_BOLD, 20)
        bx = target_x - tw - 52
        by = target_y + 150
        d.rounded_rectangle([bx, by, bx + tw + 36, by + 46], 23, fill=(*INK, int(200 * a)), outline=(*GOLD, int(180 * a)))
        d.text((bx + 18, by + 23), label, font=font(F_SANS_BOLD, 20), fill=(*PAPER, int(240 * a)), anchor='lm')
        d.line([bx + tw + 36, by + 23, target_x - 6, by + 23], fill=(*GOLD, int(200 * a)), width=2)
        bg.alpha_composite(layer2)
    return bg.convert('RGB')


# ———————————————————————————————— 收尾 27.4–30s ————————————————————————————————
def scene_end(t):
    dur = 30.0 - 27.4
    tt = t - 27.4
    bg = vgrad(W, H, (18, 36, 34), (7, 11, 12)).convert('RGBA')
    bg.alpha_composite(glow((W // 2, H // 2 + 80), GOLD, 60, 260))
    layer = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    s = '南孔圣地，衢州有礼'
    a = fade(tt, 0.05, 0.7)
    size = 118
    tw = text_w(s, F_SERIF_BLACK, size, 6)
    dy = (1 - ease_out(ramp(tt, 0.05, 0.8))) * 30
    d.text(((W - tw) / 2, 400 + dy), s, font=font(F_SERIF_BLACK, size), fill=(*PAPER, int(255 * a)), spacing=6)

    a2 = fade(tt, 0.55, 0.7)
    d.text((W / 2, 600), '我在衢州等你来。', font=font(F_SERIF_BOLD, 52), fill=(*GOLD, int(255 * a2)), anchor='ma')

    a3 = fade(tt, 1.0, 0.7)
    keys = ['形象', '本地 · 零边际成本', 'Skill · MCP', '24h 实时直播']
    total = sum(text_w(k, F_SANS, 22) + 52 for k in keys) + 28 * (len(keys) - 1)
    x = (W - total) / 2
    for k in keys:
        w = text_w(k, F_SANS, 22) + 52
        d.rounded_rectangle([x, 716, x + w, 762], 23, outline=(*GOLD, int(170 * a3)), width=2)
        d.text((x + w / 2, 739), k, font=font(F_SANS, 22), fill=(*PAPER, int(230 * a3)), anchor='mm')
        x += w + 28

    a4 = fade(tt, 1.35, 0.6)
    d.text((W / 2, 848), 'AI 数字人辅助生成 · 具体政策与信息以官方最新公告为准', font=font(F_SANS, 18), fill=(*MIST, int(150 * a4)), anchor='ma')
    bg.alpha_composite(layer)
    return bg.convert('RGB')


# ———————————————————————————————— 渲染主流程 ————————————————————————————————
def render(frames_dir: Path, storyboard: dict, start=None, end=None):
    heroes = load_heroes()
    avatar = Image.open(ROOT / 'assets' / 'avatar' / 'quyouli_real.png').convert('RGB')
    avatar.save(WORK / 'assets' / 'avatar.png')
    frames = live_frames()
    total = int(round(30.0 * FPS))
    frames_dir.mkdir(parents=True, exist_ok=True)
    for n in range(total):
        if start is not None and n < start:
            continue
        if end is not None and n >= end:
            break
        t = n / FPS
        if t < 3.4:
            img = scene_open(t, heroes)
        elif t < 9.4:
            img = scene_cost(t, heroes)
        elif t < 18.2:
            img = scene_mcp(t, heroes, storyboard)
        elif t < 27.4:
            img = scene_live(t, frames)
        else:
            img = scene_end(t)
        img = vignette(img, 0.38)
        img = add_grain(img, 0.07)
        img.save(frames_dir / f'{n:05d}.png', compress_level=1)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--frames', type=Path, default=WORK / 'frames')
    ap.add_argument('--storyboard', type=Path, default=WORK / 'storyboard.json')
    ap.add_argument('--start', type=int)
    ap.add_argument('--end', type=int)
    args = ap.parse_args()
    storyboard = json.loads(args.storyboard.read_text('utf-8'))
    render(args.frames, storyboard, args.start, args.end)


if __name__ == '__main__':
    main()
