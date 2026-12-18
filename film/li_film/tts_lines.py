"""Synthesize short spoken lines with the local MeloTTS model (same voice as the film VO).

Usage: python film/li_film/tts_lines.py <out.wav> <speed> <line> [<line> ...]
Each line becomes <out>-1.wav, <out>-2.wav ... with leading/trailing silence trimmed.
"""
import sys
from pathlib import Path

import numpy as np
import sherpa_onnx as sh
import soundfile as sf

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / 'output/li-cut/extended/voice-data'


def build():
    v = sh.OfflineTtsVitsModelConfig(
        model=str(DATA / 'model.onnx'),
        lexicon=str(DATA / 'lexicon.txt'),
        tokens=str(DATA / 'tokens.txt'),
        dict_dir=str(DATA / 'dict'),
        noise_scale=0.52, noise_scale_w=0.53, length_scale=1.0,
    )
    return sh.OfflineTts(sh.OfflineTtsConfig(model=sh.OfflineTtsModelConfig(vits=v, num_threads=3, provider='cpu')))


def take(tts, line, speed):
    w = tts.generate(line, sid=0, speed=speed)
    x = np.array(w.samples, 'f')
    r = w.sample_rate
    i = np.flatnonzero(abs(x) > x.max() * 0.006)
    return x[max(0, i[0] - int(0.030 * r)):i[-1] + int(r * 0.060)], r


if __name__ == '__main__':
    out = Path(sys.argv[1])
    speed = float(sys.argv[2])
    tts = build()
    for k, line in enumerate(sys.argv[3:], 1):
        x, r = take(tts, line, speed)
        sf.write(out.with_name(f'{out.stem}-{k}{out.suffix}'), x, r, subtype='FLOAT')
        print(k, line, round(len(x) / r, 2), 's', flush=True)
