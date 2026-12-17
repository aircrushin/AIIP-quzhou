"""Reuse the 20s Quzhou Curves reference film + Anthropic audio and replace the ending to highlight the Quyouli AI IP project."""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

import cv2 as cv
import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))

from lettering import Endcard, Letterpress, PAPER  # noqa: E402
from optics import FPS, Glass, bell, byte, mix, rgb, smooth, soft, wash  # noqa: E402

REF_VIDEO = HERE / 'quzhou-curves-reference.mp4'
REF_AUDIO = HERE / 'out' / 'ref_audio.m4a'
ZUOYI_VIDEO = ROOT / 'assets' / 'avatar' / 'actions' / 'action_zuoyi_25fps.mp4'

SONGTI_PATH = '/System/Library/Fonts/Supplemental/Songti.ttc'
PINGFANG_PATH = (
    '/System/Library/AssetsV2/com_apple_MobileAsset_Font8/'
    '86ba2c91f017a3749571a82f2c6d890ac7ffb2fb.asset/AssetData/PingFang.ttc'
)
GEORGIA_ITALIC_PATH = '/System/Library/Fonts/Supplemental/Georgia Italic.ttf'

TOTAL_FRAMES = 500
GATHER_FRAME = 400   # 16.00s
BEAT_FRAME = 432     # 17.28s (final chord hit in Anthropic audio)


def load_zuoyi_frames(start_sec: float = 1.05, end_sec: float = 2.68, count: int = 68) -> list[np.ndarray]:
    """Load and smoothly time-stretch the Song-dynasty Zuoyi gesture frames (RGB uint8)."""
    cap = cv.VideoCapture(str(ZUOYI_VIDEO))
    if not cap.isOpened():
        raise FileNotFoundError(f'Cannot open {ZUOYI_VIDEO}')
    src_fps = cap.get(cv.CAP_PROP_FPS) or 25.0
    frames: list[np.ndarray] = []
    while True:
        ok, bgr = cap.read()
        if not ok:
            break
        frames.append(cv.cvtColor(bgr, cv.COLOR_BGR2RGB))
    cap.release()
    if not frames:
        raise RuntimeError(f'No frames decoded from {ZUOYI_VIDEO}')

    f0 = max(0.0, start_sec * src_fps)
    f1 = min(float(len(frames) - 1), end_sec * src_fps)
    out: list[np.ndarray] = []
    for i in range(count):
        pos = f0 + (f1 - f0) * (i / max(1, count - 1))
        lo = int(np.floor(pos))
        hi = min(len(frames) - 1, lo + 1)
        frac = pos - lo
        if frac < 1e-4 or lo == hi:
            out.append(frames[lo])
        else:
            blended = frames[lo].astype('f') * (1.0 - frac) + frames[hi].astype('f') * frac
            out.append(np.clip(blended, 0, 255).astype('uint8'))
    return out


class QuyouliEndcard:
    """Beat-locked Quyouli project showcase ending matching Quzhou Curves darkroom optics."""

    def __init__(self, g: Glass, press: Letterpress):
        self.g = g
        self.press = press
        self.base_end = Endcard(g, press)
        self.zuoyi = load_zuoyi_frames(1.00, 2.78, TOTAL_FRAMES - BEAT_FRAME)

        # Fonts (all verified full CJK/symbol glyph coverage on macOS)
        self.f_song_black = ImageFont.truetype(SONGTI_PATH, 134, index=0)
        self.f_song_slogan = ImageFont.truetype(SONGTI_PATH, 44, index=1)
        self.f_song_card_val = ImageFont.truetype(SONGTI_PATH, 37, index=1)
        self.f_song_seal = ImageFont.truetype(SONGTI_PATH, 21, index=1)
        self.f_pf_eyebrow = ImageFont.truetype(PINGFANG_PATH, 24, index=7)
        self.f_pf_card_lbl = ImageFont.truetype(PINGFANG_PATH, 20, index=7)
        self.f_pf_card_sub = ImageFont.truetype(PINGFANG_PATH, 18, index=3)
        self.f_pf_badge = ImageFont.truetype(PINGFANG_PATH, 18, index=7)
        self.f_italic = ImageFont.truetype(GEORGIA_ITALIC_PATH, 26)

        # Portrait window geometry (arched Song moon-gate silhouette on the left)
        self.px, self.py = 155, 132
        self.pw, self.ph = 540, 756
        self._build_portrait_masks()
        self._build_right_overlay()

    def _build_portrait_masks(self):
        w, h = self.pw, self.ph
        yy, xx = np.mgrid[0:h, 0:w].astype('f')
        # Signed distance inside Song-arch silhouette (negative = inside, 0 = border, positive = outside)
        arch_r = w * 0.5
        side_sd = np.abs(xx - w * 0.5) - (w * 0.5 - 2.0)
        top_sd = np.where(
            yy < arch_r,
            np.sqrt((xx - w * 0.5) ** 2 + (yy - arch_r) ** 2) - (arch_r - 2.0),
            side_sd,
        )
        bottom_sd = yy - (h - 2.0)
        outside = np.maximum(top_sd, bottom_sd)

        alpha = np.clip(1.0 - (outside + 1.0) / 3.0, 0.0, 1.0)
        # Gentle bottom atmospheric dissolve into the darkroom horizon
        bottom_fade = smooth((h - yy) / 155.0)
        edge_feather = smooth((w * 0.5 - np.abs(xx - w * 0.5)) / 14.0)
        self.p_alpha = alpha * (0.24 + 0.76 * bottom_fade) * (0.62 + 0.38 * edge_feather)

        # Delicate warm gold hairline strictly along the arch & upper sides
        rim = np.exp(-((top_sd / 1.35) ** 2)) * (yy < h - 120) * smooth((h - 90 - yy) / 90.0)
        self.p_rim = rim[..., None]

    def _build_right_overlay(self):
        """Render the static crisp project typography & 3 capability cards into an RGBA canvas."""
        canvas = Image.new('RGBA', (1920, 1080), (0, 0, 0, 0))
        d = ImageDraw.Draw(canvas)

        x0 = 768
        # Eyebrow
        d.text((x0 + 2, 168), '南孔圣地 · 衢州文旅 AI 数字人 IP', font=self.f_pf_eyebrow, fill=(134, 203, 197, 245))

        # Hero Title: 衢有礼 + dynamic seal placement
        d.text((x0, 224), '衢有礼', font=self.f_song_black, fill=(238, 212, 176, 255))
        tb = d.textbbox((x0, 224), '衢有礼', font=self.f_song_black)
        seal_x, seal_y, seal_w, seal_h = tb[2] + 24, 266, 94, 40
        d.rounded_rectangle([seal_x, seal_y, seal_x + seal_w, seal_y + seal_h], radius=7, fill=(184, 59, 42, 242), outline=(238, 212, 176, 170), width=1)
        sb = d.textbbox((0, 0), 'AI IP', font=self.f_song_seal)
        sw, sh = sb[2] - sb[0], sb[3] - sb[1]
        d.text((seal_x + (seal_w - sw) / 2 - sb[0], seal_y + (seal_h - sh) / 2 - sb[1]), 'AI IP', font=self.f_song_seal, fill=(255, 240, 206, 255))

        # Slogan
        d.text((x0 + 2, 396), '一揖有礼，她把衢州讲给天下', font=self.f_song_slogan, fill=(255, 240, 206, 252))

        # Thin gold-to-celadon gradient hairline divider
        for dx in range(0, 960):
            fade = max(0.0, 1.0 - (dx / 960.0) ** 1.35)
            r = int(201 * fade + 36 * (1 - fade))
            g_c = int(154 * fade + 73 * (1 - fade))
            b = int(78 * fade + 86 * (1 - fade))
            a = int(195 * fade)
            d.line([(x0 + dx, 470), (x0 + dx, 471)], fill=(r, g_c, b, a))

        # Three concise capability cards
        cards = [
            ('本地低成本出片', '≈¥0.01 / 条', '云端配音 · 六端 3–6 分钟', (114, 177, 172)),
            ('网易帝王蟹调用', 'Skill · MCP', '分镜 · 动作 · 合规红线拦截', (232, 157, 92)),
            ('实时互动直播', '24h 在线', '听得见 · 答得上 · 有动作', (114, 177, 172)),
        ]
        cw, ch, gap = 306, 166, 21
        cy = 514
        for idx, (lbl, val, sub, accent) in enumerate(cards):
            cx = x0 + idx * (cw + gap)
            # Translucent dark celadon card
            d.rounded_rectangle(
                [cx, cy, cx + cw, cy + ch],
                radius=14,
                fill=(12, 31, 37, 210),
                outline=(accent[0], accent[1], accent[2], 125),
                width=1,
            )
            # Subtle top accent bar
            d.rounded_rectangle([cx + 22, cy + 16, cx + 68, cy + 20], radius=2, fill=(*accent, 235))
            d.text((cx + 22, cy + 32), lbl, font=self.f_pf_card_lbl, fill=(*accent, 245))
            d.text((cx + 22, cy + 68), val, font=self.f_song_card_val, fill=(255, 240, 206, 255))
            d.text((cx + 22, cy + 123), sub, font=self.f_pf_card_sub, fill=(208, 194, 170, 230))

        # Bottom portrait caption strip + italic global signature
        d.text((x0 + 2, 738), 'Quzhou — Where Every Curve Connects.   ·   Quyouli Cultural AI IP', font=self.f_italic, fill=(216, 198, 168, 225))

        # Subtle badge beneath portrait arch (left column, centered)
        badge_txt = '南孔青瓷黛 · 宋韵作揖礼'
        bx, by, bw, bh = self.px + 125, 838, 290, 42
        d.rounded_rectangle([bx, by, bx + bw, by + bh], radius=21, fill=(13, 30, 36, 205), outline=(201, 154, 78, 150), width=1)
        bb = d.textbbox((0, 0), badge_txt, font=self.f_pf_badge)
        btw, bth = bb[2] - bb[0], bb[3] - bb[1]
        d.text((bx + (bw - btw) / 2 - bb[0], by + (bh - bth) / 2 - bb[1]), badge_txt, font=self.f_pf_badge, fill=(238, 212, 176, 245))

        arr = np.asarray(canvas, dtype='f')
        self.overlay_rgb = arr[..., :3]
        self.overlay_a = arr[..., 3:4] / 255.0

    def render_frame(self, frame: int) -> np.ndarray:
        t = (frame - GATHER_FRAME) / FPS
        beat_t = (BEAT_FRAME - GATHER_FRAME) / FPS  # 1.28s
        g_scale = 1.36 / max(0.8, beat_t)

        if frame < BEAT_FRAME:
            im = self.base_end.gather(t * g_scale)
            char_alpha = smooth((t - beat_t * 0.56) / (beat_t * 0.36))
            self.press.exposed(im, '衢', 293, 398, 'eed4b0', char_alpha, spacing=0)
            return self.g.frame_grain(im, frame)

        # Post-beat hero reveal (17.28s .. 20.00s)
        im = self.base_end.horizon(t * g_scale).astype('f')
        dt = t - beat_t
        hit_flash = float(np.exp(-max(0.0, dt) * 10.5))

        # Subtle warm optical bloom across the horizon on the chord hit
        if hit_flash > 0.01:
            bloom = wash(bell((self.g.y - 520) / 360.0) * bell(self.g.x / 1000.0) * (0.16 * hit_flash), 'ffdfba')
            im = np.clip(im + bloom, 0, 255)

        # Ease-in for portrait & right-column copy (clean optical handoff without glyph ghosting)
        reveal = smooth(dt / 0.24)
        ui_reveal = smooth((dt - 0.12) / 0.24)
        qu_fade_out = 1.0 - smooth(dt / 0.14)

        # Composite arched live Zuoyi portrait on the left
        z_idx = min(len(self.zuoyi) - 1, frame - BEAT_FRAME)
        src_p = cv.resize(self.zuoyi[z_idx], (self.pw, self.ph), interpolation=cv.INTER_AREA).astype('f')
        # Mild darkroom film harmony: subtle warm midtone lift & gentle blue-shadow blend
        src_p = np.clip(src_p * 0.96 + np.array([4.0, 2.0, -2.0], dtype='f'), 0, 255)

        roi = im[self.py:self.py + self.ph, self.px:self.px + self.pw]
        pa = (self.p_alpha * reveal)[..., None]
        roi[:] = roi * (1.0 - pa) + src_p * pa
        # Warm gold hairline along the Song-arch silhouette
        rim_col = rgb('eed4b0') * (0.72 + 0.28 * hit_flash)
        roi[:] = np.clip(roi + self.p_rim * reveal * rim_col, 0, 255)

        # Dissolve central '衢' cleanly into the right-hand '衢有礼' bloom
        if qu_fade_out > 0.01:
            u = smooth(dt / 0.14)
            sz_q = 293.0 * (1.0 - 0.12 * u)
            im_u8 = byte(im)
            self.press.exposed(
                im_u8, '衢', sz_q, 398.0, 'eed4b0',
                qu_fade_out, spacing=0, flash=hit_flash * 0.6,
            )
            im = im_u8.astype('f')

        # Composite right-side typography & cards
        oa = self.overlay_a * ui_reveal
        im = im * (1.0 - oa) + self.overlay_rgb * oa

        # Final subtle optical hit shimmer on the hero card
        if hit_flash > 0.02:
            im = np.clip(im + self.overlay_rgb * (oa * 0.22 * hit_flash), 0, 255)

        return self.g.frame_grain(byte(im), frame)


def copy_head_frames(src_mp4: Path, count: int):
    """Stream exact 0..count-1 RGB24 frames from quzhou-curves-reference.mp4."""
    cmd = [
        'ffmpeg', '-nostdin', '-hide_banner', '-loglevel', 'error',
        '-i', str(src_mp4), '-frames:v', str(count),
        '-f', 'rawvideo', '-pix_fmt', 'rgb24', 'pipe:1',
    ]
    frame_bytes = 1920 * 1080 * 3
    with subprocess.Popen(cmd, stdout=subprocess.PIPE) as proc:
        assert proc.stdout is not None
        for _ in range(count):
            buf = proc.stdout.read(frame_bytes)
            if len(buf) != frame_bytes:
                raise RuntimeError('Unexpected EOF while reading head frames from reference MP4')
            yield buf
        if proc.wait():
            raise SystemExit('FFmpeg failed decoding reference head frames')


def render_film(out_mp4: Path, poster_jpg: Path):
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    poster_jpg.parent.mkdir(parents=True, exist_ok=True)

    g = Glass(1920)
    press = Letterpress(1920)
    endcard = QuyouliEndcard(g, press)

    cmd = [
        'ffmpeg', '-nostdin', '-hide_banner', '-loglevel', 'error', '-y',
        '-thread_queue_size', '16', '-f', 'rawvideo', '-pixel_format', 'rgb24',
        '-video_size', '1920x1080', '-framerate', str(FPS), '-i', 'pipe:0',
        '-i', str(REF_AUDIO),
        '-vf', 'scale=out_color_matrix=bt709:out_range=tv,format=yuv420p',
        '-map', '0:v:0', '-map', '1:a:0',
        '-c:v', 'libx264', '-preset', 'medium', '-crf', '17',
        '-threads:v', '5', '-colorspace', 'bt709', '-color_primaries', 'bt709',
        '-color_trc', 'bt709', '-color_range', 'tv',
        '-c:a', 'aac', '-b:a', '256k', '-movflags', '+faststart',
        '-t', f'{TOTAL_FRAMES / FPS:.3f}',
        '-metadata', 'title=衢州 · 衢有礼',
        str(out_mp4),
    ]

    with subprocess.Popen(cmd, stdin=subprocess.PIPE) as ff:
        assert ff.stdin is not None
        try:
            for idx, buf in enumerate(copy_head_frames(REF_VIDEO, GATHER_FRAME)):
                ff.stdin.write(buf)
                if idx % 100 == 0:
                    print(f'head {idx}/{GATHER_FRAME}', flush=True)
            for frame in range(GATHER_FRAME, TOTAL_FRAMES):
                im = endcard.render_frame(frame)
                if frame == 470:
                    cv.imwrite(
                        str(poster_jpg),
                        cv.cvtColor(im, cv.COLOR_RGB2BGR),
                        [cv.IMWRITE_JPEG_QUALITY, 96],
                    )
                ff.stdin.write(im.tobytes())
            print(f'tail {TOTAL_FRAMES}/{TOTAL_FRAMES}', flush=True)
        finally:
            ff.stdin.close()
        if ff.wait():
            raise SystemExit('FFmpeg failed encoding final film')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, default=HERE / 'out' / 'quzhou-curves-quyouli.mp4')
    parser.add_argument('--poster', type=Path, default=HERE / 'out' / 'poster-quyouli.jpg')
    args = parser.parse_args()
    render_film(args.out, args.poster)
    print(f'OK: {args.out}')


if __name__ == '__main__':
    main()
