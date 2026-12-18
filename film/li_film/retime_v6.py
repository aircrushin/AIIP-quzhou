"""Export a 1.10x speed edition of the 94.40 s 精剪版.

Video: setpts=PTS/1.10 -> fps=25 (1 frame in 11 resampled away, imperceptible at 1.1x).
Audio: atempo=1.10 (pitch preserved).
Subtitles: every cue time divided by 1.10.
Keeps the source untouched; writes a new package folder.
"""
import re
import subprocess as sp
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PKG = ROOT / '衢有礼_AI文旅数字人IP/01_60秒路演总宣传片'
SRC_DIR = PKG / '衢州_一揖入衢州_创作与直播版_精剪版'
SRC = SRC_DIR / '衢州_一揖入衢州_创作与直播版_精剪版.mp4'
SRT = SRC_DIR / '创作与直播版_精剪版_对白与旁白.srt'
OUT_DIR = PKG / '衢州_一揖入衢州_创作与直播版_精剪版_1.1倍速'
OUT = OUT_DIR / '衢州_一揖入衢州_创作与直播版_精剪版_1.1倍速.mp4'
SPEED = 1.10


def ff(*args):
    sp.run(['ffmpeg', '-nostdin', '-v', 'error', '-xerror', '-y', *map(str, args)], check=True)


def export():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    ff(
        '-i', SRC,
        '-vf', f'setpts=PTS/{SPEED},fps=25,setsar=1,format=yuv420p',
        '-af', f'atempo={SPEED}',
        '-c:v', 'libx264', '-profile:v', 'high', '-level:v', '4.1',
        '-preset', 'medium', '-crf', '14', '-maxrate', '24M', '-bufsize', '36M',
        '-pix_fmt', 'yuv420p', '-r', '25', '-g', '50', '-video_track_timescale', '12800',
        '-color_primaries', 'bt709', '-colorspace', 'bt709', '-color_trc', 'bt709', '-color_range', 'tv',
        '-c:a', 'aac', '-b:a', '256k', '-ar', '48000', '-ac', '2',
        '-movflags', '+faststart', '-map_metadata', '-1',
        '-metadata', 'title=衢州 · 一揖入衢州｜创作与直播版（1.1 倍速）',
        OUT,
    )
    print('OUT:', OUT, flush=True)


def tc(x: float) -> str:
    ms = int(round(x * 1000))
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f'{h:02d}:{m:02d}:{s:02d},{ms:03d}'


def retime_srt():
    text = SRT.read_text(encoding='utf-8-sig')
    blocks = re.split(r'\n\s*\n', text.strip())
    out = []
    for b in blocks:
        lines = b.splitlines()
        idx, times, body = lines[0], lines[1], lines[2:]
        a, z = re.match(r'(\S+) --> (\S+)', times).groups()
        parse = lambda t: (lambda h, m, s, ms: int(h) * 3600 + int(m) * 60 + int(s) + int(ms) / 1000)(
            *re.split(r'[:,]', t))
        out.append(f'{idx}\n{tc(parse(a) / SPEED)} --> {tc(parse(z) / SPEED)}\n' + '\n'.join(body))
    dst = OUT_DIR / '创作与直播版_精剪版_1.1倍速_对白与旁白.srt'
    dst.write_text('\n\n'.join(out) + '\n', encoding='utf-8')
    print('SRT:', dst, flush=True)


if __name__ == '__main__':
    if 'srt' in sys.argv:
        retime_srt()
    else:
        export()
        retime_srt()
