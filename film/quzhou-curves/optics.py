"""Shared darkroom. Coordinates on a 1920 by 1080 ground glass, RGB in 0..255."""
from pathlib import Path
import json

import cv2 as cv
import numpy as np

HERE = Path(__file__).resolve().parent
EDIT = json.loads((HERE / 'timeline.json').read_text(encoding='utf-8'))
CUT = {name: f for f, name in EDIT['shots']}
FPS = EDIT['fps']
cv.setNumThreads(3)


def unit(n):
    return np.clip(n, 0, 1)


def smooth(n):
    n = unit(n)
    return n * n * (3 - 2 * n)


def bell(n):
    return np.exp(-np.minimum(n * n, 50))


def byte(im):
    if not np.isfinite(im).all():
        raise ValueError('Non-finite pixel')
    return np.clip(im, 0, 255).astype('uint8')


def rgb(colour):
    if isinstance(colour, str):
        colour = bytes.fromhex(colour)
        return np.frombuffer(colour, np.uint8).astype('f')
    return np.asarray(colour, dtype='f')


def wash(matte, colour):
    return matte[..., None] * rgb(colour)


def mix(a, b, alpha):
    a, b = rgb(a), rgb(b)
    return a + (b - a) * unit(alpha)[..., None]


def ramp(light, *colours):
    # Develop a single-channel exposure through a dye transfer curve.
    swatches = np.stack([rgb(c) for c in colours])
    lut = np.stack([np.interp(np.linspace(0, len(colours)-1, 256),
                               np.arange(len(colours)), ch) for ch in swatches.T], axis=1).astype('f')
    return lut[byte(light * 255)]


def luma(im):
    return cv.cvtColor(im, cv.COLOR_RGB2GRAY).astype('f') / 255


def source(name):
    path = HERE / 'duck.jpg' if name == 'duck' else HERE.parents[1] / 'assets/broll' / (name + '.jpg')
    im = cv.imread(str(path))
    if im is None:
        raise FileNotFoundError(path)
    return cv.cvtColor(im, cv.COLOR_BGR2RGB)


def sample(im, u, v, interp=cv.INTER_LINEAR, border=cv.BORDER_REFLECT_101):
    u, v = np.broadcast_arrays(u, v)
    return cv.remap(im, np.ascontiguousarray(u, dtype='f'), np.ascontiguousarray(v, dtype='f'),
                    interp, borderMode=border)


def soft(im, sigma):
    if sigma < .3:
        return im
    if sigma > 4:
        h, w = im.shape[:2]
        k = max(2, int(sigma / 2.5))
        reduced = cv.resize(im, (max(1, w//k), max(1, h//k)), interpolation=cv.INTER_AREA)
        return cv.resize(cv.GaussianBlur(reduced, (0, 0), sigma/k), (w, h), interpolation=cv.INTER_LINEAR)
    return cv.GaussianBlur(im, (0, 0), sigma)


class Glass:
    def __init__(self, w):
        self.w, self.h = w, 9*w//16
        self.s = w/1920
        self.size = self.w, self.h
        self.rng = np.random.default_rng(192809)
        self.x = (np.arange(w, dtype='f')[None, :] + .5) / self.s - 960
        self.y = (np.arange(self.h, dtype='f')[:, None] + .5) / self.s
        self.arc = 519 + .000157 * self.x**2
        self.d = self.y - self.arc
        self.vignette = 1 - .18*(self.x/1000)**2 - .09*((self.y-540)/540)**2
        self.fibre = self.fbm(91, 6, .79)
        self.silver = self.noise(1.5)
        self.paper = self.fibre*4 + self.noise(8, 1.75)*2 + self.silver*7
        self.pools = self.fbm(52, 6, .67)
        self.grain = self.rng.normal(0, 3.3, (self.h, self.w)).astype('int16')

    def noise(self, sx, sy=None, line=False):
        w = max(3, round(1920/sx))
        h = 1 if line else max(3, round(1080/(sy or sx)))
        r = self.rng.standard_normal((min(h, self.h), min(w, self.w)), dtype='f')
        return cv.resize(r, (self.w, 1 if line else self.h), interpolation=cv.INTER_CUBIC)

    def fbm(self, scale, octaves=6, rough=.65, ratio=1, line=False):
        z = 0
        for k in range(octaves):
            z = z + rough**k * self.noise(scale, scale/ratio, line)
            scale /= 2
        return z

    def lens(self, im, distance, radius=12):
        far = soft(im, radius*self.s)
        return mix(im, far, smooth(np.abs(distance)))

    def develop(self, im, glow=.12):
        # Halation is local to the exposed silver, not a uniform orange tint.
        im = byte(im * self.vignette[..., None])
        high = cv.subtract(im, (158, 158, 158, 0))
        return cv.addWeighted(im, 1, soft(high, 13*self.s), glow, 0)

    def print_photo(self, im, paper, ink, pitch=6, wear=.13):
        mid = luma(im)
        mid += .6*(mid - soft(mid, 4*self.s))
        x = self.x + self.fibre*.55
        y = self.y + self.pools*.61
        halftone = np.sin((x*.89+y*.45)*6.28/pitch)*np.sin((x*.45-y*.89)*6.28/pitch)
        screen = smooth(.5 + (mid - .51 + .36*halftone + self.silver*wear)*4.9)
        return mix(ink, paper, .75*screen + .25*mid) + self.paper[..., None]*.95

    def light(self, u, v, colour):
        return wash(bell(u)*bell(v), colour)

    def craquelure(self, scale):
        # Deform a brittle network of unequal glaze cells before the second firing.
        mask = np.ones((self.h, self.w), 'uint8')
        n = int(1920*1080/scale**2)
        mask[self.rng.integers(0, self.h, n), self.rng.integers(0, self.w, n)] = 0
        _, labels = cv.distanceTransformWithLabels(mask, cv.DIST_L2, 5, labelType=cv.DIST_LABEL_PIXEL)
        seams = cv.morphologyEx(labels.astype('f'), cv.MORPH_GRADIENT, np.ones((2, 2), 'uint8'))
        return sample((seams>0).astype('f'), (self.x+960+self.fibre*3.8)*self.s,
                      (self.y+self.pools*2.9)*self.s)

    def frame_grain(self, im, frame):
        grain = np.roll(self.grain, (frame*229, frame*379), axis=(0, 1))
        return cv.add(im, cv.merge([grain]*3), dtype=cv.CV_8U)
