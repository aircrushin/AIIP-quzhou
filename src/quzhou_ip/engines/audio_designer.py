from __future__ import annotations

import math
import random
import struct
import subprocess
import wave
from pathlib import Path
from typing import Any

from quzhou_ip.config_loader import PROJECT_ROOT

SAMPLE_RATE = 44100

_NOTE_FREQ: dict[str, float] = {
    "D2": 73.42,
    "A2": 110.00,
    "B2": 123.47,
    "D3": 146.83,
    "E3": 164.81,
    "F#3": 185.00,
    "A3": 220.00,
    "B3": 246.94,
    "D4": 293.66,
    "E4": 329.63,
    "F#4": 369.99,
    "A4": 440.00,
    "B4": 493.88,
    "D5": 587.33,
    "E5": 659.25,
    "F#5": 739.99,
    "A5": 880.00,
    "E6": 1318.51,
}


def select_bgm_mood(topic_hint: str = "", configured_mood: str = "auto") -> str:
    mood = (configured_mood or "auto").strip().lower()
    if mood in {"elegant", "upbeat"}:
        return mood
    hint = (topic_hint or "").lower()
    upbeat_keys = ("food", "xianla", "辣", "吃", "鸭头", "烤饼", "美食", "夜市", "演唱会", "特种兵")
    if any(key in hint for key in upbeat_keys):
        return "upbeat"
    return "elegant"


def _karplus_strong_pluck(
    freq: float,
    duration_sec: float,
    amp: float,
    decay: float,
    rng: random.Random,
    sr: int = SAMPLE_RATE,
) -> list[float]:
    length = max(1, int(round(duration_sec * sr)))
    period = max(2, int(round(sr / max(freq, 40.0))))
    buf = [0.0] * period
    prev = 0.0
    for idx in range(period):
        white = rng.uniform(-1.0, 1.0)
        smooth = 0.55 * prev + 0.45 * white
        buf[idx] = smooth
        prev = smooth
    mean = sum(buf) / period
    buf = [val - mean for val in buf]

    out = [0.0] * length
    attack_samples = max(1, int(0.006 * sr))
    pos = 0
    for idx in range(length):
        nxt = (pos + 1) % period
        sample = buf[pos]
        buf[pos] = decay * 0.5 * (buf[pos] + buf[nxt])
        pos = nxt
        env = (idx / attack_samples) if idx < attack_samples else 1.0
        if idx > length - int(0.04 * sr):
            tail = max(0.0, (length - idx) / max(1, int(0.04 * sr)))
            env *= tail
        out[idx] = sample * amp * env
    return out


def _wood_pulse(duration_sec: float, amp: float, sr: int = SAMPLE_RATE) -> list[float]:
    length = max(1, int(round(duration_sec * sr)))
    out = [0.0] * length
    for idx in range(length):
        t = idx / sr
        env = math.exp(-t * 38.0)
        tone = math.sin(2.0 * math.pi * (420.0 + 180.0 * math.exp(-t * 55.0)) * t)
        out[idx] = tone * env * amp
    return out


def _mix_into_stereo(
    left: list[float],
    right: list[float],
    mono: list[float],
    start_idx: int,
    pan: float = 0.0,
) -> None:
    total = len(left)
    g_l = math.sqrt(max(0.0, min(1.0, 0.5 * (1.0 - pan))))
    g_r = math.sqrt(max(0.0, min(1.0, 0.5 * (1.0 + pan))))
    end_idx = min(total, start_idx + len(mono))
    for idx in range(max(0, start_idx), end_idx):
        sample = mono[idx - start_idx]
        left[idx] += sample * g_l
        right[idx] += sample * g_r


def _write_stereo_wav(path: Path, left: list[float], right: list[float], sr: int = SAMPLE_RATE) -> None:
    peak = max((max(abs(a), abs(b)) for a, b in zip(left, right)), default=1.0)
    scale = 0.86 / max(peak, 1e-6)
    path.parent.mkdir(parents=True, exist_ok=True)
    frames = bytearray(len(left) * 4)
    offset = 0
    for l_val, r_val in zip(left, right):
        li = max(-32767, min(32767, int(l_val * scale * 32767.0)))
        ri = max(-32767, min(32767, int(r_val * scale * 32767.0)))
        struct.pack_into("<hh", frames, offset, li, ri)
        offset += 4
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(bytes(frames))


def _master_wav_with_ffmpeg(raw_wav: Path, final_wav: Path, af_chain: str) -> None:
    cmd = [
        "ffmpeg",
        "-y",
        "-v",
        "error",
        "-i",
        str(raw_wav),
        "-af",
        af_chain,
        "-ar",
        str(SAMPLE_RATE),
        "-ac",
        "2",
        "-c:a",
        "pcm_s16le",
        str(final_wav),
    ]
    subprocess.run(cmd, capture_output=True, text=True, check=True)
    raw_wav.unlink(missing_ok=True)


def _render_guofeng_bgm(output_wav: Path, mood: str) -> Path:
    rng = random.Random(20261129 if mood == "elegant" else 20261130)
    if mood == "upbeat":
        bpm = 104.0
        bars = 8
        melody_notes = [
            (0.0, "D4", 0.9, 0.34, -0.15),
            (0.5, "F#4", 0.8, 0.30, 0.15),
            (1.0, "A4", 1.2, 0.36, -0.10),
            (2.0, "B4", 1.1, 0.34, 0.20),
            (2.5, "A4", 0.9, 0.30, 0.05),
            (3.0, "F#4", 1.1, 0.33, -0.18),
            (4.0, "E4", 1.1, 0.34, 0.12),
            (4.5, "F#4", 0.8, 0.30, -0.12),
            (5.0, "A4", 1.3, 0.37, 0.18),
            (6.0, "D5", 1.4, 0.35, -0.22),
            (7.0, "B4", 1.0, 0.32, 0.16),
            (7.5, "A4", 0.9, 0.30, 0.0),
            (8.0, "F#4", 1.1, 0.35, -0.16),
            (9.0, "A4", 1.0, 0.33, 0.14),
            (9.5, "B4", 0.9, 0.32, 0.22),
            (10.0, "D5", 1.5, 0.38, -0.12),
            (11.0, "E5", 1.2, 0.34, 0.18),
            (12.0, "D5", 1.1, 0.35, -0.20),
            (12.5, "B4", 0.9, 0.31, 0.10),
            (13.0, "A4", 1.4, 0.36, -0.10),
            (14.0, "F#4", 1.2, 0.34, 0.16),
            (15.0, "E4", 1.3, 0.32, -0.14),
        ]
        bass_prog = ["D3", "B2", "A2", "D3", "B2", "E3", "A2", "D3"]
        decay = 0.9962
    else:
        bpm = 74.0
        bars = 8
        melody_notes = [
            (0.0, "D4", 2.2, 0.32, -0.20),
            (1.0, "A4", 2.0, 0.30, 0.18),
            (2.0, "B4", 2.4, 0.34, -0.12),
            (3.0, "A4", 1.8, 0.28, 0.14),
            (4.0, "F#4", 2.4, 0.32, -0.18),
            (5.5, "E4", 2.0, 0.28, 0.20),
            (6.5, "D4", 2.2, 0.31, -0.10),
            (8.0, "A4", 2.3, 0.34, 0.16),
            (9.0, "D5", 2.5, 0.35, -0.22),
            (10.5, "B4", 2.2, 0.31, 0.18),
            (12.0, "A4", 2.5, 0.33, -0.14),
            (13.5, "F#4", 2.0, 0.29, 0.12),
            (14.5, "E4", 2.3, 0.28, -0.16),
            (16.0, "F#4", 2.4, 0.32, 0.15),
            (17.5, "A4", 2.2, 0.31, -0.20),
            (19.0, "D5", 2.6, 0.34, 0.22),
            (20.5, "E5", 2.4, 0.30, -0.18),
            (22.0, "D5", 2.3, 0.32, 0.12),
            (23.5, "B4", 2.2, 0.30, -0.14),
            (24.0, "A4", 2.6, 0.33, 0.16),
            (26.0, "F#4", 2.4, 0.30, -0.18),
            (28.0, "D4", 2.8, 0.33, 0.0),
            (30.0, "A3", 2.4, 0.28, 0.10),
        ]
        bass_prog = ["D3", "A2", "B2", "F#3", "D3", "E3", "A2", "D3"]
        decay = 0.9974

    beat_sec = 60.0 / bpm
    total_beats = bars * 4
    total_sec = total_beats * beat_sec
    total_samples = int(round(total_sec * SAMPLE_RATE))
    left = [0.0] * total_samples
    right = [0.0] * total_samples

    # 柔和宋韵丝弦铺底（低音量纯五度呼吸和声，零刺耳频段）
    pad_freqs = (_NOTE_FREQ["D3"], _NOTE_FREQ["A3"], _NOTE_FREQ["F#4"])
    pad_amps = (0.048, 0.036, 0.022)
    for idx in range(total_samples):
        t = idx / SAMPLE_RATE
        lfo = 0.72 + 0.28 * math.sin(2.0 * math.pi * (t / total_sec) * 2.0)
        val = 0.0
        for freq, amp in zip(pad_freqs, pad_amps):
            val += math.sin(2.0 * math.pi * freq * t) * amp
        val *= lfo
        left[idx] += val * 0.95
        right[idx] += val * 1.05

    # 每小节拨弦低音与分解和弦
    arpeggio_map = ["D3", "A3", "D4", "F#4", "A4", "F#4"]
    for bar_idx in range(bars):
        bar_beat = bar_idx * 4.0
        bass_note = bass_prog[bar_idx % len(bass_prog)]
        bass_pluck = _karplus_strong_pluck(
            _NOTE_FREQ[bass_note],
            duration_sec=beat_sec * 3.6,
            amp=0.22,
            decay=0.9980,
            rng=rng,
        )
        _mix_into_stereo(left, right, bass_pluck, int(bar_beat * beat_sec * SAMPLE_RATE), pan=-0.08)

        arp_step = 0.5 if mood == "upbeat" else 1.0
        arp_count = 6 if mood == "upbeat" else 4
        for step_idx in range(arp_count):
            note_name = arpeggio_map[(bar_idx + step_idx) % len(arpeggio_map)]
            pluck = _karplus_strong_pluck(
                _NOTE_FREQ[note_name],
                duration_sec=beat_sec * (1.8 if mood == "elegant" else 1.2),
                amp=0.14,
                decay=decay,
                rng=rng,
            )
            st = int((bar_beat + step_idx * arp_step) * beat_sec * SAMPLE_RATE)
            _mix_into_stereo(left, right, pluck, st, pan=-0.30 if step_idx % 2 == 0 else 0.30)

        if mood == "upbeat":
            tap = _wood_pulse(0.11, amp=0.09)
            for beat_off in (0.0, 1.5, 2.0, 3.0):
                st = int((bar_beat + beat_off) * beat_sec * SAMPLE_RATE)
                _mix_into_stereo(left, right, tap, st, pan=0.12 if beat_off in (1.5, 3.0) else -0.12)

    # 主旋律五声古筝拨弦
    repeats = 2 if mood == "upbeat" else 1
    for rep in range(repeats):
        beat_shift = rep * 16.0
        for b_off, note_name, dur_beats, amp, pan in melody_notes:
            beat_pos = b_off + beat_shift
            if beat_pos >= total_beats:
                continue
            pluck = _karplus_strong_pluck(
                _NOTE_FREQ[note_name],
                duration_sec=dur_beats * beat_sec,
                amp=amp,
                decay=decay,
                rng=rng,
            )
            _mix_into_stereo(left, right, pluck, int(beat_pos * beat_sec * SAMPLE_RATE), pan=pan)

    # 循环首尾微淡化，确保无缝循环无爆音
    edge = int(0.08 * SAMPLE_RATE)
    for idx in range(edge):
        g = idx / float(edge)
        left[idx] *= g
        right[idx] *= g
        left[-1 - idx] *= g
        right[-1 - idx] *= g

    raw_wav = output_wav.with_name(f"{output_wav.stem}_raw.wav")
    _write_stereo_wav(raw_wav, left, right)
    af = "highpass=f=60,lowpass=f=6200,aecho=0.82:0.86:55|110:0.22|0.14,alimiter=limit=0.92"
    _master_wav_with_ffmpeg(raw_wav, output_wav, af)
    return output_wav


def _render_broll_chime(output_wav: Path) -> Path:
    dur = 0.58
    length = int(round(dur * SAMPLE_RATE))
    left = [0.0] * length
    right = [0.0] * length
    for idx in range(length):
        t = idx / SAMPLE_RATE
        attack = min(1.0, t / 0.008)
        env_hi = math.exp(-t * 7.5) * attack
        env_over = math.exp(-t * 11.0) * attack
        s1 = math.sin(2.0 * math.pi * _NOTE_FREQ["A5"] * t) * 0.42 * env_hi
        s2 = math.sin(2.0 * math.pi * _NOTE_FREQ["E6"] * t) * 0.24 * env_over
        s3 = math.sin(2.0 * math.pi * _NOTE_FREQ["D5"] * t) * 0.26 * math.exp(-t * 6.2) * attack
        left[idx] = (s1 + s2 * 0.85 + s3) * 0.85
        right[idx] = (s1 * 0.90 + s2 * 1.05 + s3) * 0.85
    raw_wav = output_wav.with_name(f"{output_wav.stem}_raw.wav")
    _write_stereo_wav(raw_wav, left, right)
    af = "highpass=f=220,lowpass=f=7500,aecho=0.8:0.88:42:0.20"
    _master_wav_with_ffmpeg(raw_wav, output_wav, af)
    return output_wav


def ensure_audio_assets(
    audio_cfg: dict[str, Any] | None = None,
    topic_hint: str = "",
    root: Path = PROJECT_ROOT,
) -> dict[str, Any]:
    """确保本地国风配乐与实景画卡提示音就绪，返回实际混音参数。"""
    cfg = audio_cfg or {}
    if not cfg.get("enabled", True):
        return {"enabled": False}

    raw_dir = Path(str(cfg.get("audio_dir", "assets/audio")))
    audio_dir = raw_dir if raw_dir.is_absolute() else (root / raw_dir)
    audio_dir.mkdir(parents=True, exist_ok=True)

    mood = select_bgm_mood(topic_hint=topic_hint, configured_mood=str(cfg.get("bgm_mood", "auto")))
    bgm_path = audio_dir / f"guofeng_{mood}.wav"
    if not bgm_path.exists():
        _render_guofeng_bgm(bgm_path, mood=mood)

    sfx_enabled = bool(cfg.get("sfx_enabled", True))
    sfx_path = audio_dir / "sfx_broll_chime.wav"
    if sfx_enabled and not sfx_path.exists():
        _render_broll_chime(sfx_path)

    return {
        "enabled": True,
        "mood": mood,
        "bgm_path": bgm_path,
        "bgm_volume": float(cfg.get("bgm_volume", 0.24)),
        "sfx_enabled": sfx_enabled,
        "sfx_path": sfx_path if sfx_enabled else None,
        "sfx_volume": float(cfg.get("sfx_volume", 0.24)),
        "ducking_enabled": bool(cfg.get("ducking_enabled", True)),
    }
