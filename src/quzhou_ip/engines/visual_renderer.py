from __future__ import annotations

import base64
import html
import subprocess
import tempfile
import shutil
from pathlib import Path

from PIL import Image, ImageDraw

from quzhou_ip.engines.film_layers import portrait_overlay
from quzhou_ip.models import PlatformScript


def _render_html_to_png(
    html_content: str,
    output_png: Path,
    width: int,
    height: int,
    edge_browser_path: str,
    transparent: bool = False,
) -> Path:
    output_png.parent.mkdir(parents=True, exist_ok=True)
    tmp_html = output_png.with_suffix(".html")
    tmp_html.write_text(html_content, encoding="utf-8")
    browser = Path(edge_browser_path)
    if not browser.is_file():
        browser = Path(shutil.which('chromium') or shutil.which('google-chrome') or
                       '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome')
        if not browser.is_file():
            raise FileNotFoundError('未找到封面渲染所需的 Edge 或 Chrome 浏览器')
    cmd = [
        str(browser),
        "--headless=new",
        "--disable-gpu",
        f"--window-size={width},{height}",
        "--force-device-scale-factor=1",
        "--hide-scrollbars",
    ]
    if transparent:
        cmd.append("--default-background-color=00000000")
    cmd.extend([
        f"--screenshot={output_png.resolve()}",
        tmp_html.resolve().as_uri(),
    ])
    try:
        with tempfile.TemporaryDirectory() as profile:
            cmd.insert(1, f'--user-data-dir={profile}')
            subprocess.run(cmd, capture_output=True, text=True, check=True, timeout=60)
    finally:
        tmp_html.unlink(missing_ok=True)
    if not output_png.exists():
        raise RuntimeError(f"封面渲染失败，未生成文件: {output_png}")
    return output_png


def _quyouli_avatar_svg(width: int = 340, height: int = 415) -> str:
    # 典雅新中式数字人「衢有礼」形象插画（青瓷黛汉服轻衫 + 围棋子玉簪 + 作揖礼手势）
    return f"""
    <svg viewBox="0 0 360 440" width="{width}" height="{height}" xmlns="http://www.w3.org/2000/svg" style="display:block;">
      <defs>
        <radialGradient id="halo" cx="50%" cy="42%" r="50%">
          <stop offset="0%" stop-color="#F6DFB0" stop-opacity="0.95"/>
          <stop offset="60%" stop-color="#C99A4E" stop-opacity="0.28"/>
          <stop offset="100%" stop-color="#C99A4E" stop-opacity="0"/>
        </radialGradient>
        <linearGradient id="robe" x1="0%" y1="0%" x2="100%" y2="100%">
          <stop offset="0%" stop-color="#255752"/>
          <stop offset="100%" stop-color="#153330"/>
        </linearGradient>
        <linearGradient id="collar" x1="0%" y1="0%" x2="100%" y2="100%">
          <stop offset="0%" stop-color="#F7F3EA"/>
          <stop offset="100%" stop-color="#E8DEC7"/>
        </linearGradient>
      </defs>
      <circle cx="180" cy="175" r="142" fill="url(#halo)"/>
      <circle cx="180" cy="175" r="118" fill="none" stroke="#C99A4E" stroke-opacity="0.45" stroke-width="2" stroke-dasharray="6 6"/>
      <!-- 发髻与围棋子玉簪 -->
      <circle cx="180" cy="78" r="26" fill="#211F24"/>
      <line x1="122" y1="76" x2="240" y2="70" stroke="#E8D5A9" stroke-width="5" stroke-linecap="round"/>
      <circle cx="124" cy="76" r="9" fill="#1B1B1E" stroke="#E8D5A9" stroke-width="2"/>
      <circle cx="238" cy="70" r="9" fill="#FAF7F0" stroke="#C99A4E" stroke-width="2"/>
      <!-- 后发 -->
      <path d="M114 148 Q112 220 132 272 L228 272 Q248 220 246 148 Q242 94 180 94 Q118 94 114 148 Z" fill="#232028"/>
      <!-- 颈部 -->
      <rect x="164" y="196" width="32" height="36" rx="12" fill="#F5D7C3"/>
      <!-- 脸部 -->
      <ellipse cx="180" cy="156" rx="46" ry="54" fill="#FCE2CF"/>
      <!-- 刘海 -->
      <path d="M134 144 Q146 104 180 104 Q214 104 226 144 Q210 120 180 124 Q150 120 134 144 Z" fill="#232028"/>
      <!-- 眉眼微笑 -->
      <path d="M152 146 Q162 141 171 146" fill="none" stroke="#3A2D28" stroke-width="2.6" stroke-linecap="round"/>
      <path d="M189 146 Q198 141 208 146" fill="none" stroke="#3A2D28" stroke-width="2.6" stroke-linecap="round"/>
      <ellipse cx="161" cy="158" rx="5.5" ry="4.5" fill="#241C1B"/>
      <ellipse cx="199" cy="158" rx="5.5" ry="4.5" fill="#241C1B"/>
      <circle cx="163" cy="156" r="1.6" fill="#FFFFFF"/>
      <circle cx="201" cy="156" r="1.6" fill="#FFFFFF"/>
      <ellipse cx="149" cy="171" rx="7" ry="4" fill="#F3A89A" fill-opacity="0.45"/>
      <ellipse cx="211" cy="171" rx="7" ry="4" fill="#F3A89A" fill-opacity="0.45"/>
      <path d="M168 182 Q180 192 192 182" fill="none" stroke="#B83B2A" stroke-width="3" stroke-linecap="round"/>
      <!-- 新中式青瓷宋韵衣衫 -->
      <path d="M84 428 Q94 256 146 232 L180 264 L214 232 Q266 256 276 428 Z" fill="url(#robe)"/>
      <path d="M146 232 L180 282 L214 232 L202 225 L180 260 L158 225 Z" fill="url(#collar)"/>
      <path d="M155 248 L215 322" stroke="#C99A4E" stroke-width="3" stroke-opacity="0.8"/>
      <!-- 朱砂红丝带与常山胡柚香囊 -->
      <path d="M120 330 Q180 344 240 330" fill="none" stroke="#B83B2A" stroke-width="12" stroke-linecap="round"/>
      <circle cx="216" cy="362" r="14" fill="#E2A43B" stroke="#F7F3EA" stroke-width="2.5"/>
      <line x1="216" y1="335" x2="216" y2="348" stroke="#B83B2A" stroke-width="3"/>
      <!-- 作揖礼宽袖与双手 -->
      <path d="M105 300 Q126 355 162 342 L176 318 Q154 300 132 276 Z" fill="#2B635D" stroke="#C99A4E" stroke-width="2"/>
      <path d="M255 300 Q234 355 198 342 L184 318 Q206 300 228 276 Z" fill="#2B635D" stroke="#C99A4E" stroke-width="2"/>
      <ellipse cx="180" cy="324" rx="26" ry="17" fill="#FCE2CF" stroke="#E5B79C" stroke-width="2"/>
      <path d="M164 324 Q180 315 196 324" fill="none" stroke="#D9A183" stroke-width="2.2"/>
    </svg>
    """


def _skyline_motif_svg() -> str:
    # 衢州水亭门古城楼与烂柯远山淡金剪影，增加封面层次感
    return """
    <svg class="skyline" viewBox="0 0 1200 220" preserveAspectRatio="none" xmlns="http://www.w3.org/2000/svg">
      <path d="M0 175 Q180 95 360 155 T760 135 T1200 165 L1200 220 L0 220 Z" fill="rgba(201,154,78,0.08)"/>
      <path d="M0 198 Q260 138 520 185 T980 155 L1200 178 L1200 220 L0 220 Z" fill="rgba(16,38,36,0.35)"/>
      <path d="M860 178 L860 138 L842 138 L875 112 L945 112 L978 138 L960 138 L960 178 Z" fill="rgba(201,154,78,0.12)"/>
      <path d="M882 112 L910 92 L938 112 Z" fill="rgba(201,154,78,0.16)"/>
    </svg>
    """


def _build_avatar_visual(width: int, height: int, custom_portrait: Path | None) -> str:
    if custom_portrait and custom_portrait.exists():
        suffix = custom_portrait.suffix.lower().lstrip(".") or "png"
        mime = "jpeg" if suffix in ("jpg", "jpeg") else suffix
        encoded = base64.b64encode(custom_portrait.read_bytes()).decode("ascii")
        return (
            f'<div class="portrait-frame" style="width:{width}px;height:{height}px;">'
            f'<img src="data:image/{mime};base64,{encoded}" alt="衢有礼"/>'
            f"</div>"
        )
    return _quyouli_avatar_svg(width=width, height=height)


def _image_to_data_uri(image_path: Path) -> str:
    suffix = image_path.suffix.lower().lstrip(".") or "png"
    mime = "jpeg" if suffix in ("jpg", "jpeg") else suffix
    encoded = base64.b64encode(image_path.read_bytes()).decode("ascii")
    return f"data:image/{mime};base64,{encoded}"


def _render_cinematic_photo_cover(
    script: PlatformScript,
    persona_name: str,
    brand_slogan: str,
    portrait_path: Path,
    output_png: Path,
    edge_browser_path: str,
) -> Path:
    w_str, h_str = script.resolution.split("x")
    width, height = int(w_str), int(h_str)
    ratio = width / height
    data_uri = _image_to_data_uri(portrait_path)

    title_safe = html.escape(script.cover_headline)
    sub_safe = html.escape(script.cover_subheadline)
    brand_safe = html.escape(brand_slogan)
    persona_safe = html.escape(persona_name)
    platform_safe = html.escape(script.platform_label)
    tags_html = "".join(
        f'<span class="tag">#{html.escape(tag)}</span>' for tag in script.hashtags[:3]
    )

    if ratio >= 1.3:
        # 横屏大片排版（B站 1920x1080 / 微信公众号 900x383）：
        # 左侧电影氛围柔焦背景 + 杂志级标题，右侧高清人像无硬边自然羽化融合
        is_banner = ratio >= 2.0
        pad_left = "36px" if is_banner else "88px"
        copy_w = "57%" if is_banner else "49%"
        hero_w = "48%" if is_banner else "56%"
        hero_pos = "center 18%" if is_banner else "center 15%"
        badge_css = "padding: 5px 14px; font-size: 13px; letter-spacing: 1px;" if is_banner else "padding: 10px 24px; font-size: 22px; letter-spacing: 2px;"
        h1_css = "margin-top: 12px; font-size: 36px; line-height: 1.18; letter-spacing: 2px;" if is_banner else "margin-top: 26px; font-size: 82px; line-height: 1.14; letter-spacing: 3px;"
        sub_css = "margin-top: 8px; font-size: 16px; line-height: 1.45;" if is_banner else "margin-top: 20px; font-size: 30px; line-height: 1.5;"
        tags_css = "margin-top: 12px; gap: 8px;" if is_banner else "margin-top: 26px; gap: 12px;"
        tag_css = "padding: 4px 11px; font-size: 12px;" if is_banner else "padding: 8px 18px; font-size: 19px;"
        sig_css = "margin-top: 12px; font-size: 12px;" if is_banner else "margin-top: 28px; font-size: 20px;"
        copy_offset = "0px" if is_banner else "-44px"

        page_html = f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8"/>
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{
    width: {width}px;
    height: {height}px;
    overflow: hidden;
    position: relative;
    font-family: 'Noto Sans SC', 'Microsoft YaHei', sans-serif;
    background: #0c1b1d;
    color: #FDF9F0;
  }}
  .backdrop {{
    position: absolute;
    inset: -40px;
    background-image: url('{data_uri}');
    background-size: cover;
    background-position: center 20%;
    filter: blur(34px) saturate(1.1) brightness(0.36);
    transform: scale(1.08);
  }}
  .scrim-left {{
    position: absolute;
    inset: 0;
    background:
      linear-gradient(90deg, rgba(8,20,22,0.92) 0%, rgba(12,28,30,0.78) 44%, rgba(12,28,30,0.12) 72%, transparent 100%),
      linear-gradient(0deg, rgba(7,16,18,0.78) 0%, transparent 32%);
  }}
  .hero-wrap {{
    position: absolute;
    top: 0;
    right: 0;
    width: {hero_w};
    height: 100%;
    -webkit-mask-image: linear-gradient(to right, transparent 0%, rgba(0,0,0,0.78) 22%, black 42%, black 100%);
    mask-image: linear-gradient(to right, transparent 0%, rgba(0,0,0,0.78) 22%, black 42%, black 100%);
  }}
  .hero-wrap img {{
    width: 100%;
    height: 100%;
    object-fit: cover;
    object-position: {hero_pos};
    display: block;
  }}
  .bottom-scrim {{
    position: absolute;
    left: 0;
    right: 0;
    bottom: 0;
    height: 24%;
    background: linear-gradient(0deg, rgba(6,14,16,0.82) 0%, transparent 100%);
    z-index: 2;
  }}
  .hairline {{
    position: absolute;
    inset: {'10px' if is_banner else '20px'};
    border: 1px solid rgba(232,199,133,0.28);
    border-radius: {'14px' if is_banner else '20px'};
    pointer-events: none;
    z-index: 4;
  }}
  .copy {{
    position: absolute;
    left: {pad_left};
    top: 50%;
    transform: translateY(calc(-50% + {copy_offset}));
    width: {copy_w};
    z-index: 3;
  }}
  .badge {{
    display: inline-flex;
    align-items: center;
    gap: 8px;
    {badge_css}
    border-radius: 999px;
    background: linear-gradient(135deg, #b83b2a, #962b1d);
    border: 1px solid rgba(255,220,175,0.35);
    font-weight: 700;
    white-space: nowrap;
    box-shadow: 0 8px 22px rgba(0,0,0,0.32);
  }}
  h1 {{
    {h1_css}
    font-family: 'Noto Serif SC', 'SimSun', serif;
    font-weight: 800;
    color: #FFFBF2;
    text-shadow: 0 6px 24px rgba(0,0,0,0.52);
  }}
  .sub {{
    {sub_css}
    color: #ECD8B2;
    font-weight: 500;
    text-shadow: 0 3px 12px rgba(0,0,0,0.45);
  }}
  .tags {{
    display: flex;
    flex-wrap: wrap;
    {tags_css}
  }}
  .tag {{
    {tag_css}
    border-radius: 999px;
    border: 1px solid rgba(236,216,178,0.42);
    background: rgba(12,28,30,0.52);
    backdrop-filter: blur(8px);
    color: #F7F3EA;
    white-space: nowrap;
  }}
  .sig {{
    {sig_css}
    display: inline-flex;
    align-items: center;
    gap: 10px;
    color: rgba(236,216,178,0.92);
    letter-spacing: 2px;
  }}
  .sig::before {{
    content: '';
    width: {'22px' if is_banner else '36px'};
    height: 2px;
    background: linear-gradient(90deg, #C99A4E, rgba(201,154,78,0.2));
  }}
</style>
</head>
<body>
  <div class="backdrop"></div>
  <div class="hero-wrap"><img src="{data_uri}" alt="{persona_safe}"/></div>
  <div class="scrim-left"></div>
  <div class="bottom-scrim"></div>
  <div class="hairline"></div>
  <div class="copy">
    <div class="badge">{brand_safe} · {platform_safe}</div>
    <h1>{title_safe}</h1>
    <div class="sub">{sub_safe}</div>
    <div class="tags">{tags_html}</div>
    <div class="sig">AI数字人首席推荐官 · {persona_safe}</div>
  </div>
</body>
</html>
"""
        return _render_html_to_png(page_html, output_png, width, height, edge_browser_path)

    # 竖屏 9:16 (抖音/视频号)、3:4 (小红书)、方图 1:1 (微博)：全屏沉浸人像大片排版
    is_tall = height >= 1700
    is_square = ratio >= 0.9
    if is_tall:
        obj_pos = "center 16%"
        top_pad = "52px 48px"
        bottom_pad = "310px"
        side_pad = "56px"
        h1_size = "78px"
        sub_size = "30px"
        tag_css = "padding: 8px 18px; font-size: 20px;"
        pill_css = "padding: 9px 22px; font-size: 21px;"
        scrim_h = "54%"
    elif is_square:
        obj_pos = "center 14%"
        top_pad = "34px 36px"
        bottom_pad = "46px"
        side_pad = "44px"
        h1_size = "56px"
        sub_size = "23px"
        tag_css = "padding: 6px 15px; font-size: 17px;"
        pill_css = "padding: 7px 17px; font-size: 17px;"
        scrim_h = "46%"
    else:
        # 小红书 3:4 (1080x1440)
        obj_pos = "center 12%"
        top_pad = "42px 44px"
        bottom_pad = "58px"
        side_pad = "52px"
        h1_size = "74px"
        sub_size = "28px"
        tag_css = "padding: 7px 17px; font-size: 19px;"
        pill_css = "padding: 8px 20px; font-size: 19px;"
        scrim_h = "44%"

    page_html = f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8"/>
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{
    width: {width}px;
    height: {height}px;
    overflow: hidden;
    position: relative;
    font-family: 'Noto Sans SC', 'Microsoft YaHei', sans-serif;
    background: #0c1b1d;
    color: #FDF9F0;
  }}
  .photo {{
    position: absolute;
    inset: 0;
    width: 100%;
    height: 100%;
    object-fit: cover;
    object-position: {obj_pos};
    display: block;
  }}
  .top-scrim {{
    position: absolute;
    top: 0;
    left: 0;
    right: 0;
    height: 18%;
    background: linear-gradient(180deg, rgba(8,18,20,0.68) 0%, transparent 100%);
    z-index: 1;
  }}
  .bottom-scrim {{
    position: absolute;
    left: 0;
    right: 0;
    bottom: 0;
    height: {scrim_h};
    background: linear-gradient(0deg, rgba(7,15,17,0.96) 0%, rgba(8,18,20,0.82) 48%, rgba(8,18,20,0.34) 76%, transparent 100%);
    z-index: 1;
  }}
  .hairline {{
    position: absolute;
    inset: 18px;
    border: 1px solid rgba(232,199,133,0.28);
    border-radius: 22px;
    pointer-events: none;
    z-index: 4;
  }}
  .top-bar {{
    position: absolute;
    top: 0;
    left: 0;
    right: 0;
    padding: {top_pad};
    display: flex;
    justify-content: space-between;
    align-items: center;
    z-index: 3;
  }}
  .brand-pill {{
    {pill_css}
    border-radius: 999px;
    background: linear-gradient(135deg, rgba(184,59,42,0.94), rgba(146,40,26,0.94));
    border: 1px solid rgba(255,222,179,0.38);
    font-weight: 700;
    letter-spacing: 1.5px;
    box-shadow: 0 8px 22px rgba(0,0,0,0.32);
  }}
  .ip-pill {{
    {pill_css}
    border-radius: 999px;
    background: rgba(10,24,26,0.56);
    border: 1px solid rgba(232,199,133,0.52);
    backdrop-filter: blur(8px);
    color: #F4DBA7;
    font-weight: 600;
    letter-spacing: 1px;
  }}
  .copy {{
    position: absolute;
    left: {side_pad};
    right: {side_pad};
    bottom: {bottom_pad};
    z-index: 3;
  }}
  .accent-line {{
    width: 64px;
    height: 4px;
    border-radius: 2px;
    background: linear-gradient(90deg, #E2B466, #B83B2A);
    margin-bottom: 16px;
  }}
  h1 {{
    font-family: 'Noto Serif SC', 'SimSun', serif;
    font-size: {h1_size};
    font-weight: 800;
    line-height: 1.15;
    letter-spacing: 2px;
    color: #FFFBF2;
    text-shadow: 0 8px 28px rgba(0,0,0,0.58);
  }}
  .sub {{
    margin-top: 14px;
    font-size: {sub_size};
    line-height: 1.45;
    color: #F0DFC0;
    font-weight: 500;
    text-shadow: 0 3px 14px rgba(0,0,0,0.55);
  }}
  .tags {{
    margin-top: 18px;
    display: flex;
    flex-wrap: wrap;
    gap: 10px;
  }}
  .tag {{
    {tag_css}
    border-radius: 999px;
    border: 1px solid rgba(240,223,192,0.42);
    background: rgba(10,24,26,0.52);
    backdrop-filter: blur(8px);
    color: #FDF9F0;
    white-space: nowrap;
  }}
</style>
</head>
<body>
  <img class="photo" src="{data_uri}" alt="{persona_safe}"/>
  <div class="top-scrim"></div>
  <div class="bottom-scrim"></div>
  <div class="hairline"></div>
  <div class="top-bar">
    <div class="brand-pill">{brand_safe} · {platform_safe}</div>
    <div class="ip-pill">AI数字人 · {persona_safe}</div>
  </div>
  <div class="copy">
    <div class="accent-line"></div>
    <h1>{title_safe}</h1>
    <div class="sub">{sub_safe}</div>
    <div class="tags">{tags_html}</div>
  </div>
</body>
</html>
"""
    return _render_html_to_png(page_html, output_png, width, height, edge_browser_path)


def render_platform_cover(
    script: PlatformScript,
    persona_name: str,
    brand_slogan: str,
    output_png: Path,
    edge_browser_path: str,
    custom_portrait: Path | None = None,
) -> Path:
    if custom_portrait and custom_portrait.exists():
        return _render_cinematic_photo_cover(
            script=script,
            persona_name=persona_name,
            brand_slogan=brand_slogan,
            portrait_path=custom_portrait,
            output_png=output_png,
            edge_browser_path=edge_browser_path,
        )
    w_str, h_str = script.resolution.split("x")
    width, height = int(w_str), int(h_str)
    ratio = width / height
    title_safe = html.escape(script.cover_headline)
    sub_safe = html.escape(script.cover_subheadline)
    brand_safe = html.escape(brand_slogan)
    persona_safe = html.escape(persona_name)
    platform_safe = html.escape(script.platform_label)
    tags_html = "".join(
        f'<span class="tag">#{html.escape(tag)}</span>' for tag in script.hashtags[:3]
    )

    if ratio >= 2.0:
        # 微信公众号超宽横幅 900x383：紧凑单屏布局，避免任何元素裁切
        frame_inset = "12px"
        layout_css = "flex-direction: row; justify-content: space-between; align-items: center; padding: 18px 36px; gap: 22px;"
        copy_width = "flex: 1; min-width: 0; text-align: left;"
        badge_css = "padding: 5px 14px; font-size: 14px; letter-spacing: 1px; white-space: nowrap;"
        headline_size = "36px"
        headline_margin = "12px"
        sub_size = "16px"
        sub_margin = "8px"
        tag_css = "padding: 4px 11px; font-size: 13px;"
        tags_margin = "12px"
        tags_justify = "flex-start"
        seal_css = "margin-top: 6px; padding: 4px 13px; font-size: 12px;"
        avatar_w, avatar_h = 188, 230
        show_divider = False
    elif ratio >= 1.3:
        # B站横屏 1920x1080：左右平衡布局，底部预留波形与字幕安全区
        frame_inset = "26px"
        layout_css = "flex-direction: row; justify-content: space-between; align-items: center; padding: 54px 96px 140px; gap: 48px;"
        copy_width = "width: 58%; text-align: left;"
        badge_css = "padding: 11px 24px; font-size: 24px; letter-spacing: 2px; white-space: nowrap;"
        headline_size = "82px"
        headline_margin = "28px"
        sub_size = "32px"
        sub_margin = "22px"
        tag_css = "padding: 9px 20px; font-size: 21px;"
        tags_margin = "28px"
        tags_justify = "flex-start"
        seal_css = "margin-top: 16px; padding: 9px 26px; font-size: 23px;"
        avatar_w, avatar_h = 410, 500
        show_divider = False
    elif ratio >= 0.9:
        # 微博方图 1080x1080
        frame_inset = "22px"
        layout_css = "flex-direction: row; justify-content: space-between; align-items: center; padding: 48px 54px; gap: 28px;"
        copy_width = "width: 54%; text-align: left;"
        badge_css = "padding: 9px 18px; font-size: 19px; letter-spacing: 1.5px; white-space: nowrap;"
        headline_size = "56px"
        headline_margin = "22px"
        sub_size = "23px"
        sub_margin = "16px"
        tag_css = "padding: 7px 15px; font-size: 17px;"
        tags_margin = "22px"
        tags_justify = "flex-start"
        seal_css = "margin-top: 14px; padding: 7px 20px; font-size: 18px;"
        avatar_w, avatar_h = 310, 378
        show_divider = False
    else:
        # 竖屏 9:16 (抖音/视频号 1080x1920) 与 3:4 (小红书 1080x1440)
        # 在上半部安全区垂直居中排布，底部留足音浪 + 字幕安全区，杜绝人物遮挡铭牌或字幕遮挡人脸
        frame_inset = "22px"
        if height >= 1700:
            layout_css = "flex-direction: column; justify-content: center; align-items: center; padding: 72px 64px 310px; gap: 40px;"
            avatar_w, avatar_h = 450, 550
            headline_size = "82px"
            sub_size = "33px"
        else:
            layout_css = "flex-direction: column; justify-content: center; align-items: center; padding: 56px 56px 140px; gap: 28px;"
            avatar_w, avatar_h = 376, 460
            headline_size = "76px"
            sub_size = "30px"
        copy_width = "width: 100%; text-align: center;"
        badge_css = "padding: 10px 24px; font-size: 22px; letter-spacing: 2px; white-space: nowrap;"
        headline_margin = "22px"
        sub_margin = "16px"
        tag_css = "padding: 8px 18px; font-size: 20px;"
        tags_margin = "20px"
        tags_justify = "center"
        seal_css = "margin-top: 14px; padding: 9px 26px; font-size: 22px;"
        show_divider = True

    avatar_visual_html = _build_avatar_visual(avatar_w, avatar_h, custom_portrait)
    divider_html = '<div class="divider"><span>南孔文脉 · 鲜辣烟火 · 礼遇天下客</span></div>' if show_divider else ""

    page_html = f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8"/>
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{
    width: {width}px;
    height: {height}px;
    overflow: hidden;
    font-family: 'Noto Sans SC', 'Microsoft YaHei', sans-serif;
    background:
      radial-gradient(circle at 80% 18%, rgba(201,154,78,0.28), transparent 45%),
      radial-gradient(circle at 18% 82%, rgba(184,59,42,0.22), transparent 48%),
      linear-gradient(155deg, #102624 0%, #1C3D3A 52%, #132C2A 100%);
    color: #F7F3EA;
    position: relative;
  }}
  .skyline {{
    position: absolute;
    left: 0;
    right: 0;
    bottom: 0;
    width: 100%;
    height: 32%;
    pointer-events: none;
    z-index: 0;
  }}
  .frame {{
    position: absolute;
    inset: {frame_inset};
    border: 2px solid rgba(201,154,78,0.45);
    border-radius: 26px;
    display: flex;
    {layout_css}
    background: linear-gradient(180deg, rgba(255,255,255,0.03), rgba(0,0,0,0.12));
    overflow: hidden;
  }}
  .badge-row {{
    display: inline-flex;
    align-items: center;
    gap: 10px;
    {badge_css}
    border-radius: 999px;
    background: rgba(184,59,42,0.92);
    font-weight: 700;
    box-shadow: 0 10px 24px rgba(0,0,0,0.25);
  }}
  .copy {{
    {copy_width}
    z-index: 2;
  }}
  h1 {{
    margin-top: {headline_margin};
    font-family: 'Noto Serif SC', 'SimSun', serif;
    font-size: {headline_size};
    line-height: 1.15;
    letter-spacing: 3px;
    color: #FDF9F0;
    text-shadow: 0 8px 26px rgba(0,0,0,0.38);
  }}
  .sub {{
    margin-top: {sub_margin};
    font-size: {sub_size};
    line-height: 1.5;
    color: #EBD8B4;
    font-weight: 500;
  }}
  .tags {{
    margin-top: {tags_margin};
    display: flex;
    flex-wrap: wrap;
    gap: 10px;
    justify-content: {tags_justify};
  }}
  .tag {{
    {tag_css}
    border-radius: 999px;
    border: 1px solid rgba(235,216,180,0.45);
    background: rgba(247,243,234,0.08);
    color: #F7F3EA;
    white-space: nowrap;
  }}
  .divider {{
    width: 82%;
    display: flex;
    align-items: center;
    gap: 18px;
    color: rgba(235,216,180,0.78);
    font-size: 21px;
    letter-spacing: 4px;
    z-index: 2;
  }}
  .divider::before, .divider::after {{
    content: '';
    flex: 1;
    height: 1px;
    background: linear-gradient(90deg, transparent, rgba(201,154,78,0.65), transparent);
  }}
  .avatar-stage {{
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    z-index: 2;
    flex-shrink: 0;
  }}
  .portrait-frame {{
    border-radius: 28px;
    overflow: hidden;
    border: 3px solid rgba(201,154,78,0.75);
    box-shadow: 0 18px 42px rgba(0,0,0,0.38);
  }}
  .portrait-frame img {{
    width: 100%;
    height: 100%;
    object-fit: cover;
    display: block;
  }}
  .seal {{
    {seal_css}
    border: 1.5px solid #C99A4E;
    border-radius: 999px;
    background: rgba(16,38,36,0.85);
    color: #F3D9A4;
    letter-spacing: 2px;
    white-space: nowrap;
  }}
</style>
</head>
<body>
  <div class="frame">
    {_skyline_motif_svg()}
    <div class="copy">
      <div class="badge-row">{brand_safe} · {platform_safe}</div>
      <h1>{title_safe}</h1>
      <div class="sub">{sub_safe}</div>
      <div class="tags">{tags_html}</div>
    </div>
    {divider_html}
    <div class="avatar-stage">
      {avatar_visual_html}
      <div class="seal">AI数字人推荐官 · {persona_safe}</div>
    </div>
  </div>
</body>
</html>
"""
    return _render_html_to_png(page_html, output_png, width, height, edge_browser_path)


def render_avatar_portrait(output_png: Path, edge_browser_path: str) -> Path:
    portrait_html = f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"/><style>
  body {{ margin:0; width:720px; height:960px; display:flex; align-items:center; justify-content:center;
          background: radial-gradient(circle at 50% 35%, #275752, #122927 78%); }}
</style></head>
<body>{_quyouli_avatar_svg(width=620, height=758)}</body></html>"""
    return _render_html_to_png(portrait_html, output_png, 720, 960, edge_browser_path)


def render_video_hud_overlay(
    script: PlatformScript,
    persona_name: str,
    brand_slogan: str,
    output_png: Path,
    edge_browser_path: str,
) -> Path:
    """保留旧调用接口，视频只落人物署名，不叠加封面文案或平台标签。"""
    width, height = map(int, script.resolution.split('x'))
    output_png.parent.mkdir(parents=True, exist_ok=True)
    portrait_overlay((width, height), persona_name).save(output_png)
    return output_png


def render_rounded_mask(width: int, height: int, radius: int, output_png: Path) -> Path:
    """使用 4x 超采样生成抗锯齿圆角灰度蒙版（用于 FFmpeg alphamerge）。"""
    output_png.parent.mkdir(parents=True, exist_ok=True)
    scale = 4
    big = Image.new("L", (width * scale, height * scale), 0)
    draw = ImageDraw.Draw(big)
    draw.rounded_rectangle(
        (0, 0, width * scale - 1, height * scale - 1),
        radius=radius * scale,
        fill=255,
    )
    mask = big.resize((width, height), Image.Resampling.LANCZOS)
    mask.save(output_png, format="PNG")
    return output_png
