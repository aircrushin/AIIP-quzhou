"""14.40 s (360 frames @ 25 fps) v6 workbench conform — real-time segment re-recorded.

Same creation shots as v5 (A 与小礼创作 -> B 分镜工坊, 0.00 -> 7.20 s). The 实时互动 shot
now uses the Dec 18 take-v6-B live session, which was chosen for natural, restrained
motion (no constant hand gestures):

  7.20 ->  9.50 s: shell idle -> click 开始直播 -> stage connects (connecting blur -> live)
  9.50 -> 13.44 s: live greeting (short wave) dissolves into the calm listening stretch
                   (leaning in, still, hands at rest, an occasional nod)
 13.44 -> 14.40 s: calm closing smile; dissolve into the celadon mist reveal

Source times (take-v6-B, zero dropped frames 30..46 s):
  vt = 6.70 + (t - 7.06)                       # 7.06..8.52  idle shell + connect
  vt = 10.20 + (t - 8.52)                      # 8.52..9.50  stage (her silent listen from ~10 s)
  vt = 33.00 + (t - 9.50)                      # 9.50..13.44 calm listen (33.0..36.94)
  vt = 82.40 + (t - 13.44)                     # 13.44..14.40 calm close (82.4..83.36)
"""
import bisect
import json
import subprocess as sp
import sys
from functools import lru_cache
from pathlib import Path

import cv2 as cv
import numpy as np

from cut import FPS, ROOT, WORK
from finish import GOLD, WHITE, W, Y, bgr, dissolve, ramp, txt, warp, wash

TAKE = WORK / 'live/take-v3-NRQmMc'
VOLC_DIR = WORK / 'live/take-v6-B/volc'
SHELL_PATH = WORK / 'live/v3-volc-shell.png'
ORI_SRC = ROOT / '衢有礼_AI文旅数字人IP/01_60秒路演总宣传片/衢州_一揖入衢州_完整宣传片_东方民乐版/衢州_一揖入衢州_完整宣传片_东方民乐版.mp4'
D = WORK / 'live/v6'
D.mkdir(exist_ok=True, parents=True)

LINES = json.loads((Path(__file__).parent / 'lines_v5.json').read_text())
END = 14.40
TOTAL_FRAMES = 360

LOG = {n: json.loads((TAKE / n / 'log.json').read_text()) for n in 'AB'}
FTS = {n: [f[0] for f in LOG[n]['frames']] for n in 'AB'}
CUR = {}
for n in 'AB':
    m = LOG[n]['mouse']
    CUR[n] = (
        np.array([r[0] for r in m], float),
        np.array([r[1] for r in m], float),
        np.array([r[2] for r in m], float),
        np.array([r[3] for r in m], float),
    )

SHELL = cv.imread(str(SHELL_PATH))
assert SHELL is not None and SHELL.shape == (1080, 1920, 3), SHELL_PATH

_v_files = sorted(f for f in VOLC_DIR.glob('*.json') if f.stem.isdigit())
_v_t0 = json.loads(_v_files[0].read_text())['t']
V_TS = [json.loads(f.read_text())['t'] - _v_t0 for f in _v_files]
V_JPG = [VOLC_DIR / f'{f.stem}.jpg' for f in _v_files]


@lru_cache(12)
def src_ab(n: str, i: int) -> np.ndarray:
    a = cv.imread(str(TAKE / n / LOG[n]['frames'][i][1]))
    assert a is not None and a.shape == (1800, 2720, 3)
    return a


def at_ab(n: str, st: float) -> np.ndarray:
    i = max(0, bisect.bisect_right(FTS[n], st) - 1)
    return src_ab(n, i)


@lru_cache(64)
def src_volc(i: int) -> np.ndarray:
    raw = cv.imread(str(V_JPG[i]))
    assert raw is not None and raw.shape == (1080, 1920, 3)
    comp = SHELL.copy()
    comp[92:1080, 388:1764] = raw[92:1080, 388:1764]
    comp[1008:1080, 1340:1520] = SHELL[1008:1080, 1340:1520]
    return comp


def at_volc(vt: float) -> np.ndarray:
    i = max(0, min(len(V_TS) - 1, bisect.bisect_right(V_TS, vt) - 1))
    return src_volc(i)


@lru_cache(1)
def next_mist() -> np.ndarray:
    raw = sp.check_output([
        'ffmpeg', '-v', 'error', '-ss', '92.00', '-i', str(ORI_SRC),
        '-frames:v', '1', '-f', 'image2pipe', '-vcodec', 'png', '-',
    ])
    im = cv.imdecode(np.frombuffer(raw, np.uint8), 1)
    assert im is not None and im.shape == (1080, 1920, 3)
    return im


def draw_cursor(img: np.ndarray, cx: float, cy: float, alpha: float = 1.0, click_age: float | None = None) -> np.ndarray:
    if alpha <= 0.01:
        return img
    ix, iy = round(cx), round(cy)
    z = img.copy()
    if click_age is not None and 0.0 <= click_age < 0.30:
        cv.circle(z, (ix, iy), round(10 + 82 * click_age), bgr(GOLD), 3, cv.LINE_AA)
    s = np.int32([[0, 0], [1, 30], [9, 23], [15, 36], [21, 33], [15, 21], [27, 20]]) + [ix, iy]
    cv.polylines(z, [s], True, (16, 16, 16), 4, cv.LINE_AA)
    cv.fillPoly(z, [s], bgr(WHITE), cv.LINE_AA)
    return dissolve(img, z, alpha)


def overlay_ab_cursor(img: np.ndarray, st: float, box: np.ndarray, n: str) -> np.ndarray:
    tm, x, y, cl = CUR[n]
    j = bisect.bisect_right(tm, st) - 1
    if j < 0 or st - tm[j] >= 0.75:
        return img
    k = W / box[2]
    cx = (x[j] - box[0]) * k
    cy = (y[j] - box[1]) * k
    click_age = None
    for c in tm[cl > 0]:
        if 0.0 <= st - c < 0.30:
            click_age = st - c
    alpha = 1.0 - ramp(st - tm[j], 0.45, 0.75)
    return draw_cursor(img, cx, cy, alpha, click_age)


def warp_box(img: np.ndarray, box: np.ndarray, dpr: float = 2.0) -> np.ndarray:
    k = W / box[2]
    return warp(img, k / dpr, -box[0] * k, -box[1] * k)


def lin(t: float, a: float, b: float) -> float:
    return float(np.clip((t - a) / (b - a), 0.0, 1.0))


def lerp_box(b0, b1, u: float) -> np.ndarray:
    return np.array(b0, float) + (np.array(b1, float) - np.array(b0, float)) * float(np.clip(u, 0.0, 1.0))


def render_creation(t: float) -> np.ndarray:
    """Creation module: 0.00 -> 7.20 s (A -> B, same timing as v5)."""
    def shot_a(tt: float) -> np.ndarray:
        if tt < 1.80:
            u = lin(tt, 0.0, 1.80)
            st = 1.35 + (2.60 - 1.35) * u
            box = lerp_box((0, 0, 1280), (0, 0, 1360), u)
        else:
            u = lin(tt, 1.80, 3.70)
            st = float(np.interp(u, [0.0, 0.33, 0.66, 1.0], [5.55, 6.60, 7.80, 8.15]))
            box = lerp_box((236, 180, 1124), (244, 218, 1116), u)
        im = warp_box(at_ab('A', st), box, dpr=2.0)
        return overlay_ab_cursor(im, st, box, 'A')

    def shot_b(tt: float) -> np.ndarray:
        u = lin(tt, 3.48, 7.36)
        st = float(np.interp(u, [0.0, 0.43, 1.0], [1.25, 2.08, 2.75]))
        box = lerp_box((236, 40, 1124), (244, 82, 1116), u)
        im = warp_box(at_ab('B', st), box, dpr=2.0)
        return overlay_ab_cursor(im, st, box, 'B')

    if t < 1.72:
        return shot_a(t)
    if t < 1.88:
        return dissolve(shot_a(1.72), shot_a(1.88), ramp(t, 1.72, 1.88))
    if t < 3.48:
        return shot_a(t)
    if t < 3.72:
        return dissolve(shot_a(t), shot_b(t), ramp(t, 3.48, 3.72))
    return shot_b(t)


def render_volc(t: float) -> np.ndarray:
    """Real-time interaction: 7.20 -> 14.40 s from the new natural take-v6-B session."""
    if t < 8.15:
        # Idle shell (synchronized to the take's own click) + continuous zoom, cursor glides in
        u_cam = lin(t, 7.06, 8.15)
        box = lerp_box((0, 0, 1920), (0, 0, 1872), u_cam)
        im = warp_box(SHELL, box, dpr=1.0)
        u = ramp(t, 7.22, 7.88)
        mx = 980 + (1422 - 980) * u
        my = 600 + (913 - 600) * u - 16 * np.sin(np.pi * u)
        k = W / box[2]
        click_age = (t - 7.92) if t >= 7.92 else None
        alpha = 1.0 - ramp(t, 8.02, 8.15)
        return draw_cursor(im, (mx - box[0]) * k, (my - box[1]) * k, alpha, click_age)

    if t < 8.52:
        # Stage connects: the blurred "connecting" frame dissolves into her live picture
        vt = 6.70 + (t - 7.06)
        box = lerp_box((0, 0, 1872), (0, 0, 1858), lin(t, 8.15, 8.52))
        return warp_box(dissolve(SHELL, at_volc(vt), ramp(t, 8.15, 8.48)), box, dpr=1.0)

    if t < 8.80:
        # Dissolve past the sidebar into the full-bleed LIVE STUDIO stage (x=260)
        vt = 10.20 + (t - 8.52)
        live = at_volc(vt)
        a = warp_box(live, np.array((0, 0, 1858), float), dpr=1.0)
        b = warp_box(live, np.array((260, 62, 1656), float), dpr=1.0)
        return dissolve(a, b, ramp(t, 8.52, 8.80))

    if t < 9.50:
        # Stage settles; her silent listen start from ~10.2 s
        vt = 10.20 + (t - 8.52)
        box = lerp_box((260, 62, 1656), (388, 98, 1376), ramp(t, 8.80, 9.50) * 0.5 + lin(t, 8.80, 9.50) * 0.5)
        return warp_box(at_volc(vt), box, dpr=1.0)

    # 9.50 -> 13.44 s: calm listening stretch, continuous slow pull-back
    if t < 13.44:
        vt = 33.00 + (t - 9.50)
        box = lerp_box((388, 98, 1376), (275, 65, 1626), ramp(t, 9.50, 13.44) * 0.5 + lin(t, 9.50, 13.44) * 0.5)
        return warp_box(at_volc(vt), box, dpr=1.0)

    # 13.44 -> 14.40 s: calm closing smile (hands down), settling
    vt = 82.40 + (t - 13.44)
    box = lerp_box((275, 65, 1626), (292, 74, 1596), lin(t, 13.44, 14.40))
    return warp_box(at_volc(vt), box, dpr=1.0)


def frame(n: int) -> np.ndarray:
    t = n / FPS
    if t < 7.06:
        a = render_creation(t)
    elif t < 7.34:
        a = dissolve(render_creation(t), render_volc(t), ramp(t, 7.06, 7.34))
    else:
        a = render_volc(t)

    a[840:] = wash(a[840:], '#03181b', ramp(Y[840:], 840, 1020) * 0.86)
    for on, off, w in LINES:
        if on <= t <= off:
            op = min(ramp(t, on, on + 0.08), ramp(t, off, off - 0.09))
            txt(a, w.rstrip('。，'), 960, 976, 'sans', 48, 3, WHITE, op, shade=True)

    # Seamless outgoing dissolve into the celadon mist reveal (frame 2300 = 92.00 s)
    if t > 13.94:
        a = dissolve(a, next_mist(), ramp(t, 13.94, 14.39))
    return a


OPTS = (
    '-color_primaries bt709 -colorspace bt709 -color_trc bt709 -color_range tv '
    '-c:v libx264 -threads 4 -video_track_timescale 12800 -an'
).split()


def render():
    out = D / 'screen.mp4'
    if out.exists():
        out.unlink()
    p = sp.Popen([
        'ffmpeg', '-v', 'error', '-n',
        '-f', 'rawvideo', '-s', '1920x1080', '-pixel_format', 'bgr24', '-framerate', '25', '-i', 'pipe:0',
        '-vf', 'scale=iw:ih:in_range=pc:out_range=tv:out_color_matrix=bt709:flags=bicubic+accurate_rnd,format=yuv420p,setsar=1',
        *OPTS, '-profile:v', 'high', '-level:v', '4.1', '-g', '50', '-crf', '13', '-maxrate', '24M', '-bufsize', '36M',
        str(out),
    ], stdin=sp.PIPE)
    try:
        for k in range(TOTAL_FRAMES):
            p.stdin.write(np.ascontiguousarray(frame(k)).tobytes())
    finally:
        p.stdin.close()
    assert p.wait() == 0
    print('Rendered', out, flush=True)


def preview():
    times = [0.2, 1.1, 2.2, 3.2, 4.0, 5.2, 6.4, 7.6, 8.3, 9.2, 9.6, 10.6, 11.6, 12.6, 13.2, 13.8, 14.1, 14.3]
    ims = []
    for t in times:
        a = cv.resize(frame(round(t * FPS)), (480, 270), interpolation=cv.INTER_AREA)
        cv.putText(a, f'{t:.2f}s', (10, 258), 0, 0.55, (120, 240, 255), 1)
        ims.append(a)
    grid = np.vstack([np.hstack(ims[k:k + 6]) for k in range(0, len(ims), 6)])
    out = D / 'preview.jpg'
    cv.imwrite(str(out), grid)
    print('Saved preview', out, flush=True)


if __name__ == '__main__':
    preview() if 'preview' in sys.argv else render()
