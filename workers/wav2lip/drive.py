"""Local studio Wav2Lip GAN worker. No downloads or trial scratch inputs."""
import argparse
import json
from pathlib import Path
import runpy
import subprocess
import tempfile

import cv2
import numpy as np
import onnxruntime as ort

HERE = Path(__file__).resolve().parent
lip = runpy.run_path(str(HERE / 'lip_frames.py'))
weights = runpy.run_path(str(HERE / 'weights.py'))
MODEL = 'wav2lip_gan_96'


def drive(video, audio, output, count, delay):
    model = weights['verify'](MODEL, weights['model_path'](MODEL))
    cv2.setNumThreads(1)
    cap = cv2.VideoCapture(str(video))
    try:
        if not cap.isOpened() or abs(cap.get(cv2.CAP_PROP_FPS) - 25) > .01:
            raise ValueError('Expected a 25 fps action source')
        width, height = (int(cap.get(k)) for k in (cv2.CAP_PROP_FRAME_WIDTH, cv2.CAP_PROP_FRAME_HEIGHT))
        period = min(count, int(cap.get(cv2.CAP_PROP_FRAME_COUNT)))
        if period < 1:
            raise ValueError('Empty action source')
        with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
            work = Path(tmp)
            scan, landmarks = work / 'scan', work / 'frames.json'
            subprocess.run(['swiftc', '-O', '-suppress-warnings', str(HERE/'landmarks.swift'), '-o', str(scan)], check=True)
            subprocess.run([str(scan), str(video), '0', str(landmarks), str(period)], check=True)
            warps, centers = lip['align'](json.loads(landmarks.read_text()))
            mel = lip['upstream_mel'](audio, count, delay)
            options = ort.SessionOptions()
            options.intra_op_num_threads = 4
            options.inter_op_num_threads = 1
            session = ort.InferenceSession(str(model), sess_options=options, providers=['CPUExecutionProvider'])
            session.disable_fallback()
            raw = work / 'raw.mp4'
            cmd = ['ffmpeg', '-nostdin', '-loglevel', 'error', '-f', 'rawvideo', '-pix_fmt', 'bgr24',
                   '-s', f'{width}x{height}', '-framerate', '25', '-i', 'pipe:0', '-an', '-c:v', 'libx264',
                   '-threads', '3', '-preset', 'fast', '-crf', '14', '-pix_fmt', 'yuv420p', str(raw)]
            # Loop only a short source plate. The speech clock never restarts.
            with subprocess.Popen(cmd, stdin=subprocess.PIPE) as encoder:
                for i in range(count):
                    j = i % period
                    if i and not j:
                        cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                    ok, frame = cap.read()
                    if not ok:
                        raise ValueError(f'Cannot decode frame {j}')
                    warp = warps[j, 0]
                    crop = cv2.warpAffine(frame, warp, (96, 96), flags=cv2.INTER_AREA, borderMode=cv2.BORDER_REPLICATE)
                    masked = crop.copy()
                    masked[48:] = 0
                    face = np.concatenate((masked, crop), axis=2).transpose(2, 0, 1)
                    inputs = {'source': mel[i:i+1], 'target': np.ascontiguousarray(face[None], dtype=np.float32) / 255}
                    pred = session.run(None, inputs)[0][0].transpose(1, 2, 0)
                    if not np.isfinite(pred).all():
                        raise ValueError('Invalid model output')
                    pixels = np.rint(255 * np.clip(pred, 0, 1)).astype(np.uint8)
                    lip['composite_patch'](frame, pixels, warp, centers[j])
                    encoder.stdin.write(frame.tobytes())
            if encoder.returncode:
                raise RuntimeError('Cannot encode mouth-synced video')
            raw.replace(output)
    finally:
        cap.release()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('video', type=Path)
    parser.add_argument('audio', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('frames', type=int)
    parser.add_argument('delay', type=int, choices=range(6))
    args = parser.parse_args()
    drive(args.video, args.audio, args.output, args.frames, args.delay)
