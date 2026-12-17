#!/usr/bin/env python3
"""混音：生成旁白（edge_tts）→ 循环国风配乐 → 侧链闪避 → 响度归一化。"""
import asyncio
import subprocess
from pathlib import Path

import edge_tts

ROOT = Path(__file__).resolve().parents[2]
WORK = Path(__file__).resolve().parent / 'work'
VO = WORK / 'vo'
DUR = 30.0
MUSIC = ROOT / 'assets' / 'audio' / 'guofeng_elegant.wav'

# (文件名, 入点秒, 旁白文本)
LINES = [
    ('vo1', 0.5, '她是衢有礼，一个能被认出的衢州数字人。'),
    ('vo2', 3.55, '本地跑，成本几乎为零。单条宣传视频，从几千块，到零元。'),
    ('vo3', 9.55, '一个 Skill 包，在网易帝王蟹里就能调用她。分镜、动作、合规，一次接单。'),
    ('vo4', 18.35, '二十四小时，实时互动直播。她听得见，也答得上。'),
    ('vo5', 27.35, '南孔圣地，衢州有礼。'),
]


async def synth():
    VO.mkdir(parents=True, exist_ok=True)
    for name, _, text in LINES:
        target = VO / f'{name}.mp3'
        if target.exists():
            continue
        await edge_tts.Communicate(text, 'zh-CN-XiaoxiaoNeural', rate='+6%', pitch='-2Hz').save(str(target))
        print('vo', name)


def mix():
    inputs, filters = [], []
    for i, (name, start, _) in enumerate(LINES):
        inputs += ['-i', str(VO / f'{name}.mp3')]
        ms = int(start * 1000)
        filters.append(f'[{i}:a]aresample=48000,adelay={ms}|{ms}[v{i}]')
    n = len(LINES)
    vo = ''.join(f'[v{i}]' for i in range(n)) + f'amix=inputs={n}:normalize=0,apad=whole_dur={DUR}[vo]'
    graph = ';'.join(filters + [
        vo,
        f'[{n}:a]atrim=0:{DUR},afade=t=in:st=0:d=0.8,afade=t=out:st={DUR - 1.4}:d=1.4,volume=0.55[music0]',
        '[vo]asplit=2[vo_mix][vo_sc]',
        '[music0][vo_sc]sidechaincompress=threshold=0.05:ratio=6:attack=20:release=350:makeup=1[music]',
        '[music][vo_mix]amix=inputs=2:normalize=0,loudnorm=I=-16:TP=-1.5:LRA=11,alimiter=limit=0.95[aout]',
    ])
    subprocess.run(['ffmpeg', '-v', 'error', '-y', *inputs, '-stream_loop', '-1', '-i', str(MUSIC),
                    '-filter_complex', graph, '-map', '[aout]', '-t', str(DUR), '-ar', '48000', '-ac', '2',
                    str(WORK / 'mix.wav')], check=True)
    print('mix ok')


if __name__ == '__main__':
    asyncio.run(synth())
    mix()
