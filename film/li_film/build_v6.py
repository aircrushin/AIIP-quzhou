"""Assemble the 94.40 s (2360 frames @ 25 fps) natural-paced v6 edition.

Segments (all original segments kept at exact 1.00x with zero atempo / frame resampling):
  1. head:  0.00 -> 66.40 s (1.00x untouched ORI 0.00..66.40, full 20 s intro + 46.4 s body) = 1660 frames
  2. work: 66.40 -> 80.80 s (native 25 fps v6 screen.mp4, 14.40 s, re-recorded 实时互动)                           =  360 frames
  3. tail: 80.80 -> 94.40 s (1.00x untouched ORI 92.00..105.60)                              =  340 frames
  Total: 94.400 s (2360 frames), 1920x1080, 25 fps, H.264 High 4.1, AAC 256k 48 kHz.
"""
import json
import subprocess as sp
import sys
from pathlib import Path

import numpy as np
import soundfile as sf

sys.path.insert(0, str(Path(__file__).parent))
from cut_v6 import D, ORI_SRC

SR = 44100
HEAD_S = 66.40
WORK_S = 14.40
TAIL_S = 13.60
OFFSET = 0.64


def ff(*args):
    sp.run(['ffmpeg', '-nostdin', '-v', 'error', '-xerror', '-y', *map(str, args)], check=True)


def fit_len(x: np.ndarray, n: int) -> np.ndarray:
    if len(x) == n:
        return x
    if len(x) > n:
        return x[:n].copy()
    return np.pad(x, ((0, n - len(x)), (0, 0)))


def build_audio() -> Path:
    head_w = D / 'a_head.wav'
    tail_w = D / 'a_tail.wav'
    ff('-i', ORI_SRC, '-map', '0:a:0', '-af', f'atrim=0:{HEAD_S:.3f},asetpts=PTS-STARTPTS', '-ar', SR, '-ac', 2, '-c:a', 'pcm_f32le', head_w)
    ff('-i', ORI_SRC, '-map', '0:a:0', '-af', 'atrim=92.00:105.60,asetpts=PTS-STARTPTS', '-ar', SR, '-ac', 2, '-c:a', 'pcm_f32le', tail_w)

    n_head = round(HEAD_S * SR)
    n_work = round(WORK_S * SR)
    n_tail = round(TAIL_S * SR)
    n_off = round(OFFSET * SR)

    a_head = fit_len(sf.read(head_w, dtype='float32', always_2d=True)[0], n_head)
    a_tail = fit_len(sf.read(tail_w, dtype='float32', always_2d=True)[0], n_tail)
    block, sr_b = sf.read(D / 'work-block.wav', dtype='float32', always_2d=True)
    assert sr_b == SR

    out = np.zeros((n_head + n_work + n_tail, 2), dtype='float32')
    p_work = n_head
    p_tail = p_work + n_work

    out[:p_work] = a_head
    out[p_work:p_tail] = block[n_off:n_off + n_work]
    out[p_tail:] = a_tail

    # Equal-power crossfade: head -> work (0.20 s right before p_work so last dialogue stays intact)
    f1 = round(0.20 * SR)
    th1 = np.linspace(0, np.pi / 2, f1, dtype='float32')[:, None]
    out[p_work - f1:p_work] = a_head[-f1:] * np.cos(th1) + block[n_off - f1:n_off] * np.sin(th1)

    # Equal-power crossfade: work -> tail (0.24 s right after p_tail into pure mist music)
    f2 = round(0.24 * SR)
    th2 = np.linspace(0, np.pi / 2, f2, dtype='float32')[:, None]
    out[p_tail:p_tail + f2] = block[n_off + n_work:n_off + n_work + f2] * np.cos(th2) + a_tail[:f2] * np.sin(th2)

    peak = float(np.max(np.abs(out)))
    assert peak < 0.99, f'clipping: {peak}'
    audio_wav = D / 'master_v5.wav'
    sf.write(str(audio_wav), out, SR, subtype='FLOAT')
    print(f'Audio built: {len(out)/SR:.3f} s, peak={20*np.log10(peak):.2f} dBFS', flush=True)
    return audio_wav


def build():
    screen = D / 'screen.mp4'
    assert screen.exists(), screen
    audio_wav = build_audio()
    out_mp4 = D / 'out_v6.mp4'

    fc = (
        "[0:v]trim=start_frame=0:end_frame=1660,setpts=PTS-STARTPTS,setsar=1[v0];"
        "[1:v]trim=start_frame=0:end_frame=360,setpts=PTS-STARTPTS,setsar=1[v1];"
        "[0:v]trim=start_frame=2300:end_frame=2640,setpts=PTS-STARTPTS,setsar=1[v2];"
        "[v0][v1][v2]concat=n=3:v=1:a=0[vout]"
    )
    ff(
        '-i', ORI_SRC, '-i', screen, '-i', audio_wav,
        '-filter_complex', fc,
        '-map', '[vout]', '-map', '2:a:0',
        '-c:v', 'libx264', '-profile:v', 'high', '-level:v', '4.1',
        '-preset', 'medium', '-crf', '14', '-maxrate', '24M', '-bufsize', '36M',
        '-pix_fmt', 'yuv420p', '-r', '25', '-g', '50', '-video_track_timescale', '12800',
        '-color_primaries', 'bt709', '-colorspace', 'bt709', '-color_trc', 'bt709', '-color_range', 'tv',
        '-c:a', 'aac', '-b:a', '256k', '-ar', '48000', '-ac', '2',
        '-movflags', '+faststart', '-map_metadata', '-1',
        '-metadata', 'title=衢州 · 一揖入衢州｜创作与直播版',
        out_mp4,
    )
    p = json.loads(sp.check_output([
        'ffprobe', '-v', 'error', '-show_entries', 'format=duration,size',
        '-show_entries', 'stream=codec_type,nb_frames,duration,r_frame_rate,width,height,profile,level,color_space',
        '-of', 'json', str(out_mp4),
    ]))
    print('OUT:', out_mp4, flush=True)
    print('PROBE:', json.dumps(p, ensure_ascii=False), flush=True)


if __name__ == '__main__':
    build()
