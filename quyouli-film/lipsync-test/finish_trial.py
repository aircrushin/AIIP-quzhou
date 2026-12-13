"""Render the local trial from saved model predictions, then compare decoded MP4s.

Only a fixed feather around the mouth is composited. No voice-dependent warping,
gating of silence, replacement of problem frames, or interpolation between takes.
"""
from pathlib import Path
from time import perf_counter
import hashlib
import json
import runpy
import subprocess
import sys

import cv2
import numpy as np
import soundfile as sf
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
t = runpy.run_path(str(HERE/'trial.py'))
WORK, OUT, N = t['WORK'], t['OUT'], t['N']
with np.load(WORK/'inputs.npz', allow_pickle=False) as data:
    centers, warps = data['centers'], data['warps']
EXPERIMENTS = ['wav', 'ed', 'wav-native', 'wav-native-d2']
FILENAMES = {'original':'original', 'wav':'wav2lip-gan', 'ed':'edtalk',
             'wav-native':'wav2lip-mel', 'wav-native-d2':'wav2lip-mel-80ms'}


def path(key):
    return OUT / (FILENAMES[key]+'.mp4')


def composite(key):
    pred = np.load(WORK/(key+'.npy'), allow_pickle=False)
    assert len(pred)==N and pred.dtype==np.uint8
    control = np.empty((N, 112, 152, 3), dtype=np.uint8)
    for j, frame in enumerate(t['frames']()):
        control[j] = t['lip']['composite_patch'](frame, pred[j], warps[j,int(key=='ed')], centers[j])
        yield frame
    np.save(WORK/(key+'-before-codec.npy'),control,allow_pickle=False)


def render():
    times = {}
    for key in EXPERIMENTS:
        start = perf_counter()
        t['encode'](path(key), composite(key))
        times[key] = perf_counter()-start
        print(key, 'composite + encode s:',round(times[key],3),path(key).stat().st_size,'bytes',flush=True)
    (WORK/'encoding.json').write_text(json.dumps(times,indent=2))


def decoded(keys):
    videos = [cv2.VideoCapture(str(path(k))) for k in keys]
    try:
        assert all(v.isOpened() and v.get(cv2.CAP_PROP_FPS)==25 for v in videos)
        for i in range(N):
            row = [v.read()[1] for v in videos]
            assert all(x is not None and x.shape==(1024,768,3) for x in row)
            yield i,row
        assert not any(v.read()[0] for v in videos)
    finally:
        for v in videos:
            v.release()


def inspect_samples():
    rows, detail = [], []
    as_opened, as_closed = [], []
    keys = list(FILENAMES)
    for i, imgs in decoded(keys):
        if i in (0,13,32,45,46,47,53,55,60,74):
            rows.append(np.hstack([im[190:474,245:507] for im in imgs]))
        cx,cy,w = centers[i]
        patches = [cv2.getRectSubPix(im, (122,64), (cx,cy+2)) for im in imgs]
        row = np.hstack(patches)
        cv2.putText(row, str(i), (2,15),cv2.FONT_HERSHEY_SIMPLEX,.47,(255,255,255),1,cv2.LINE_AA)
        detail.append(row)
        if i in [10,11,12,13,14,15,16,17,18,29,30,31,32,34,37,38,39,40,41,42,43,44,45,46,47,48,49,50,51,52,53,54,55,56,57,58,59,60]:
            (as_opened if i<42 else as_closed).append(row)
    for k in range(2):
        cv2.imwrite(str(WORK/f'faces-{k}.jpg'),np.vstack(rows[5*k:5*k+5]),[cv2.IMWRITE_JPEG_QUALITY,96])
    cv2.imwrite(str(WORK/'phonemes.png'),np.hstack([np.vstack(as_opened),np.vstack(as_closed)]))
    for k in range(3):
        cv2.imwrite(str(WORK/f'sequence-{k}.png'),np.vstack(detail[k*25:(k+1)*25]))


if __name__ == '__main__':
    render()
    inspect_samples()
