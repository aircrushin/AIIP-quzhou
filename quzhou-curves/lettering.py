"""Optical title masks and the six material ribbons that resolve into 衢."""
from functools import lru_cache
from io import BytesIO

import cv2 as cv
import numpy as np
from fontTools.ttLib import TTFont
from PIL import Image, ImageDraw, ImageFont

from optics import EDIT, HERE, bell, byte, mix, rgb, smooth, soft, unit, wash

PAPER = 'fff0ce'
INK = '18191a'

# Distinct CJK display faces for beat-synced kinetic title flashes (macOS system assets + fallback).
FONT_CATALOG = {
    'noto': (None, 0),
    'song_light': ('/System/Library/Fonts/Supplemental/Songti.ttc', 3),
    'song_black': ('/System/Library/Fonts/Supplemental/Songti.ttc', 0),
    'fangsong': ('/System/Library/AssetsV2/com_apple_MobileAsset_Font8/1b6b2f148cdf17dd0d788706c83c61ca1998c3a6.asset/AssetData/STFANGSO.ttf', 0),
    'kaiti': ('/System/Library/AssetsV2/com_apple_MobileAsset_Font8/88d6cc32a907955efa1d014207889413890573be.asset/AssetData/Kaiti.ttc', 0),
    'kaiti_black': ('/System/Library/AssetsV2/com_apple_MobileAsset_Font8/88d6cc32a907955efa1d014207889413890573be.asset/AssetData/Kaiti.ttc', 5),
    'xingkai': ('/System/Library/AssetsV2/com_apple_MobileAsset_Font8/13b8ce423f920875b28b551f9406bf1014e0a656.asset/AssetData/Xingkai.ttc', 0),
    'weibei': ('/System/Library/AssetsV2/com_apple_MobileAsset_Font8/c745f84f5eb15b1f594d3769dc86146fccee61ff.asset/AssetData/WeibeiSC-Bold.otf', 0),
    'pingfang_ultra': ('/System/Library/AssetsV2/com_apple_MobileAsset_Font8/86ba2c91f017a3749571a82f2c6d890ac7ffb2fb.asset/AssetData/PingFang.ttc', 23),
    'pingfang_semi': ('/System/Library/AssetsV2/com_apple_MobileAsset_Font8/86ba2c91f017a3749571a82f2c6d890ac7ffb2fb.asset/AssetData/PingFang.ttc', 11),
    'lanting_heavy': ('/System/Library/AssetsV2/com_apple_MobileAsset_Font8/f14049099a04e570b893c01d9a4cd71f87c9e8d8.asset/AssetData/Lantinghei.ttc', 2),
    'lanting_light': ('/System/Library/AssetsV2/com_apple_MobileAsset_Font8/f14049099a04e570b893c01d9a4cd71f87c9e8d8.asset/AssetData/Lantinghei.ttc', 1),
    'yuanti': ('/System/Library/AssetsV2/com_apple_MobileAsset_Font8/4a418d1fa4860652a3241e8ee457806c8557fc64.asset/AssetData/Yuanti.ttc', 2),
    'toppan_mincho': ('/System/Library/AssetsV2/com_apple_MobileAsset_Font8/36a81f2dad2ef266c50802d85839e0201fcf4e57.asset/AssetData/ToppanBunkyuMidashiMinchoStdN-ExtraBold.otf', 0),
    'toppan_gothic': ('/System/Library/AssetsV2/com_apple_MobileAsset_Font8/c6dd5dda81ed310c2248630a4e62f4fd71316d91.asset/AssetData/ToppanBunkyuMidashiGothicStdN-ExtraBold.otf', 0),
    'lingwai': ('/System/Library/AssetsV2/com_apple_MobileAsset_Font8/78f88149335340bffebcfade41e6a326a865625c.asset/AssetData/LingWaiSC-Medium.otf', 0),
}


class Letterpress:
    def __init__(self, width):
        self.scale = width/1920
        self.faces = {}
        for path in sorted((HERE/'fonts').glob('*.woff2')):
            with TTFont(path) as font:
                chars = font.getBestCmap()
                font.flavor = None
                buf = BytesIO()
                font.save(buf)
                self.faces.update({chr(cp):buf.getvalue() for cp in chars})

    @lru_cache(maxsize=64)
    def font(self, char, size):
        return ImageFont.truetype(BytesIO(self.faces[char]), size)

    @lru_cache(maxsize=128)
    def style_font(self, style, size):
        path, index = FONT_CATALOG.get(style, (None, 0))
        if path is not None:
            try:
                return ImageFont.truetype(path, size, index=index)
            except OSError:
                pass
        return None

    @lru_cache(maxsize=256)
    def mask(self, text, size, spacing, style='noto', outline=False, tilt=0.0):
        size = max(1, round(size*self.scale))
        spacing *= self.scale
        custom = None if style == 'noto' else self.style_font(style, size)
        if custom is None and text[0].isascii():
            runs = [(text, self.font(text[0], size), 0.)]
        else:
            runs, end = [], 0.
            for char in text:
                face = custom if custom is not None else self.font(char, size)
                runs.append((char, face, end))
                end += face.getlength(char) + spacing
        stroke_w = max(2, round(size * 0.032)) if outline else 0
        pad = max(18, round(size * 0.18)) + stroke_w * 2
        bounds = [(x + a, b, x + c, d) for txt, face, x in runs
                  for a,b,c,d in [face.getbbox(txt, anchor='ls', stroke_width=stroke_w)]]
        left = int(np.floor(min(row[0] for row in bounds)))
        top = min(row[1] for row in bounds)
        right = int(np.ceil(max(row[2] for row in bounds)))
        bottom = max(row[3] for row in bounds)
        w_c = right - left + pad * 2
        h_c = bottom - top + pad * 2
        if abs(tilt) > 0.05 and len(runs) >= 2:
            canvas = Image.new('L', (w_c, h_c), 0)
            n = len(runs)
            for idx, (txt, face, x) in enumerate(runs):
                ch_img = Image.new('L', (w_c, h_c), 0)
                d = ImageDraw.Draw(ch_img)
                cx = x - left + pad
                cy = -top + pad
                # Gentle arc drop at outer characters + tangent tilt
                pos = (idx / (n - 1)) * 2 - 1  # -1 .. +1
                dy = round(abs(pos) * size * 0.04)
                if outline:
                    d.text((cx, cy + dy), txt, font=face, fill=0, anchor='ls',
                           stroke_width=stroke_w, stroke_fill=255)
                else:
                    d.text((cx, cy + dy), txt, font=face, fill=255, anchor='ls')
                # Rotate around glyph visual center
                gb = ch_img.getbbox()
                if gb:
                    center = ((gb[0] + gb[2]) / 2, (gb[1] + gb[3]) / 2)
                    ch_img = ch_img.rotate(-pos * tilt, resample=Image.Resampling.BICUBIC, center=center)
                canvas = Image.fromarray(np.maximum(np.asarray(canvas), np.asarray(ch_img)))
        else:
            canvas = Image.new('L', (w_c, h_c), 0)
            draw = ImageDraw.Draw(canvas)
            for txt, face, x in runs:
                if outline:
                    draw.text((x-left+pad, -top+pad), txt, font=face, fill=0, anchor='ls',
                              stroke_width=stroke_w, stroke_fill=255)
                else:
                    draw.text((x-left+pad, -top+pad), txt, font=face, fill=255, anchor='ls')
        arr = np.asarray(canvas, dtype='f') / 255
        # Tight-crop with clean margin for glow/shadow
        nz = np.argwhere(arr > 0.004)
        if nz.size:
            m = max(10, round(12 * self.scale))
            y0, x0 = np.maximum(0, nz.min(axis=0) - m)
            y1, x1 = np.minimum(arr.shape, nz.max(axis=0) + m + 1)
            arr = arr[y0:y1, x0:x1]
        return arr

    def exposed(self, im, text, size, y, colour, alpha=1, spacing=7, shadow=False,
                style='noto', outline=False, tilt=0.0, flash=0.0, x_shift=0.0):
        if alpha <= 0:
            return
        mask = self.mask(text, round(size, 1), round(spacing, 1), style, outline, round(tilt, 2))
        h, w = mask.shape
        x0 = (im.shape[1]-w)//2 + round(x_shift * self.scale)
        y0 = round(y*self.scale-h/2)
        # Clamp gracefully if large display glyph nears vertical margin
        x0 = max(0, min(im.shape[1] - w, x0))
        y0 = max(0, min(im.shape[0] - h, y0))
        roi = im[y0:y0+h, x0:x0+w]
        if shadow:
            shade = soft(mask, 4.5*self.scale)*(.76*alpha)
            roi[:] = byte(mix(roi,'141313' if colour == PAPER else 'fff6d8',shade))
        if flash > 0:
            # Crisp optical exposure bloom on musical hit frames
            halo = soft(mask, 9.0*self.scale)*(0.58*flash*alpha)
            bloom_col = 'fff8e4' if colour == PAPER else '101112'
            roi[:] = byte(mix(roi, bloom_col, halo))
        roi[:] = byte(mix(roi, colour, mask*alpha))


def bezier(values):
    a = np.asarray(values, dtype='f')
    t = np.linspace(0,1,24,dtype='f')[:,None]
    return (1-t)**3*a[0] + 3*(1-t)**2*t*a[1] + 3*(1-t)*t**2*a[2] + t**3*a[3]


# Independent writing paths, for motion only. The final impression is the Noto glyph.
STROKES = [
    ((77,28),(62,50),(43,69),(19,84)),
    ((84,109),(66,142),(42,171),(12,192)),
    ((53,168),(50,235),(51,308),(49,375)),
    ((106,39),(108,73),(108,115),(107,146)),
    ((108,43),(125,42),(160,38),(181,38),(182,66),(180,122),(179,147)),
    ((109,74),(132,72),(155,72),(179,71)),
    ((110,105),(133,104),(156,102),(179,102)),
    ((109,137),(133,134),(157,135),(179,134)),
    ((210,34),(211,71),(211,111),(210,145)),
    ((211,39),(236,38),(266,35),(287,35),(288,63),(286,122),(285,145)),
    ((213,72),(237,70),(261,69),(286,69)),
    ((212,102),(235,101),(259,100),(286,100)),
    ((211,133),(239,131),(260,131),(285,130)),
    ((149,158),(131,187),(112,216),(80,237)),
    ((114,204),(113,259),(114,312),(111,367)),
    ((184,156),(199,162),(211,177),(211,190)),
    ((115,213),(163,208),(220,207),(280,202)),
    ((199,209),(197,251),(198,296),(196,343)),
    ((116,253),(154,250),(207,249),(269,245)),
    ((114,296),(159,292),(212,291),(269,286)),
    ((113,343),(159,340),(224,339),(285,333)),
    ((307,73),(327,72),(349,70),(373,65)),
    ((299,163),(330,160),(362,157),(393,152)),
    ((353,158),(352,218),(355,292),(352,352),(350,383),(332,389),(310,366)),
]
RIBBONS = ['72b1ac','a7754f','50878c','e89d5c','758e75','e7dabc']


def fixed_length(points, n=48):
    lengths = np.r_[0,np.cumsum(np.linalg.norm(np.diff(points,axis=0), axis=1))]
    sample = np.linspace(0, lengths[-1], n)
    return np.stack([np.interp(sample,lengths,points[:,i]) for i in (0,1)],axis=1).astype('f')


class Endcard:
    def __init__(self, g, press):
        self.g = g
        self.press = press
        self.feather = g.fbm(267,6,ratio=2.3)
        self.strokes = []
        for path in STROKES:
            points = fixed_length(np.concatenate([bezier(path[i:i+4]) for i in range(0,len(path)-1,3)]))
            self.strokes.append((points - [201,200])*[.692,.69]+[960,397])

    def horizon(self, t):
        g = self.g
        tail = smooth((t-4.42)/.85)
        first = smooth(t/.56)
        base = 522+510*first-44*tail
        d = g.y - base - .000147*(g.x-45*np.sin(.75*t))**2
        im = rgb('0d1519') + g.light((g.x-60)/996,(g.y-260)/570,'09161d')
        im += g.paper[..., None] * .24 + wash(g.fibre * .014, '5e675d')
        im += wash(bell((d+60)/142)*(1.03+.065*self.feather), '244956')
        im += wash(bell((d+22)/39)*(.25+.18*tail)*unit(.83+.11*self.feather), '516d67')
        im += wash((.18+.48*tail)*bell(d/10)*bell((g.x+35)/1095),'dd7746')
        im = mix(im, rgb('091114') + wash(bell((d-16)/42), '132c2a') + g.paper[...,None]*.18, smooth(d/26))
        return g.develop(im,.16)

    def gather(self,t):
        g = self.g
        im = self.horizon(t)
        dust = np.zeros((g.h,g.w,3),'uint8')
        for i, dst in enumerate(self.strokes):
            band = i//4
            q = np.linspace(0,1,len(dst))
            p = (q+(i%4))*0.25
            startx = p*2020-51+(3.2-band)*9
            starty = 519+.000157*(startx-960)**2 + (band-2.5)*12
            src = np.stack((startx,starty),axis=1)
            u = smooth((t-.035-i*.008)/.94)
            moving = src*(1-u) + dst*u
            moving[:,0] += (22+band*13)*np.sin(2*np.pi*q+band)*np.sin(np.pi*u)
            moving[:,1] -= (39+band*19)*np.sin(np.pi*q)*np.sin(np.pi*u)
            xy = np.rint(moving*g.s*8).astype('int32')
            intensity = (.69+.31*smooth(t/.28))*(1-smooth((t-.90)/.42))
            tint = tuple(float(c*intensity) for c in rgb(RIBBONS[band]))
            cv.polylines(dust,[xy],False,tint,max(1,round((2.1+3.0*u)*g.s)),cv.LINE_AA,shift=3)
        im = cv.add(im, soft(dust, 4.4*g.s))
        return cv.add(im, dust)

    def frame(self, t, beat_t=None):
        if beat_t is not None:
            # Beat-locked endcard for reference music:
            # Ribbons gather during the quiet suspension (0..beat_t), carving '衢',
            # then the closing copy snaps in crisply on the final chord hit at beat_t (17.28s).
            g_scale = 1.36 / max(0.8, beat_t)
            im = self.gather(t * g_scale) if t < beat_t else self.horizon(t * g_scale)
            char_alpha = smooth((t - beat_t * 0.56) / (beat_t * 0.36))
            hit_flash = float(np.exp(-max(0.0, t - beat_t) * 14.0)) if t >= beat_t else 0.0
            self.press.exposed(im, '衢', 293, 398, 'eed4b0', char_alpha, spacing=0, flash=hit_flash * 0.7)
            zh_alpha = smooth((t - beat_t) / 0.16)
            en_alpha = smooth((t - (beat_t + 0.08)) / 0.18)
            self.press.exposed(im, EDIT['endTitle']['zh'], 61, 632, PAPER, zh_alpha, spacing=6.5, flash=hit_flash * 0.5)
            self.press.exposed(im, EDIT['endTitle']['en'], 40, 709, PAPER, en_alpha, spacing=0)
            return im
        im = self.gather(t) if t < 1.36 else self.horizon(t)
        # One colour for the carved character, paper white for the two lines below.
        self.press.exposed(im,'衢', 293,398,'eed4b0',smooth((t-.85)/.47),spacing=0)
        self.press.exposed(im, EDIT['endTitle']['zh'], 61,632,PAPER,smooth((t-1.44)/.54),spacing=6.5)
        self.press.exposed(im, EDIT['endTitle']['en'], 40,709,PAPER,smooth((t-1.64)/.6),spacing=0)
        return im
