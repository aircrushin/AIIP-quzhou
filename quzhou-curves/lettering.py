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

    @lru_cache(maxsize=32)
    def font(self, char, size):
        return ImageFont.truetype(BytesIO(self.faces[char]), size)

    @lru_cache(maxsize=64)
    def mask(self, text, size, spacing):
        size = max(1, round(size*self.scale))
        spacing *= self.scale
        if text[0].isascii():
            runs = [(text, self.font(text[0], size), 0.)]
        else:
            runs, end = [], 0.
            for char in text:
                face = self.font(char, size)
                runs.append((char, face, end))
                end += face.getlength(char) + spacing
        bounds = [(x + a, b, x + c, d) for txt, face, x in runs
                  for a,b,c,d in [face.getbbox(txt, anchor='ls')]]
        left = int(np.floor(min(row[0] for row in bounds)))
        top = min(row[1] for row in bounds)
        right = int(np.ceil(max(row[2] for row in bounds)))
        bottom = max(row[3] for row in bounds)
        canvas = Image.new('L', (right-left+18, bottom-top+18))
        draw = ImageDraw.Draw(canvas)
        for txt, face, x in runs:
            draw.text((x-left+9, -top+9), txt, font=face, fill=255, anchor='ls')
        return np.asarray(canvas, dtype='f')/255

    def exposed(self, im, text, size, y, colour, alpha=1, spacing=7, shadow=False):
        if alpha <= 0:
            return
        mask = self.mask(text, size, spacing)
        h, w = mask.shape
        x0, y0 = (im.shape[1]-w)//2, round(y*self.scale-h/2)
        if not (0 <= y0 <= im.shape[0]-h and 0 <= x0 <= im.shape[1]-w):
            raise ValueError(f'Title outside the frame: {text}')
        roi = im[y0:y0+h, x0:x0+w]
        if shadow:
            shade = soft(mask, 4*self.scale)*(.72*alpha)
            roi[:] = byte(mix(roi,'161515' if colour == PAPER else 'fff5ce',shade))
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

    def frame(self, t):
        im = self.gather(t) if t < 1.36 else self.horizon(t)
        # One colour for the carved character, paper white for the two lines below.
        self.press.exposed(im,'衢', 293,398,'eed4b0',smooth((t-.85)/.47),spacing=0)
        self.press.exposed(im, EDIT['endTitle']['zh'], 61,632,PAPER,smooth((t-1.44)/.54),spacing=6.5)
        self.press.exposed(im, EDIT['endTitle']['en'], 40,709,PAPER,smooth((t-1.64)/.6),spacing=0)
        return im
