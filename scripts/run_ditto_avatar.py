from __future__ import annotations

import argparse
import json
import math
import os
import random
import subprocess
import sys
from pathlib import Path

import librosa
import numpy as np
import torch


def seed_everything(seed: int) -> None:
    os.environ["PYTHONHASHSEED"] = str(seed)
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed(seed)
        torch.cuda.manual_seed_all(seed)


def parse_emo(raw: str) -> int | list[int]:
    text = raw.strip()
    if text.startswith("["):
        val = json.loads(text)
        if isinstance(val, list) and val:
            return [int(x) for x in val]
    if "," in text:
        return [int(x.strip()) for x in text.split(",") if x.strip()]
    return int(text)


def main() -> int:
    parser = argparse.ArgumentParser(description="Run Ditto TalkingHead PyTorch inference for Quzhou IP")
    parser.add_argument("--repo-dir", required=True, help="Path to third_party/ditto-talkinghead")
    parser.add_argument("--data-root", required=True, help="Path to checkpoints/ditto_pytorch")
    parser.add_argument("--cfg-pkl", required=True, help="Path to v0.4_hubert_cfg_pytorch.pkl")
    parser.add_argument("--audio-path", required=True, help="Input WAV audio path")
    parser.add_argument("--source-path", required=True, help="Input portrait image or action video path")
    parser.add_argument("--output-path", required=True, help="Output MP4 path")
    parser.add_argument("--emo", default="[3,4]", help="Emotion id or list, e.g. 4 or [3,4]")
    parser.add_argument("--sampling-timesteps", type=int, default=50, help="Diffusion sampling steps")
    parser.add_argument("--drive-eye", default="auto", choices=["auto", "true", "false"])
    parser.add_argument("--use-d-keys", default="", help="Optional JSON list or dict for MotionStitch use_d_keys")
    parser.add_argument("--fade-in", type=int, default=8, help="Fade-in frames (-1 to disable)")
    parser.add_argument("--fade-out", type=int, default=8, help="Fade-out frames (-1 to disable)")
    parser.add_argument("--max-size", type=int, default=1280, help="Max input dimension")
    parser.add_argument("--template-n-frames", type=int, default=-1, help="Optional max frames to register in video mode")
    parser.add_argument("--seed", type=int, default=1024, help="Random seed")
    args = parser.parse_args()

    repo_dir = Path(args.repo_dir).resolve()
    if str(repo_dir) not in sys.path:
        sys.path.insert(0, str(repo_dir))

    from stream_pipeline_offline import StreamSDK

    seed_everything(args.seed)

    output_path = Path(args.output_path).resolve()
    output_path.parent.mkdir(parents=True, exist_ok=True)

    sdk = StreamSDK(str(Path(args.cfg_pkl).resolve()), str(Path(args.data_root).resolve()))

    setup_kwargs: dict[str, object] = {
        "max_size": int(args.max_size),
        "emo": parse_emo(args.emo),
        "sampling_timesteps": int(args.sampling_timesteps),
    }
    if int(args.template_n_frames) > 0:
        setup_kwargs["template_n_frames"] = int(args.template_n_frames)
    if args.drive_eye == "true":
        setup_kwargs["drive_eye"] = True
    elif args.drive_eye == "false":
        setup_kwargs["drive_eye"] = False

    if args.use_d_keys.strip():
        parsed_keys = json.loads(args.use_d_keys)
        if isinstance(parsed_keys, list):
            setup_kwargs["use_d_keys"] = tuple(parsed_keys)
        elif isinstance(parsed_keys, dict):
            setup_kwargs["use_d_keys"] = {str(k): float(v) for k, v in parsed_keys.items()}

    audio, _ = librosa.core.load(str(Path(args.audio_path).resolve()), sr=16000)
    num_f = max(1, math.ceil(len(audio) / 16000 * 25))
    setup_kwargs["N_d"] = num_f

    sdk.setup(str(Path(args.source_path).resolve()), str(output_path), **setup_kwargs)
    sdk.setup_Nd(N_d=num_f, fade_in=int(args.fade_in), fade_out=int(args.fade_out))

    aud_feat = sdk.wav2feat.wav2feat(audio)
    sdk.audio2motion_queue.put(aud_feat)
    sdk.close()

    cmd = [
        "ffmpeg",
        "-loglevel",
        "error",
        "-y",
        "-i",
        str(sdk.tmp_output_path),
        "-i",
        str(Path(args.audio_path).resolve()),
        "-map",
        "0:v",
        "-map",
        "1:a",
        "-c:v",
        "libx264",
        "-pix_fmt",
        "yuv420p",
        "-preset",
        "fast",
        "-crf",
        "18",
        "-c:a",
        "aac",
        "-b:a",
        "192k",
        "-movflags",
        "+faststart",
        str(output_path),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if proc.returncode != 0:
        raise RuntimeError(f"FFmpeg mux failed (exit={proc.returncode}): {proc.stderr}")

    tmp_path = Path(sdk.tmp_output_path)
    if tmp_path.exists() and tmp_path != output_path:
        tmp_path.unlink(missing_ok=True)

    print(json.dumps({"output_path": str(output_path), "frames": num_f}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
