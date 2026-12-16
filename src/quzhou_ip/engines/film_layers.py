"""《一揖入衢州》题字、落印与字幕。只绘制静态透明层，运镜交给 FFmpeg。"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

from quzhou_ip.engines.director import SubtitleCue


@lru_cache(maxsize=1)
def _apple_fonts() -> dict[str, Path]:
    base = Path('/System/Library')
    return {p.name: p for folder, pattern in [('AssetsV2', 'com_apple_MobileAsset_Font*/**/*'),
                                              ('Fonts', '**/*')]
            for p in (base / folder).glob(pattern) if p.suffix.lower() in {'.ttf', '.otf', '.ttc'}}


@lru_cache(maxsize=64)
def _font(face: str, px: int) -> ImageFont.FreeTypeFont:
    choices = {
        'ink': [('Xingkai.ttc', 0), ('Kaiti.ttc', 0), ('simkai.ttf', 0)],
        'song': [('Songti.ttc', 6), ('simsun.ttc', 0), ('NotoSerifCJK-Regular.ttc', 2)],
        'seal': [('WeibeiSC-Bold.otf', 0), ('simkai.ttf', 0)],
    }
    for name, index in choices.get(face, []) + [('PingFang.ttc', 7), ('msyh.ttc', 0),
                                                ('STHeiti Medium.ttc', 0), ('NotoSansCJK-Regular.ttc', 2)]:
        try:
            return ImageFont.truetype(str(_apple_fonts().get(name, name)), px, index=index)
        except OSError:
            continue
    raise RuntimeError('未找到可用的中文字体，请安装 Noto Sans CJK。')


def _seal(layer: Image.Image, x: float, y: float, width: int, label: str) -> None:
    h = round(width * 1.82)
    stamp = Image.new('RGBA', (width, h), '#b33824')
    draw = ImageDraw.Draw(stamp)
    pad = max(1, width // 13)
    draw.rectangle((pad, pad, width-pad-1, h-pad-1), outline='#f4ab86')
    for i, ch in enumerate(label):
        draw.text((width/2, h*(.30 + i*.40)), ch, font=_font('seal', round(width*.72)),
                  anchor='mm', fill='#fff1d8')
    layer.alpha_composite(stamp, (round(x-width/2), round(y-h/2)))


def film_shade(size: tuple[int, int], *, host: bool, title: bool) -> Image.Image:
    # Paint at low resolution: smooth feathering without a full-size per-pixel loop.
    wide = size[0] / size[1] >= 1.3
    mask = Image.new('L', (160, 160))
    values = []
    for j in range(160):
        y = j / 159
        for i in range(160):
            x = i / 159
            bottom = max(0, (y-.56)/.44) ** 1.4 * .87
            if host and not wide:
                bottom = max(bottom, min(.75, max(0, (y-.45)*2.35)))
            if host and wide:
                # The avatar starts at 43% of the frame. Hide the join completely.
                u = min(1, max(0, (x-.44)/.25))
                edge = 1-u*u*(3-2*u)
            else:
                edge = (.6 if title and not host else .16) * max(0, 1-x/.32)**2
            vignette = .17*((x-.5)**2 + (y-.5)**2)*2
            values.append(round(255*(1-(1-bottom)*(1-edge)*(1-vignette))))
    mask.putdata(values)
    layer = Image.new('RGBA', size, '#082725' if host else '#061917')
    layer.putalpha(mask.resize(size, Image.Resampling.BICUBIC))
    return layer


def _shadowed(layer: Image.Image, lettering: Image.Image, radius: float) -> None:
    shade = Image.new('RGBA', layer.size, '#041311')
    shade.putalpha(lettering.getchannel('A').filter(ImageFilter.GaussianBlur(radius)))
    layer.alpha_composite(shade, (0, max(1, round(radius/2))))
    layer.alpha_composite(lettering)


def portrait_overlay(size: tuple[int, int], name: str) -> Image.Image:
    w, h = size
    wide = w/h >= 1.3
    layer = Image.new('RGBA', size)
    text = Image.new('RGBA', size)
    draw = ImageDraw.Draw(text)
    x, y = (w*.25, h*.42) if wide else (w*.49, h*min(.665, .835-.28*w/h))
    px = round(min(w,h) * (.194 if wide else min(.128, .11*h/w)) * min(1, 3/max(1, len(name))))
    for i, ch in enumerate(name):
        dx = (i-(len(name)-1)/2)*px*.96
        draw.text((x+dx, y+(.09 if i%2 else -.03)*px), ch, anchor='mm',
                  font=_font('ink', round(px*(.93 if i%2 else 1.07))), fill='#f1d899')
    _seal(text, x+px*(len(name)*.48+.16), y+px*.18, round(px*.23), '小礼')
    draw.text((x, y+px*.86), '衢 州 文 旅   A I   数 字 人', anchor='mm',
              font=_font('song', round(min(w,h)*(.037 if wide else .031))), fill='#fcf3df')
    _shadowed(layer, text, px*.035)
    return layer


def location_title(item_id: str, title: str) -> str:
    # Long catalogue names and marketing suffixes are not on-screen copy.
    names = {
        'lanke_mountain': '烂柯棋韵', 'shuitingmen_gate': '水亭门', 'shuitingmen_lanterns': '水亭夜色',
        'quzhou_kaobing': '烧饼示意', 'xianla_braised': '三头一掌', 'qujiang_dusk': '衢江暮色',
        'sanmenyuan_village': '三门源古村', 'longyou_longzhou_pagoda': '龙洲塔',
        'qingyang_village': '清漾村', 'changshan_tangxi_bridge': '傥溪古桥', 'qianjiangyuan_park': '钱江源',
    }
    return names.get(item_id, title.split('·')[0].strip()[:7])


def location_overlay(size: tuple[int, int], label: str, notice: str = '') -> Image.Image:
    w, h = size
    layer = film_shade(size, host=False, title=bool(label))
    if notice:
        draw = ImageDraw.Draw(layer)
        draw.text((w*.94, h*.085), notice, font=_font('sans', round(min(w,h)*.033)),
                  fill='#fff5de', stroke_fill='#12211d', stroke_width=2, anchor='rm')
    if not label:
        return layer
    text = Image.new('RGBA', size)
    draw = ImageDraw.Draw(text)
    px = round(min(min(w,h)*.056, h*.46/(len(label)+1)))
    x, y = w*(.09 if w > h else .113), h*(.36 if w > h else .27)
    for i, ch in enumerate(label):
        draw.text((x, y+(i-(len(label)-1)/2)*px*1.22), ch, font=_font('song', px),
                  fill='#fff5de', stroke_width=1, stroke_fill='#18241c50', anchor='mm')
    _seal(text, x, y+(len(label)*.61+.94)*px, round(px*.68), '衢州')
    _shadowed(layer, text, px*.055)
    return layer


def caption_track(cues: list[SubtitleCue], size: tuple[int, int], fps: int, folder: Path) -> tuple[Path, int]:
    """One timed PNG stream, including blank gaps, even on FFmpeg builds without libass."""
    w, h = size
    px = round(min(size)*(.044 if w > h else .049))
    font = _font('sans', px)
    strip_h = px*3
    bottom = round(h*(.08 if w > h else .135))
    changes: dict[int, tuple[str, ...]] = {0: ()}
    for cue in cues:
        lines = ['']
        for ch in cue.text.strip():
            if font.getlength(lines[-1]+ch) > w*.84:
                lines.append('')
            lines[-1] += ch
        pages = [tuple(lines[i:i+2]) for i in range(0, len(lines), 2)]
        for i, page in enumerate(pages):
            changes[round((cue.start_sec+cue.duration_sec*i/len(pages))*fps)] = page
        changes[round(cue.end_sec*fps)] = ()

    manifest = ['ffconcat version 1.0']
    frames = sorted(changes)
    for i, start in enumerate(frames):
        lines = changes[start]
        strip = Image.new('RGBA', (w, strip_h))
        ink = Image.new('RGBA', strip.size)
        draw = ImageDraw.Draw(ink)
        for j, line in enumerate(reversed(lines)):
            draw.text((w/2, strip_h-px*(.77+1.25*j)), line, font=font, anchor='mm',
                      fill='#fffaf0', stroke_width=max(1, px//34), stroke_fill='#07171480')
        _shadowed(strip, ink, px*.065)
        file = f'cap_{i}.png'
        strip.save(folder / file)
        manifest.extend([f'file {file}', f'option framerate {fps}'])
        if i+1 < len(frames):
            manifest.append(f'duration {(frames[i+1]-start)/fps:.8f}')
    path = folder / 'captions.ffconcat'
    path.write_text('\n'.join(manifest)+'\n', encoding='utf-8')
    return path, h-bottom-strip_h
