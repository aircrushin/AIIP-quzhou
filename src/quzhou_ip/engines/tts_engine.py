from __future__ import annotations

import asyncio
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

import edge_tts
import httpx

from quzhou_ip.config_loader import PROJECT_ROOT
from quzhou_ip.models import VoiceSynthesisResult
from quzhou_ip.studio_ai import ServiceError


def _resolve_audio_path(raw_path: str | Path) -> Path:
    path = Path(raw_path)
    return path if path.is_absolute() else (PROJECT_ROOT / path)


def _ffprobe_duration(media_path: Path) -> float:
    cmd = [
        "ffprobe",
        "-v",
        "error",
        "-show_entries",
        "format=duration",
        "-of",
        "default=noprint_wrappers=1:nokey=1",
        str(media_path),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, check=True)
    return float(proc.stdout.strip())


def _convert_to_wav_16k(input_audio: Path, output_wav: Path) -> None:
    _convert_to_pcm(input_audio, output_wav, 16000)


def _convert_to_pcm(input_audio: Path, output_wav: Path, rate: int) -> None:
    cmd = [
        "ffmpeg",
        "-y",
        "-i",
        str(input_audio),
        "-ac",
        "1",
        "-ar",
        str(rate),
        "-c:a",
        "pcm_s16le",
        str(output_wav),
    ]
    subprocess.run(cmd, capture_output=True, text=True, check=True)


def _format_srt_ts(seconds: float) -> str:
    millis = max(0, int(round(seconds * 1000)))
    hours, rem = divmod(millis, 3_600_000)
    minutes, rem = divmod(rem, 60_000)
    secs, ms = divmod(rem, 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{ms:03d}"


def split_chinese_clauses(text: str, max_chars: int = 16) -> list[str]:
    raw_parts = [part.strip() for part in re.split(r"[。！？；\n]+", text) if part.strip()]
    clauses: list[str] = []
    for part in raw_parts:
        sub_parts = [s.strip() for s in re.split(r"[，、：]+", part) if s.strip()]
        buf = ""
        for sub in sub_parts:
            if not buf:
                buf = sub
            elif len(buf) + len(sub) + 1 <= max_chars:
                buf = f"{buf}，{sub}"
            else:
                clauses.append(buf)
                buf = sub
        if buf:
            clauses.append(buf)
    return clauses or [text.strip()]


def build_proportional_srt(text: str, total_duration: float) -> str:
    clauses = split_chinese_clauses(text, max_chars=14)
    weights = [max(2, len(clause)) for clause in clauses]
    weight_sum = sum(weights)
    cursor = 0.0
    blocks: list[str] = []
    for idx, (clause, weight) in enumerate(zip(clauses, weights), start=1):
        seg_dur = total_duration * (weight / weight_sum)
        start = cursor
        end = min(total_duration, cursor + seg_dur)
        if idx == len(clauses):
            end = total_duration
        blocks.append(f"{idx}\n{_format_srt_ts(start)} --> {_format_srt_ts(end)}\n{clause}\n")
        cursor = end
    return "\n".join(blocks)


def _matches_reviewed_shot(segments: list[dict[str, Any]], text: str, duration: float) -> bool:
    """Use cloud timing only when it belongs to the approved line and fits its decoded audio."""
    previous_end = 0.0
    parts = []
    for seg in segments:
        if not isinstance(seg, dict) or not isinstance(seg.get('text'), str):
            return False
        try:
            start, end = float(seg['time_begin']), float(seg['time_end'])
        except (KeyError, ValueError, TypeError, OverflowError):
            return False
        if not previous_end <= start < end <= duration * 1000:
            return False
        previous_end = end
        parts.append(seg['text'].strip())
    return ''.join(parts) == text.strip()


def build_srt_from_minimax_segments(
    segments: list[dict[str, Any]],
    fallback_text: str,
    total_duration: float,
    *,
    reviewed_shot: bool = False,
) -> str:
    if reviewed_shot and not _matches_reviewed_shot(segments, fallback_text, total_duration):
        segments = [dict(text=fallback_text, time_begin=0, time_end=total_duration * 1000)]
    blocks: list[str] = []
    idx = 1
    for seg in segments:
        seg_text = str(seg.get("text", "")).strip()
        if not seg_text:
            continue
        start_sec = float(seg.get("time_begin", 0.0)) / 1000.0
        end_sec = float(seg.get("time_end", 0.0)) / 1000.0
        if end_sec <= start_sec:
            continue
        clauses = split_chinese_clauses(seg_text, max_chars=14)
        weights = [max(2, len(clause)) for clause in clauses]
        weight_sum = sum(weights)
        cursor = start_sec
        seg_span = end_sec - start_sec
        for c_idx, (clause, weight) in enumerate(zip(clauses, weights)):
            c_end = end_sec if c_idx == len(clauses) - 1 else min(end_sec, cursor + seg_span * (weight / weight_sum))
            blocks.append(f"{idx}\n{_format_srt_ts(cursor)} --> {_format_srt_ts(c_end)}\n{clause}\n")
            idx += 1
            cursor = c_end
    if not blocks:
        return build_proportional_srt(fallback_text, total_duration)
    return "\n".join(blocks)


def _parse_dotenv_file(env_path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    if not env_path.is_file():
        return values
    for line in env_path.read_text(encoding="utf-8", errors="ignore").splitlines():
        raw = line.strip()
        if not raw or raw.startswith("#") or "=" not in raw:
            continue
        key, val = raw.split("=", 1)
        values[key.strip()] = val.strip().strip('"').strip("'")
    return values


def _resolve_minimax_credentials() -> tuple[str, str]:
    api_key = os.getenv("MINIMAX_API_KEY", "").strip()
    api_host = os.getenv("MINIMAX_API_HOST", "").strip()
    home = Path.home()
    env_candidates = [
        PROJECT_ROOT / ".env",
        home / ".agents" / "skills" / "minimax-video" / ".env",
    ]
    for env_path in env_candidates:
        if api_key and api_host:
            break
        parsed = _parse_dotenv_file(env_path)
        if not api_key and parsed.get("MINIMAX_API_KEY"):
            api_key = parsed["MINIMAX_API_KEY"]
        if not api_host and parsed.get("MINIMAX_API_HOST"):
            api_host = parsed["MINIMAX_API_HOST"]
    if not api_key:
        mmx_cfg = home / ".mmx" / "config.json"
        if mmx_cfg.is_file():
            try:
                data = json.loads(mmx_cfg.read_text(encoding="utf-8"))
                api_key = str(data.get("api_key", "")).strip()
                if not api_host and data.get("region") == "global":
                    api_host = "https://api.minimax.io"
            except Exception:
                pass
    if not api_key:
        raise RuntimeError("未检测到 MINIMAX_API_KEY，无法使用 minimax_speech 配音（可切换 --tts edge_tts）")
    return api_key, (api_host or "https://api.minimax.cn").rstrip("/")


def resolve_minimax_voice_id(cfg: dict[str, Any], voice_override: str | None = None) -> str:
    presets = cfg.get("voice_presets", {}) or {}
    if voice_override:
        return str(presets.get(voice_override, voice_override))
    default_voice = str(cfg.get("voice_id", "Chinese (Mandarin)_Gentle_Senior"))
    return str(presets.get(default_voice, default_voice))


def _minimax_speech_synthesize(
    text: str,
    cfg: dict[str, Any],
    mp3_path: Path,
    voice_override: str | None = None,
) -> list[dict[str, Any]]:
    if cfg.get('studio_ai') is not None:
        ai = cfg['studio_ai']
        api_key, api_host = ai.minimax_key.get_secret_value(), ai.minimax_host
    else:
        api_key, api_host = _resolve_minimax_credentials()
    voice_id = resolve_minimax_voice_id(cfg, voice_override=voice_override)
    payload = {
        "model": cfg.get("model", "speech-2.8-hd"),
        "text": text,
        "stream": False,
        "subtitle_enable": True,
        "voice_setting": {
            "voice_id": voice_id,
            "speed": float(cfg.get("speed", 1.0)),
            "vol": float(cfg.get("vol", 1.0)),
            "pitch": int(cfg.get("pitch", 0)),
        },
        "audio_setting": {
            "sample_rate": int(cfg.get("sample_rate", 44100)),
            "bitrate": int(cfg.get("bitrate", 256000)),
            "format": "mp3",
            "channel": 1,
        },
    }
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    try:
        resp = httpx.post(f"{api_host}/v1/t2a_v2", headers=headers, json=payload, timeout=90.0)
        resp.raise_for_status()
        body = resp.json()
    except (httpx.HTTPError, ValueError):
        raise ServiceError('MiniMax 配音请求失败，请检查网络、区域和密钥。') from None
    base_resp = body.get("base_resp") or {}
    if base_resp.get("status_code", 0) != 0:
        raise ServiceError("MiniMax 配音失败，请检查余额、模型和音色权限。")
    data = body.get("data") or {}
    audio_hex = data.get("audio")
    if not audio_hex:
        raise ServiceError("MiniMax Speech 未返回音频数据。")
    mp3_path.write_bytes(bytes.fromhex(audio_hex))

    segments: list[dict[str, Any]] = []
    sub_url = data.get("subtitle_file")
    if sub_url:
        try:
            sub_resp = httpx.get(sub_url, timeout=30.0)
            sub_resp.raise_for_status()
            parsed = sub_resp.json()
            if isinstance(parsed, list):
                segments = parsed
        except Exception:
            segments = []
    return segments


async def _edge_tts_synthesize(
    text: str,
    voice: str,
    rate: str,
    pitch: str,
    mp3_path: Path,
) -> str:
    comm = edge_tts.Communicate(text=text, voice=voice, rate=rate, pitch=pitch)
    submaker = edge_tts.SubMaker()
    with mp3_path.open("wb") as audio_file:
        async for chunk in comm.stream():
            if chunk["type"] == "audio":
                audio_file.write(chunk["data"])
            elif chunk["type"] in ("WordBoundary", "SentenceBoundary"):
                submaker.feed(chunk)
    return submaker.get_srt()


def _duix_fish_synthesize(text: str, cfg: dict[str, Any], wav_path: Path) -> None:
    ref_raw = cfg.get("reference_audio", "")
    ref_audio = str(_resolve_audio_path(ref_raw)) if ref_raw else ""
    payload = {
        "speaker": cfg.get("speaker_id", "quyouli"),
        "text": text,
        "format": "wav",
        "reference_audio": ref_audio,
        "reference_text": cfg.get("reference_text", ""),
    }
    resp = httpx.post(cfg["endpoint"], json=payload, timeout=120.0)
    resp.raise_for_status()
    wav_path.write_bytes(resp.content)


def _cosyvoice_synthesize(text: str, cfg: dict[str, Any], wav_path: Path) -> None:
    prompt_audio = _resolve_audio_path(cfg["prompt_audio"])
    if not prompt_audio.exists():
        raise FileNotFoundError(f"CosyVoice 参考干声不存在: {prompt_audio}")
    with prompt_audio.open("rb") as ref_file:
        resp = httpx.post(
            cfg["endpoint"],
            data={"tts_text": text, "prompt_text": cfg.get("prompt_text", "")},
            files={"prompt_wav": (prompt_audio.name, ref_file, "audio/wav")},
            timeout=120.0,
        )
    resp.raise_for_status()
    wav_path.write_bytes(resp.content)


def synthesize_voice(
    text: str,
    output_dir: Path,
    stem: str,
    tts_config: dict[str, Any],
    provider_override: str | None = None,
    voice_override: str | None = None,
) -> VoiceSynthesisResult:
    output_dir.mkdir(parents=True, exist_ok=True)
    provider = provider_override or tts_config.get("provider", "edge_tts")
    mp3_path = output_dir / f"{stem}.mp3"
    wav_path = output_dir / f"{stem}.wav"
    srt_path = output_dir / f"{stem}.srt"

    if provider == 'macos_say':
        if sys.platform != 'darwin':
            raise ServiceError('系统中文配音需要在 Mac 上运行工坊。')
        aiff = output_dir / f'{stem}.aiff'
        try:
            subprocess.run(['/usr/bin/say', '-v', 'Tingting', '-o', str(aiff)],
                           input=text, text=True, capture_output=True, check=True, timeout=120)
            _convert_to_wav_16k(aiff, wav_path)
            duration = _ffprobe_duration(wav_path)
            if duration <= 0:
                raise ValueError
        except (OSError, subprocess.SubprocessError, ValueError):
            raise ServiceError('Mac 配音失败，请检查系统中文语音 Tingting 和 FFmpeg。') from None
        finally:
            aiff.unlink(missing_ok=True)
        srt_path.write_text(build_proportional_srt(text, duration), encoding='utf-8')
        return VoiceSynthesisResult(provider=provider, audio_path=wav_path, wav_path=wav_path,
                                    subtitle_srt_path=srt_path, duration_sec=duration)

    if provider == "minimax_speech":
        mm_cfg = tts_config.get("minimax_speech", {})
        segments = _minimax_speech_synthesize(
            text=text,
            cfg=mm_cfg,
            mp3_path=mp3_path,
            voice_override=voice_override,
        )
        _convert_to_pcm(mp3_path, wav_path, mm_cfg.get("pcm_rate", 16000))
        duration = _ffprobe_duration(wav_path)
        srt_content = build_srt_from_minimax_segments(segments, text, duration,
                                                       reviewed_shot=mm_cfg.get('reviewed_shot', False))
        srt_path.write_text(srt_content, encoding="utf-8")
        return VoiceSynthesisResult(
            provider="minimax_speech",
            audio_path=mp3_path,
            wav_path=wav_path,
            subtitle_srt_path=srt_path,
            duration_sec=duration,
        )

    if provider == "edge_tts":
        edge_cfg = tts_config.get("edge_tts", {})
        asyncio.run(
            _edge_tts_synthesize(
                text=text,
                voice=voice_override or edge_cfg.get("voice", "zh-CN-XiaoxiaoNeural"),
                rate=edge_cfg.get("rate", "+4%"),
                pitch=edge_cfg.get("pitch", "+0Hz"),
                mp3_path=mp3_path,
            )
        )
        _convert_to_wav_16k(mp3_path, wav_path)
        duration = _ffprobe_duration(wav_path)
        # 中文短剧/文旅口播按短句切分字幕，阅读节奏比单整句更清晰
        srt_content = build_proportional_srt(text, duration)
        srt_path.write_text(srt_content, encoding="utf-8")
        return VoiceSynthesisResult(
            provider="edge_tts",
            audio_path=mp3_path,
            wav_path=wav_path,
            subtitle_srt_path=srt_path,
            duration_sec=duration,
        )

    if provider == "duix_fish":
        _duix_fish_synthesize(text, tts_config["duix_fish"], wav_path)
        duration = _ffprobe_duration(wav_path)
        srt_path.write_text(build_proportional_srt(text, duration), encoding="utf-8")
        return VoiceSynthesisResult(
            provider="duix_fish",
            audio_path=wav_path,
            wav_path=wav_path,
            subtitle_srt_path=srt_path,
            duration_sec=duration,
        )

    if provider == "cosyvoice":
        _cosyvoice_synthesize(text, tts_config["cosyvoice"], wav_path)
        duration = _ffprobe_duration(wav_path)
        srt_path.write_text(build_proportional_srt(text, duration), encoding="utf-8")
        return VoiceSynthesisResult(
            provider="cosyvoice",
            audio_path=wav_path,
            wav_path=wav_path,
            subtitle_srt_path=srt_path,
            duration_sec=duration,
        )

    raise ValueError(f"不支持的 TTS 引擎: {provider}")
