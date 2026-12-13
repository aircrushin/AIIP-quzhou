"""Three-second local QuYouli A/B test. Run with python3 -IB .../trial.py prepare.

Only the trusted sibling weights.py contains download logic. No project studio imports.
The crop conventions, audio filterbank and default strength follow the FaceFusion
lip_syncer processor, using local Vision landmarks and an isolated dry voice stem.
"""
from pathlib import Path
from time import perf_counter
import argparse
import json
import os
import platform
import resource
import runpy
import subprocess
import sys

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
WORK = HERE / 'scratch'
OUT = HERE / 'results'
FILM = HERE.parent
VIDEO = FILM.parent / 'assets/avatar/actions/action_idle_25fps.mp4'
LINE = FILM / 'package/02_音轨/逐句试配/10_小礼.wav'
SOUND = WORK / 'line.wav'
MODELS = {'wav': 'wav2lip_gan_96', 'ed': 'edtalk_256'}
N, START, FPS = 75, 20, 25
cv2.setNumThreads(1)


def frames():
    video = cv2.VideoCapture(str(VIDEO))
    try:
        assert video.isOpened() and video.get(cv2.CAP_PROP_FPS) == FPS
        for j in range(START + N):
            ok, a = video.read()
            assert ok and a.shape == (1024, 768, 3)
            if j >= START:
                yield a
    finally:
        video.release()


def encode(dest, seq, shape=(768, 1024), audio=SOUND, n=N):
    tmp = WORK / (dest.stem + '.partial.mp4')
    cmd = ['ffmpeg', '-nostdin', '-loglevel', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'bgr24',
           '-s', '%dx%d' % shape, '-framerate', str(FPS), '-i', 'pipe:0', '-i', str(audio),
           '-map', '0:v:0', '-map', '1:a:0', '-c:v', 'libx264', '-preset', 'fast', '-threads', '3',
           '-crf', '14', '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-b:a', '160k', '-ar', '48000',
           '-movflags', '+faststart', str(tmp)]
    count = 0
    with subprocess.Popen(cmd, stdin=subprocess.PIPE) as proc:
        try:
            for a in seq:
                assert a.dtype == np.uint8 and a.shape == (shape[1], shape[0], 3)
                proc.stdin.write(a.tobytes())
                count += 1
        finally:
            proc.stdin.close()
    assert count == n and proc.returncode == 0, (count, proc.returncode)
    tmp.replace(dest)


def features():
    import soundfile as sf
    from scipy import signal
    x, sr = sf.read(LINE, dtype='int16')
    assert sr == 48000 and x.shape == (101760,)
    pcm = np.pad(x, 21120)
    assert len(pcm) == N * sr // FPS
    sf.write(SOUND, pcm, sr, subtype='PCM_16')
    assert np.array_equal(sf.read(SOUND, dtype='int16')[0][21120:-21120], x)
    y = signal.resample(pcm.astype(np.float64), len(pcm)//3)
    y = signal.lfilter([1., -.97], [1.], y / np.abs(y).max())
    # The 16-bin window looks forward. Extend the final silence instead of
    # dropping the final five frames, or reusing a window containing speech.
    stft = np.abs(signal.stft(np.pad(y, (0, 3200)), fs=16000, nperseg=800, noverlap=600, nfft=800)[2])
    mel = 2595 * np.log10(1 + np.array([55., 7600.])/700)
    hz = 700 * (10 ** (np.linspace(*mel, 82)/2595) - 1)
    edges = np.floor(801 * hz / 16000).astype(int)
    bank = np.zeros((80, 401))
    for i, (l, r) in enumerate(zip(edges, edges[1:])):
        if i == 80:
            break
        bank[i, l:r] = signal.windows.triang(r-l)
    s = np.clip(1.6*np.log10(np.maximum(bank @ stft, 1.e-5)) + 3.2, -4, 4)
    a = np.stack([s[:, j:j+16] for j in (np.arange(N) * 80 // FPS)])[:, None].astype(np.float32)
    assert a.shape == (N, 1, 80, 16) and np.isfinite(a).all()
    print('Audio input:', a.shape, 'range:', a.min(), a.max(), 'PCM samples:', len(pcm))
    return a


def similarity(p):
    target = 512 * np.array([[.37691676,.46864664], [.62285697,.46912813], [.50123859,.61331904],
                            [.39308822,.725411], [.61150205,.72490465]])
    # Fit scale, roll and translation only. No deformation of the lips.
    a = np.zeros((10, 4))
    a[::2, 0], a[::2, 1], a[::2, 2] = p[:, 0], -p[:, 1], 1
    a[1::2, 0], a[1::2, 1], a[1::2, 3] = p[:, 1], p[:, 0], 1
    u,v,x,y = np.linalg.lstsq(a, target.ravel(), rcond=None)[0]
    return np.array([[u, -v, x], [v, u, y]])


def align():
    from scipy.ndimage import gaussian_filter1d
    rows = json.loads((WORK/'idle.json').read_text())
    assert len(rows) == N and all(len(r) == 1 for r in rows)
    marks = {k: gaussian_filter1d(np.array([r[0][k] for r in rows]), .95, axis=0) for k in rows[0][0]}
    warps, centers = [], []
    for j in range(N):
        p = {k:a[j] for k,a in marks.items()}
        lips = p['outer']
        c = (lips.min(0) + lips.max(0))/2
        width = np.ptp(lips[:, 0])
        left, right = sorted([p['left'].mean(0), p['right'].mean(0)], key=lambda pt: pt[0])
        points = np.array([left, right, p['crest'][3], lips[lips[:,0].argmin()], lips[lips[:,0].argmax()]])
        m = similarity(points)
        cloud = np.vstack([p[k] for k in ['jaw', 'brow1', 'brow2', 'outer', 'nose']])
        aligned = cloud @ m[:,:2].T + m[:,2]
        x1,y1 = aligned.min(0)
        x2,y2 = aligned.max(0)
        box = np.array([[96/(x2-x1),0,-96*x1/(x2-x1)], [0,96/(y2-y1),-96*y1/(y2-y1)]])
        warps.append([box @ np.vstack((m,[0,0,1])), m/2])
        centers.append([*c, width])
    return np.array(warps), np.array(centers)


def prepare():
    WORK.mkdir(exist_ok=True)
    OUT.mkdir(exist_ok=True)
    if not (WORK/'landmarks').exists():
        subprocess.run(['swiftc','-O','-suppress-warnings',str(HERE/'landmarks.swift'),'-o',str(WORK/'landmarks')], check=True)
    subprocess.run([str(WORK/'landmarks'), str(VIDEO), str(START), str(WORK/'idle.json')], check=True)
    audio = features()
    warps, centers = align()
    w, e = [], []

    def original():
        for j,frame in enumerate(frames()):
            w.append(cv2.warpAffine(frame, warps[j,0], (96,96), flags=cv2.INTER_AREA, borderMode=cv2.BORDER_REPLICATE))
            ffhq = cv2.warpAffine(frame, warps[j,1]*2, (512,512), borderMode=cv2.BORDER_REPLICATE)
            e.append(cv2.resize(ffhq, (256,256), interpolation=cv2.INTER_AREA))
            yield frame
    encode(OUT/'original.mp4', original())
    np.savez(WORK/'inputs.npz', wav=w, ed=e, audio=audio, warps=warps, centers=centers)
    examples = [0, 15, 31, 46, 58, 74]
    cv2.imwrite(str(WORK/'crops.png'), np.vstack([np.hstack([cv2.resize(w[i], (192,192), interpolation=cv2.INTER_CUBIC) for i in examples]),
                                                np.hstack([cv2.resize(e[i], (192,192), interpolation=cv2.INTER_AREA) for i in examples])]))
    print('Mouth center range xy, width:', centers.min(0), centers.max(0))


def peak_mib():
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return peak / (2**20 if sys.platform == 'darwin' else 1024)


def upstream_mel():
    # Wav2Lip authors' mel conventions, including the unscaled FFT and
    # area-normalized mel filters. Same PCM, frame clock and 16-bin windows.
    import librosa
    import soundfile as sf
    from scipy import signal
    x, sr = sf.read(SOUND, dtype='float32')
    assert sr == 48000 and x.shape == (144000,)
    y = signal.resample_poly(x, 1, 3)
    y = signal.lfilter([1., -.97], [1.], y)
    mag = np.abs(librosa.stft(np.pad(y, (0, 3200)), n_fft=800, hop_length=200, win_length=800))
    bank = librosa.filters.mel(sr=16000, n_fft=800, n_mels=80, fmin=55, fmax=7600, norm='slaney')
    db = 20 * np.log10(np.maximum(bank @ mag, 1.e-5)) - 20
    mel = np.clip(8 * (db+100)/100-4, -4, 4)
    return np.stack([mel[:,j:j+16] for j in np.arange(N)*80//FPS])[:,None].astype(np.float32)


def infer(key, strength=.5, upstream=False, delay=0):
    import onnxruntime as ort
    meta = runpy.run_path(str(HERE/'weights.py'))
    name = MODELS[key]
    path = meta['verify'](name, meta['model_path'](name))
    with np.load(WORK/'inputs.npz', allow_pickle=False) as data:
        frames_in, mel = data[key], data['audio']
    if upstream:
        if key != 'wav':
            raise ValueError('Only Wav2Lip supports this audio comparison')
        mel = upstream_mel()
        assert mel.shape == (N, 1, 80, 16) and np.isfinite(mel).all()
    if delay:
        if not 0 < delay <= 5:
            raise ValueError('Use 1–5 frames of delay')
        # Delay the model's conditioning only. Never move the plate or PCM.
        mel = mel[np.maximum(np.arange(N) - delay, 0)]
    full_start = perf_counter()
    opts = ort.SessionOptions()
    opts.intra_op_num_threads = 4
    opts.inter_op_num_threads = 1
    opts.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
    session = ort.InferenceSession(str(path), sess_options=opts, providers=['CPUExecutionProvider'])
    session.disable_fallback()
    load = perf_counter()-full_start
    ins = {x.name:x.shape for x in session.get_inputs()}
    print('ORT', ort.__version__, session.get_providers(), 'inputs', [(x.name,x.shape,x.type) for x in session.get_inputs()],
          'outputs', [(x.name,x.shape,x.type) for x in session.get_outputs()], 'load_s', round(load,3), flush=True)
    assert session.get_providers() == ['CPUExecutionProvider']
    assert set(ins) == ({'target','source'} if key == 'wav' else {'target','source','weight'})
    assert all(x.type == 'tensor(float)' for x in session.get_inputs())

    def feed(img, audio):
        if key == 'wav':
            upper = img.copy()
            upper[img.shape[0]//2:] = 0
            face = np.concatenate((upper, img), axis=2)
            inputs = {'source': audio * (2 * strength)}
        else:
            face = img[:,:,::-1]
            inputs = {'source': audio, 'weight': np.full((1,) * len(ins['weight']), strength, np.float32)}
        inputs['target'] = np.ascontiguousarray(face.transpose(2,0,1)[None], dtype=np.float32) / 255
        return inputs

    def predict(d):
        t = perf_counter()
        im = session.run(None, d)[0][0].transpose(1,2,0)
        duration = perf_counter() - t
        assert im.shape == frames_in.shape[1:] and np.isfinite(im).all()
        if key == 'ed':
            im = im[:,:,::-1]
        return np.rint(255 * np.clip(im, 0., 1.)).astype(np.uint8), duration

    result = np.empty_like(frames_in)
    times = []
    for j in range(N):
        result[j], dt = predict(feed(frames_in[j],mel[j:j+1]))
        times.append(dt)
        if j in (0, 24, 49, 74):
            print(name, j+1, 'frames', round(sum(times),3), 's ONNX; process peak', round(peak_mib(),1), 'MiB', flush=True)
    wall = perf_counter() - full_start
    stat = {'model':name, 'strength':strength, 'ort':ort.__version__, 'os':platform.platform(),
            'provider': session.get_providers(), 'threads':4, 'frames':N, 'load_seconds':load,
            'inference_seconds':sum(times), 'inference_fps':N/sum(times), 'first_seconds':times[0],
            'median_seconds':float(np.median(times)), 'load_and_loop_seconds':wall, 'peak_rss_mib':peak_mib()}
    # Excluded from timed run: hold the face still and vary only the audio.
    quiet,_ = predict(feed(frames_in[53],mel[0:1]))
    active = result[53]
    diff = cv2.absdiff(active,quiet)
    stat['audio_control_delta_255'] = float(diff[len(diff)//2:].mean())
    print(json.dumps(stat,ensure_ascii=False),flush=True)
    stat['mel'] = 'Wav2Lip' if upstream else 'FaceFusion'
    tag = key if strength == .5 else f'{key}-{strength:g}'
    if upstream:
        tag += '-native'
    stat['conditioning_delay_frames'] = delay
    if delay:
        tag += f'-d{delay}'
    np.save(WORK/(tag+'.npy'),result,allow_pickle=False)
    (WORK/(tag+'-stats.json')).write_text(json.dumps(stat, indent=2))
    indices = [0,13,17,24,32,41,45,46,47,48,49,53,55,58,62,74]
    def face(x):
        if key == 'ed':
            x = x[95:239,56:200]
        return cv2.resize(x,(184,184),interpolation=cv2.INTER_CUBIC)
    tiles = [face(result[j]) for j in indices] + [face(frames_in[53]),face(quiet),face(active),cv2.convertScaleAbs(face(diff),alpha=4)]
    cv2.imwrite(str(WORK/(tag+'-raw.png')),np.vstack([np.hstack(tiles[j:j+4]) for j in range(0,len(tiles),4)]))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode', choices=['prepare','wav','ed'])
    parser.add_argument('--strength', type=float, default=.5)
    parser.add_argument('--upstream', action='store_true', help='Wav2Lip reference mel settings')
    parser.add_argument('--delay', type=int, default=0, help='Delay model audio features by 0–5 video frames')
    args = parser.parse_args()
    if args.mode == 'prepare':
        prepare()
    else:
        infer(args.mode, args.strength, args.upstream, args.delay)
