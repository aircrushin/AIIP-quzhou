from __future__ import annotations

import json
import math
import os
import sys
import shutil
import subprocess
import time
import uuid
from pathlib import Path
from typing import Any

import httpx
import yaml

from quzhou_ip.config_loader import PROJECT_ROOT, load_action_library, load_broll_library
from quzhou_ip.engines.action_choreographer import (
    ActionChoreographyPlan,
    assemble_action_sequence_video,
    plan_action_sequence,
    resolve_action_clips,
)
from quzhou_ip.engines.audio_designer import ensure_audio_assets
from quzhou_ip.engines.director import (
    BrollInsert,
    DirectorPlan,
    build_director_plan,
    build_zoompan_expressions,
    parse_srt,
)
from quzhou_ip.engines.visual_renderer import (
    compute_broll_layout,
    render_broll_card_backdrop,
    render_pip_frame_overlay,
    render_rounded_mask,
)
from quzhou_ip.models import AvatarRenderResult, PlatformScript, VoiceSynthesisResult


def _resolve_asset_path(raw_path: str | Path) -> Path:
    path = Path(raw_path)
    return path if path.is_absolute() else (PROJECT_ROOT / path)


def _escape_ffmpeg_sub_path(path: Path) -> str:
    # FFmpeg subtitles filter on Windows requires forward slashes and escaped drive colon
    posix = path.resolve().as_posix()
    return posix.replace(":", "\\:").replace("'", "\\'")


def compute_subtitle_style(
    width: int,
    height: int,
    subtitle_font: str = "Microsoft YaHei",
) -> str:
    # libass 在渲染 SRT 时默认 PlayResY=288，按目标分辨率换算字号与边距，避免竖屏字幕过大遮挡人脸
    target_font_px = 50 if width <= 1080 else 56
    font_size = max(8, round(target_font_px * 288 / height))
    if height >= 1700:
        target_margin_px = 132
    elif height > width:
        target_margin_px = 84
    else:
        target_margin_px = 56
    margin_v = max(12, round(target_margin_px * 288 / height))
    return (
        f"FontName={subtitle_font},FontSize={font_size},PrimaryColour=&H00FDF9F0,"
        f"OutlineColour=&H00102624,BackColour=&H66000000,BorderStyle=1,Outline=2,Shadow=0,"
        f"Alignment=2,MarginL=16,MarginR=16,MarginV={margin_v}"
    )


def _burn_subtitles_and_brand_bar(
    raw_video: Path,
    srt_path: Path,
    output_video: Path,
    resolution: str,
    subtitle_font: str = "Microsoft YaHei",
) -> Path:
    w_str, h_str = resolution.split("x")
    width, height = int(w_str), int(h_str)
    sub_escaped = _escape_ffmpeg_sub_path(srt_path)
    style = compute_subtitle_style(width=width, height=height, subtitle_font=subtitle_font)
    vf = (
        f"scale={width}:{height}:force_original_aspect_ratio=decrease,"
        f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:color=#102624,"
        f"subtitles='{sub_escaped}':charenc=UTF-8:force_style='{style}'"
    )
    cmd = [
        "ffmpeg",
        "-y",
        "-i",
        str(raw_video),
        "-vf",
        vf,
        "-c:v",
        "libx264",
        "-pix_fmt",
        "yuv420p",
        "-preset",
        "fast",
        "-crf",
        "20",
        "-c:a",
        "aac",
        "-b:a",
        "192k",
        "-movflags",
        "+faststart",
        str(output_video),
    ]
    subprocess.run(cmd, capture_output=True, text=True, check=True)
    return output_video


def _ensure_pingpong_loop(base_video: Path) -> Path:
    """将短母版视频生成一次无缝正倒循环缓存，便于快速出片且不产生跳帧。"""
    loop_path = base_video.with_name(f"{base_video.stem}_pingpong.mp4")
    if loop_path.exists() and loop_path.stat().st_mtime >= base_video.stat().st_mtime:
        return loop_path
    cmd = [
        "ffmpeg",
        "-y",
        "-i",
        str(base_video),
        "-an",
        "-filter_complex",
        "[0:v]split[fwd][rev_in];[rev_in]reverse[rev];[fwd][rev]concat=n=2:v=1:a=0,format=yuv420p[vout]",
        "-map",
        "[vout]",
        "-c:v",
        "libx264",
        "-preset",
        "fast",
        "-crf",
        "16",
        "-movflags",
        "+faststart",
        str(loop_path),
    ]
    subprocess.run(cmd, capture_output=True, text=True, check=True)
    return loop_path


def _compose_cinematic_video(
    raw_video: Path,
    audio_path: Path,
    srt_path: Path,
    output_video: Path,
    resolution: str,
    hud_overlay_path: Path | None = None,
    fps: int = 25,
    subtitle_font: str = "Microsoft YaHei",
    loop_video: bool = False,
    show_waveform: bool = False,
    director_plan: DirectorPlan | None = None,
    video_cfg: dict[str, Any] | None = None,
    persona_name: str = "衢有礼",
    duration_sec: float = 0.0,
    topic_hint: str = "",
    root: Path = PROJECT_ROOT,
) -> Path:
    """将口播数字人视频按平台比例进行广播级电影排版、动态景别镜语、实景B-Roll画卡与圆角PiP、透明HUD及硬字幕合成。"""
    if not hud_overlay_path or not hud_overlay_path.exists():
        return _burn_subtitles_and_brand_bar(
            raw_video=raw_video,
            srt_path=srt_path,
            output_video=output_video,
            resolution=resolution,
            subtitle_font=subtitle_font,
        )

    w_str, h_str = resolution.split("x")
    width, height = int(w_str), int(h_str)
    ratio = width / height
    sub_escaped = _escape_ffmpeg_sub_path(srt_path)
    style = compute_subtitle_style(width=width, height=height, subtitle_font=subtitle_font)

    vcfg = video_cfg or {}
    cinematic_cfg = (vcfg.get("cinematic_edit") or {}) if isinstance(vcfg, dict) else {}
    edge_browser = str(
        vcfg.get(
            "edge_browser_path",
            "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe",
        )
    )
    fade_d = float(cinematic_cfg.get("crossfade_sec", 0.35))
    pip_enabled = bool(cinematic_cfg.get("pip_enabled", True))

    use_camera = bool(director_plan and director_plan.camera_beats)
    inserts: list[BrollInsert] = list(director_plan.broll_inserts) if director_plan else []
    is_horizontal = ratio >= 1.3
    use_pip = (not is_horizontal) and pip_enabled and bool(inserts)

    layout = compute_broll_layout(width, height)
    win_x, win_y, win_w, win_h = layout["window"]
    win_r = int(layout["window_radius"])

    aux_dir = output_video.parent / "_cinematic_assets"
    if inserts:
        aux_dir.mkdir(parents=True, exist_ok=True)

    input_args: list[str] = []
    if loop_video:
        input_args.extend(["-stream_loop", "-1"])
        if director_plan and director_plan.duration_sec > 0:
            input_args.extend(["-t", f"{director_plan.duration_sec + 0.3:.3f}"])
    input_args.extend(["-i", str(raw_video)])  # 0: raw avatar video
    input_args.extend(["-i", str(hud_overlay_path)])  # 1: hud png
    input_args.extend(["-i", str(audio_path)])  # 2: audio
    next_idx = 3

    # 预渲染实景画卡底板与共享圆角蒙版
    broll_specs: list[dict[str, Any]] = []
    win_mask_path: Path | None = None
    if inserts:
        win_mask_path = render_rounded_mask(
            width=win_w,
            height=win_h,
            radius=win_r,
            output_png=aux_dir / f"win_mask_{win_w}x{win_h}.png",
        )
        for idx, ins in enumerate(inserts):
            bg_png, _ = render_broll_card_backdrop(
                title=ins.title,
                badge=ins.badge,
                subtitle=ins.subtitle,
                tip=ins.tip,
                accent=ins.accent,
                width=width,
                height=height,
                output_png=aux_dir / f"broll_{idx:02d}_{ins.item_id}.png",
                edge_browser_path=edge_browser,
                media_path=ins.media_path,
            )
            dur = max(0.8, ins.duration_sec)
            bg_idx = next_idx
            input_args.extend(["-loop", "1", "-t", f"{dur:.3f}", "-i", str(bg_png)])
            next_idx += 1

            media_idx: int | None = None
            mask_idx: int | None = None
            media_kind = "none"
            if ins.media_path and ins.media_path.exists():
                ext = ins.media_path.suffix.lower()
                if ext in {".mp4", ".mov", ".webm", ".mkv"}:
                    media_kind = "video"
                    media_idx = next_idx
                    input_args.extend(["-stream_loop", "-1", "-t", f"{dur:.3f}", "-i", str(ins.media_path)])
                    next_idx += 1
                elif ext in {".jpg", ".jpeg", ".png", ".webp"}:
                    media_kind = "image"
                    media_idx = next_idx
                    input_args.extend(["-i", str(ins.media_path)])
                    next_idx += 1
                if media_idx is not None:
                    mask_idx = next_idx
                    input_args.extend(["-loop", "1", "-t", f"{dur:.3f}", "-i", str(win_mask_path)])
                    next_idx += 1

            broll_specs.append(
                {
                    "idx": idx,
                    "insert": ins,
                    "dur": dur,
                    "bg_idx": bg_idx,
                    "media_idx": media_idx,
                    "mask_idx": mask_idx,
                    "media_kind": media_kind,
                }
            )

    pip_mask_idx: int | None = None
    pip_frame_idx: int | None = None
    pip_geom = layout["pip"] if use_pip else None
    if use_pip and pip_geom is not None:
        pip_x, pip_y, pip_w, pip_h = pip_geom
        pip_r = int(layout["pip_radius"])
        pip_pad = int(layout["pip_pad"])
        pip_mask_path = render_rounded_mask(
            width=pip_w,
            height=pip_h,
            radius=pip_r,
            output_png=aux_dir / f"pip_mask_{pip_w}x{pip_h}.png",
        )
        pip_frame_path = render_pip_frame_overlay(
            pip_w=pip_w,
            pip_h=pip_h,
            radius=pip_r,
            pad=pip_pad,
            persona_name=persona_name,
            output_png=aux_dir / f"pip_frame_{pip_w}x{pip_h}.png",
            edge_browser_path=edge_browser,
        )
        pip_mask_idx = next_idx
        input_args.extend(["-loop", "1", "-i", str(pip_mask_path)])
        next_idx += 1
        pip_frame_idx = next_idx
        input_args.extend(["-i", str(pip_frame_path)])
        next_idx += 1

    total_dur = max(1.0, float(duration_sec or (director_plan.duration_sec if director_plan else 0.0) or 30.0))
    audio_cfg = cinematic_cfg.get("audio_design") if isinstance(cinematic_cfg, dict) else None
    audio_design = ensure_audio_assets(audio_cfg=audio_cfg, topic_hint=topic_hint, root=root)
    bgm_idx: int | None = None
    sfx_idx: int | None = None
    if audio_design.get("enabled") and audio_design.get("bgm_path"):
        bgm_idx = next_idx
        input_args.extend(["-stream_loop", "-1", "-t", f"{total_dur + 0.6:.3f}", "-i", str(audio_design["bgm_path"])])
        next_idx += 1
        if audio_design.get("sfx_enabled") and audio_design.get("sfx_path") and inserts:
            sfx_idx = next_idx
            input_args.extend(["-i", str(audio_design["sfx_path"])])
            next_idx += 1

    filters: list[str] = []

    # 1) 数字人主流（可选拆出 PiP 分支）
    if use_pip:
        filters.append(f"[0:v]fps={fps},split=2[av_main_src][av_pip_src]")
        main_src = "[av_main_src]"
    else:
        filters.append(f"[0:v]fps={fps}[av_main_src]")
        main_src = "[av_main_src]"

    if is_horizontal:
        person_w = int(round(width * 0.545))
        person_w -= person_w % 2
        person_x = width - person_w
        stage_w, stage_h = person_w, height
    else:
        person_x = 0
        stage_w, stage_h = width, height

    if use_camera and director_plan is not None:
        z_expr, x_expr, y_expr = build_zoompan_expressions(director_plan.camera_beats, fps=fps)
        filters.append(
            f"{main_src}scale={stage_w}:{stage_h}:force_original_aspect_ratio=increase,"
            f"crop={stage_w}:{stage_h}:(iw-{stage_w})/2:(ih-{stage_h})*0.14,setsar=1,"
            f"zoompan=z='{z_expr}':x='{x_expr}':y='{y_expr}':d=1:s={stage_w}x{stage_h}:fps={fps},"
            f"setsar=1[person]"
        )
    else:
        filters.append(
            f"{main_src}scale={stage_w}:{stage_h}:force_original_aspect_ratio=increase,"
            f"crop={stage_w}:{stage_h}:(iw-{stage_w})/2:(ih-{stage_h})*0.15,setsar=1[person]"
        )

    if is_horizontal:
        filters.append(f"color=c=#0a181a:s={width}x{height}:r={fps}[canvas]")
        filters.append(f"[canvas][person]overlay={person_x}:0:shortest=1[stage_0]")
        wave_w = int(width * 0.36)
        wave_h = 40
        wave_x = 86
        wave_y = height - 154
    else:
        filters.append("[person]null[stage_0]")
        wave_w = int(width * 0.72)
        wave_h = 42 if height >= 1700 else 34
        wave_x = (width - wave_w) // 2
        if height >= 1700:
            wave_y = height - 230
        elif height > width:
            wave_y = height - 154
        else:
            wave_y = height - 124

    # 2) 构建每条实景 B-Roll 画卡（Ken Burns 动效 + 圆角实景视窗 + 平滑淡入淡出）
    for spec in broll_specs:
        idx = spec["idx"]
        ins: BrollInsert = spec["insert"]
        dur: float = spec["dur"]
        dur_frames = max(2, int(round(dur * fps)))
        bg_idx = spec["bg_idx"]
        media_idx = spec["media_idx"]
        mask_idx = spec["mask_idx"]
        media_kind = spec["media_kind"]
        eff_fade = min(fade_d, dur * 0.32)
        fade_out_st = max(0.05, dur - eff_fade)

        if media_kind == "image" and media_idx is not None and mask_idx is not None:
            prog = f"min(on/{dur_frames - 1},1)"
            if ins.motion == "zoom_out":
                kb_z = f"1.09-0.09*{prog}"
                kb_x = "(iw-iw/zoom)*0.5"
                kb_y = "(ih-ih/zoom)*0.45"
            elif ins.motion == "pan_right":
                kb_z = "1.09"
                kb_x = f"(iw-iw/zoom)*(0.18+0.64*{prog})"
                kb_y = "(ih-ih/zoom)*0.45"
            elif ins.motion == "pan_left":
                kb_z = "1.09"
                kb_x = f"(iw-iw/zoom)*(0.82-0.64*{prog})"
                kb_y = "(ih-ih/zoom)*0.45"
            else:
                kb_z = f"1.00+0.09*{prog}"
                kb_x = "(iw-iw/zoom)*0.5"
                kb_y = "(ih-ih/zoom)*0.45"
            up_w, up_h = win_w * 2, win_h * 2
            filters.append(
                f"[{media_idx}:v]scale={up_w}:{up_h}:force_original_aspect_ratio=increase,"
                f"crop={up_w}:{up_h},setsar=1,"
                f"zoompan=z='{kb_z}':x='{kb_x}':y='{kb_y}':d={dur_frames}:s={win_w}x{win_h}:fps={fps},"
                f"format=rgba[kb_raw_{idx}]"
            )
            filters.append(f"[{mask_idx}:v]fps={fps},format=gray[kb_mask_{idx}]")
            filters.append(f"[kb_raw_{idx}][kb_mask_{idx}]alphamerge[kb_rnd_{idx}]")
            filters.append(f"[{bg_idx}:v]fps={fps},format=rgba[broll_bg_{idx}]")
            filters.append(
                f"[broll_bg_{idx}][kb_rnd_{idx}]overlay={win_x}:{win_y}:shortest=1[broll_comp_{idx}]"
            )
        elif media_kind == "video" and media_idx is not None and mask_idx is not None:
            filters.append(
                f"[{media_idx}:v]fps={fps},scale={win_w}:{win_h}:force_original_aspect_ratio=increase,"
                f"crop={win_w}:{win_h},setsar=1,format=rgba[kb_raw_{idx}]"
            )
            filters.append(f"[{mask_idx}:v]fps={fps},format=gray[kb_mask_{idx}]")
            filters.append(f"[kb_raw_{idx}][kb_mask_{idx}]alphamerge[kb_rnd_{idx}]")
            filters.append(f"[{bg_idx}:v]fps={fps},format=rgba[broll_bg_{idx}]")
            filters.append(
                f"[broll_bg_{idx}][kb_rnd_{idx}]overlay={win_x}:{win_y}:shortest=1[broll_comp_{idx}]"
            )
        else:
            filters.append(f"[{bg_idx}:v]fps={fps},format=rgba[broll_comp_{idx}]")

        filters.append(
            f"[broll_comp_{idx}]format=yuva420p,"
            f"fade=t=in:st=0:d={eff_fade:.3f}:alpha=1,"
            f"fade=t=out:st={fade_out_st:.3f}:d={eff_fade:.3f}:alpha=1,"
            f"setpts=PTS-STARTPTS+{ins.start_sec:.3f}/TB[broll_ready_{idx}]"
        )

    # 3) 叠层顺序：竖屏先叠实景再叠HUD（保持顶部角标与底部底栏清晰），再叠圆角数字人PiP；
    #    横屏先叠HUD，再在左侧播报区淡入实景展示面板（右侧数字人全程不受遮挡）。
    cur = "stage_0"
    if not is_horizontal:
        for spec in broll_specs:
            idx = spec["idx"]
            ins = spec["insert"]
            nxt = f"stage_b_{idx}"
            filters.append(
                f"[{cur}][broll_ready_{idx}]overlay=0:0:"
                f"enable='between(t,{ins.start_sec:.3f},{ins.end_sec:.3f})':eof_action=pass[{nxt}]"
            )
            cur = nxt
        filters.append(f"[{cur}][1:v]overlay=0:0:eof_action=repeat[after_hud]")
        cur = "after_hud"

        if use_pip and pip_geom is not None and pip_mask_idx is not None and pip_frame_idx is not None:
            pip_x, pip_y, pip_w, pip_h = pip_geom
            pip_pad = int(layout["pip_pad"])
            pip_cw = pip_w + pip_pad * 2
            pip_ch = pip_h + pip_pad * 2
            zoom_w = int(round(pip_w * 1.14))
            zoom_h = int(round(pip_h * 1.14))
            filters.append(
                f"[av_pip_src]scale={zoom_w}:{zoom_h}:force_original_aspect_ratio=increase,"
                f"crop={pip_w}:{pip_h}:(iw-{pip_w})/2:(ih-{pip_h})*0.14,setsar=1,format=rgba[pip_crop]"
            )
            filters.append(f"[{pip_mask_idx}:v]fps={fps},format=gray[pip_mask_g]")
            filters.append("[pip_crop][pip_mask_g]alphamerge[pip_rnd]")
            filters.append(f"color=c=black@0.0:s={pip_cw}x{pip_ch}:r={fps},format=rgba[pip_canvas]")
            filters.append(f"[pip_canvas][pip_rnd]overlay={pip_pad}:{pip_pad}:shortest=1[pip_padded]")
            filters.append(
                f"[pip_padded][{pip_frame_idx}:v]overlay=0:0:eof_action=repeat,format=yuva420p[pip_styled]"
            )
            num_b = len(broll_specs)
            if num_b == 1:
                filters.append("[pip_styled]null[pip_s_0]")
            else:
                split_labels = "".join(f"[pip_s_{k}]" for k in range(num_b))
                filters.append(f"[pip_styled]split={num_b}{split_labels}")
            for spec in broll_specs:
                idx = spec["idx"]
                ins = spec["insert"]
                dur = spec["dur"]
                eff_fade = min(fade_d, dur * 0.32)
                fade_out_st = max(0.05, dur - eff_fade)
                filters.append(
                    f"[pip_s_{idx}]trim=start={ins.start_sec:.3f}:end={ins.end_sec:.3f},"
                    f"setpts=PTS-STARTPTS,"
                    f"fade=t=in:st=0:d={eff_fade:.3f}:alpha=1,"
                    f"fade=t=out:st={fade_out_st:.3f}:d={eff_fade:.3f}:alpha=1,"
                    f"setpts=PTS-STARTPTS+{ins.start_sec:.3f}/TB[pip_ready_{idx}]"
                )
                nxt = f"stage_p_{idx}"
                filters.append(
                    f"[{cur}][pip_ready_{idx}]overlay={pip_x - pip_pad}:{pip_y - pip_pad}:"
                    f"enable='between(t,{ins.start_sec:.3f},{ins.end_sec:.3f})':eof_action=pass[{nxt}]"
                )
                cur = nxt
        filters.append(f"[{cur}]null[framed]")
    else:
        filters.append(f"[{cur}][1:v]overlay=0:0:eof_action=repeat[after_hud]")
        cur = "after_hud"
        for spec in broll_specs:
            idx = spec["idx"]
            ins = spec["insert"]
            nxt = f"stage_b_{idx}"
            filters.append(
                f"[{cur}][broll_ready_{idx}]overlay=0:0:"
                f"enable='between(t,{ins.start_sec:.3f},{ins.end_sec:.3f})':eof_action=pass[{nxt}]"
            )
            cur = nxt
        filters.append(f"[{cur}]null[framed]")

    audio_map = "2:a"
    if bgm_idx is not None:
        duck = bool(audio_design.get("ducking_enabled", True))
        bgm_vol = float(audio_design.get("bgm_volume", 0.24))
        sfx_vol = float(audio_design.get("sfx_volume", 0.24))
        fade_out_st = max(0.5, total_dur - 1.2)
        split_outputs = ["[voice_main]"]
        if duck:
            split_outputs.append("[voice_sc]")
        if show_waveform:
            split_outputs.append("[voice_wave]")
        if len(split_outputs) == 1:
            filters.append(
                "[2:a]loudnorm=I=-16:TP=-1.5:LRA=11,aresample=44100,aformat=channel_layouts=stereo[voice_main]"
            )
        else:
            filters.append(
                f"[2:a]loudnorm=I=-16:TP=-1.5:LRA=11,aresample=44100,aformat=channel_layouts=stereo,asplit={len(split_outputs)}{''.join(split_outputs)}"
            )
        filters.append(
            f"[{bgm_idx}:a]aresample=44100,aformat=channel_layouts=stereo,"
            f"volume={bgm_vol:.3f},afade=t=in:st=0:d=0.60,afade=t=out:st={fade_out_st:.3f}:d=1.20[bgm_pre]"
        )
        if duck:
            filters.append(
                "[bgm_pre][voice_sc]sidechaincompress=threshold=0.04:ratio=4.5:attack=30:release=320:makeup=1[bgm_ready]"
            )
        else:
            filters.append("[bgm_pre]anull[bgm_ready]")

        mix_inputs = ["[voice_main]", "[bgm_ready]"]
        if sfx_idx is not None and inserts:
            if len(inserts) == 1:
                filters.append(f"[{sfx_idx}:a]aresample=44100,aformat=channel_layouts=stereo[sfx_src_0]")
            else:
                sfx_splits = "".join(f"[sfx_src_{k}]" for k in range(len(inserts)))
                filters.append(
                    f"[{sfx_idx}:a]aresample=44100,aformat=channel_layouts=stereo,asplit={len(inserts)}{sfx_splits}"
                )
            for k, ins in enumerate(inserts):
                delay_ms = max(0, int(round(ins.start_sec * 1000)))
                filters.append(f"[sfx_src_{k}]volume={sfx_vol:.3f},adelay={delay_ms}|{delay_ms}[sfx_d_{k}]")
                mix_inputs.append(f"[sfx_d_{k}]")

        filters.append(
            f"{''.join(mix_inputs)}amix=inputs={len(mix_inputs)}:duration=first:dropout_transition=2:normalize=0,"
            "alimiter=limit=0.95[aout]"
        )
        audio_map = "[aout]"

    if show_waveform:
        wave_src = "[voice_wave]" if bgm_idx is not None else "[2:a]"
        filters.append(
            f"{wave_src}showwaves=s={wave_w}x{wave_h}:mode=p2p:rate={fps}:scale=sqrt:colors=0xE8C785@0.88[wave]"
        )
        filters.append(f"[framed][wave]overlay={wave_x}:{wave_y}:shortest=1[pre_sub]")
    else:
        filters.append("[framed]null[pre_sub]")

    # Minimal Homebrew builds lack libass. Mux a selectable Chinese track instead.
    soft_subs = ' subtitles ' not in subprocess.check_output(
        ['ffmpeg', '-hide_banner', '-filters'], text=True, errors='replace'
    )
    subtitle_args = []
    if soft_subs:
        filters.append('[pre_sub]null[vout]')
        input_args.extend(['-i', str(srt_path)])
        subtitle_args = ['-map', f"{input_args.count('-i') - 1}:s:0", '-c:s', 'mov_text',
                         '-metadata:s:s:0', 'language=zho', '-disposition:s:0', 'default']
    else:
        filters.append(
            f"[pre_sub]subtitles='{sub_escaped}':charenc=UTF-8:force_style='{style}'[vout]"
        )

    output_video.parent.mkdir(parents=True, exist_ok=True)
    filter_script_path = output_video.with_name(f"{output_video.stem}_filtergraph.txt")
    filter_script_path.write_text(";\n".join(filters), encoding="utf-8")

    cmd = [
        "ffmpeg",
        "-y",
        *input_args,
        "-filter_complex_script",
        str(filter_script_path),
        "-map",
        "[vout]",
        "-map",
        audio_map,
        *subtitle_args,
        "-t", f"{total_dur:.3f}",
        "-c:v",
        "libx264",
        "-pix_fmt",
        "yuv420p",
        "-preset",
        "fast",
        "-crf",
        "19",
        "-c:a",
        "aac",
        "-b:a",
        "192k",
        *([] if soft_subs else ["-shortest"]),
        "-movflags",
        "+faststart",
        str(output_video),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if proc.returncode != 0:
        raise RuntimeError(
            f"FFmpeg 电影混剪合成失败 (exit={proc.returncode}):\n{proc.stderr[-1600:]}"
        )
    filter_script_path.unlink(missing_ok=True)
    if aux_dir.exists():
        shutil.rmtree(aux_dir, ignore_errors=True)
    if director_plan is not None:
        plan_path = output_video.with_name(f"{output_video.stem}_director_plan.json")
        plan_path.write_text(
            json.dumps(director_plan.to_dict(), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
    return output_video


def _prepare_director_plan(
    srt_path: Path,
    duration_sec: float,
    video_cfg: dict[str, Any],
    root: Path = PROJECT_ROOT,
) -> DirectorPlan | None:
    cinematic_cfg = (video_cfg.get("cinematic_edit") or {}) if isinstance(video_cfg, dict) else {}
    if not cinematic_cfg.get("enabled", True):
        return None
    lib_rel = cinematic_cfg.get("broll_library", "config/broll_library.yaml")
    broll_items = load_broll_library(lib_rel, root=root)
    return build_director_plan(
        srt_path=srt_path,
        duration_sec=duration_sec,
        broll_items=broll_items,
        fps=int(video_cfg.get("fps", 25)),
        cinematic_cfg=cinematic_cfg,
        root=root,
    )


def compose_platform_video(
    raw_video: Path,
    audio_path: Path,
    srt_path: Path,
    output_video: Path,
    resolution: str,
    duration_sec: float,
    video_cfg: dict[str, Any],
    hud_overlay_path: Path | None = None,
    loop_video: bool = False,
    show_waveform: bool = False,
    persona_name: str = "衢有礼",
    director_plan: DirectorPlan | None = None,
    topic_hint: str = "",
    root: Path = PROJECT_ROOT,
) -> tuple[Path, DirectorPlan | None]:
    """统一入口：规划动态镜语与实景B-Roll，并完成最终成片合成。"""
    plan = (
        director_plan
        if director_plan is not None
        else _prepare_director_plan(
            srt_path=srt_path,
            duration_sec=duration_sec,
            video_cfg=video_cfg,
            root=root,
        )
    )
    result_path = _compose_cinematic_video(
        raw_video=raw_video,
        audio_path=audio_path,
        srt_path=srt_path,
        output_video=output_video,
        resolution=resolution,
        hud_overlay_path=hud_overlay_path,
        fps=int(video_cfg.get("fps", 25)),
        subtitle_font=video_cfg.get("subtitle_font", "Microsoft YaHei"),
        loop_video=loop_video,
        show_waveform=show_waveform,
        director_plan=plan,
        video_cfg=video_cfg,
        persona_name=persona_name,
        duration_sec=duration_sec,
        topic_hint=topic_hint,
        root=root,
    )
    return result_path, plan


def _prepare_choreographed_base_video(
    srt_path: Path,
    duration_sec: float,
    avatar_cfg: dict[str, Any],
    video_cfg: dict[str, Any],
    output_video: Path,
    base_video_path: Path | None = None,
    broll_inserts: list[BrollInsert] | None = None,
    root: Path = PROJECT_ROOT,
) -> tuple[Path | None, ActionChoreographyPlan | None]:
    """按口播时长与字幕/B-Roll节奏编排多动作无缝母版视频（覆盖全片，避免 MuseTalk 倒放）。"""
    act_cfg = (avatar_cfg.get("action_library") or {}) if isinstance(avatar_cfg, dict) else {}
    if not act_cfg.get("enabled", False):
        return None, None

    if base_video_path is not None:
        default_realistic = _resolve_asset_path(
            (avatar_cfg.get("base_videos") or {}).get("realistic")
            or avatar_cfg.get("base_video", "assets/avatar/quyouli_base_25fps.mp4")
        )
        allowed_names = {default_realistic.name, "quyouli_action_master_25fps.mp4"}
        if base_video_path.name not in allowed_names:
            return None, None

    cfg_rel = act_cfg.get("config_path", "config/action_library.yaml")
    raw_actions = load_action_library(cfg_rel, root=root)
    clips = resolve_action_clips(raw_actions, root=root)
    if not clips:
        return None, None

    fps = int(video_cfg.get("fps", 25))
    crossfade_sec = float(act_cfg.get("crossfade_sec", 0.20))
    opening_action = str(act_cfg.get("opening_action", "action_zuoyi"))
    closing_action = str(act_cfg.get("closing_action", "action_zuoyi"))
    cues = parse_srt(srt_path)

    action_plan = plan_action_sequence(
        cues=cues,
        duration_sec=duration_sec,
        clips=clips,
        broll_inserts=broll_inserts,
        fps=fps,
        crossfade_sec=crossfade_sec,
        opening_action=opening_action,
        closing_action=closing_action,
    )
    cache_dir = _resolve_asset_path(act_cfg.get("cache_dir", "assets/avatar/actions/_cache"))
    choreo_path = cache_dir / f"quyouli_choreo_{action_plan.sequence_hash}.mp4"
    assemble_action_sequence_video(action_plan, output_video=choreo_path)

    plan_json = output_video.with_name(f"{output_video.stem}_action_plan.json")
    plan_json.parent.mkdir(parents=True, exist_ok=True)
    plan_json.write_text(
        json.dumps(action_plan.to_dict(), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return choreo_path, action_plan


class Wav2LipAvatarEngine:
    """Mac 本机调优版：在混剪前按完整配音驱动动作母版。"""

    name = "wav2lip"

    def render(
        self,
        script: PlatformScript,
        voice: VoiceSynthesisResult,
        cover_path: Path,
        output_video: Path,
        avatar_cfg: dict[str, Any],
        video_cfg: dict[str, Any],
        hud_overlay_path: Path | None = None,
        base_video_path: Path | None = None,
    ) -> AvatarRenderResult:
        from quzhou_ip.studio_ai import ServiceError

        if sys.platform != 'darwin' or int(video_cfg.get('fps', 25)) != 25:
            raise ServiceError('Wav2Lip 调优版需要 macOS 和 25 fps 母版。')
        if not base_video_path or not base_video_path.is_file():
            raise ServiceError('Wav2Lip 需要真人视频母版，请选择写实版小礼。')
        cfg = avatar_cfg.get('wav2lip') or {}
        delay = int(cfg.get('delay_frames', 2))
        python = cfg.get('python_exe') or sys._base_executable
        worker = PROJECT_ROOT / 'quyouli-film' / 'lipsync-test' / 'drive.py'
        director = _prepare_director_plan(voice.subtitle_srt_path, voice.duration_sec, video_cfg)
        choreo, actions = _prepare_choreographed_base_video(
            srt_path=voice.subtitle_srt_path, duration_sec=voice.duration_sec,
            avatar_cfg=avatar_cfg, video_cfg=video_cfg, output_video=output_video,
            base_video_path=base_video_path, broll_inserts=director.broll_inserts if director else None,
        )
        raw = output_video.with_name(f'{script.platform}_lipsync_raw.mp4')
        raw.parent.mkdir(parents=True, exist_ok=True)
        try:
            subprocess.run([
                str(python), '-IB', str(worker), str(choreo or base_video_path), str(voice.wav_path),
                str(raw), str(math.ceil(voice.duration_sec * 25)), str(delay),
            ], check=True)
        except (OSError, subprocess.CalledProcessError) as exc:
            raise ServiceError('Wav2Lip 生成失败，请检查本机推理环境、模型权重和人脸母版，或手动选择快速预览。') from exc
        _, plan = compose_platform_video(
            raw_video=raw, audio_path=voice.audio_path, srt_path=voice.subtitle_srt_path,
            output_video=output_video, resolution=script.resolution, duration_sec=voice.duration_sec,
            video_cfg=video_cfg, hud_overlay_path=hud_overlay_path, director_plan=director,
            topic_hint=f'{script.title} {script.cover_headline} {script.spoken_script[:80]}',
        )
        return AvatarRenderResult(
            provider=self.name, video_path=output_video, cover_path=cover_path,
            resolution=script.resolution, duration_sec=voice.duration_sec,
            mode_note=f'本机 Wav2Lip GAN 调优版（原版频谱，口型延迟 {delay} 帧，仅供内部评估）',
            metadata={
                'model': 'wav2lip_gan_96', 'delay_frames': delay, 'raw_lipsync_video': str(raw),
                'broll_count': len(plan.broll_inserts) if plan else 0,
                'camera_beats': len(plan.camera_beats) if plan else 0,
                'action_beats': len(actions.beats) if actions else 0,
                'action_sequence': [beat.action_id for beat in actions.beats] if actions else [],
            },
        )


class LocalPreviewAvatarEngine:
    """免外部GPU依赖的本地快出预览引擎：优先使用动态真人母版视频无缝循环+HUD+配音+硬字幕，无母版时降级封面。"""

    name = "local_preview"

    def render(
        self,
        script: PlatformScript,
        voice: VoiceSynthesisResult,
        cover_path: Path,
        output_video: Path,
        avatar_cfg: dict[str, Any],
        video_cfg: dict[str, Any],
        hud_overlay_path: Path | None = None,
        base_video_path: Path | None = None,
    ) -> AvatarRenderResult:
        fps = int(video_cfg.get("fps", 25))
        subtitle_font = video_cfg.get("subtitle_font", "Microsoft YaHei")
        if base_video_path and base_video_path.exists() and hud_overlay_path and hud_overlay_path.exists():
            director_plan = _prepare_director_plan(
                srt_path=voice.subtitle_srt_path,
                duration_sec=voice.duration_sec,
                video_cfg=video_cfg,
            )
            choreo_video, action_plan = _prepare_choreographed_base_video(
                srt_path=voice.subtitle_srt_path,
                duration_sec=voice.duration_sec,
                avatar_cfg=avatar_cfg,
                video_cfg=video_cfg,
                output_video=output_video,
                base_video_path=base_video_path,
                broll_inserts=director_plan.broll_inserts if director_plan else None,
            )
            if choreo_video is not None:
                source_video = choreo_video
                should_loop = False
            else:
                source_video = _ensure_pingpong_loop(base_video_path)
                should_loop = True
            _, plan = compose_platform_video(
                raw_video=source_video,
                audio_path=voice.audio_path,
                srt_path=voice.subtitle_srt_path,
                output_video=output_video,
                resolution=script.resolution,
                duration_sec=voice.duration_sec,
                video_cfg=video_cfg,
                hud_overlay_path=hud_overlay_path,
                loop_video=should_loop,
                show_waveform=True,
                director_plan=director_plan,
                topic_hint=f"{script.title} {script.cover_headline} {script.spoken_script[:80]}",
            )
            return AvatarRenderResult(
                provider=self.name,
                video_path=output_video,
                cover_path=cover_path,
                resolution=script.resolution,
                duration_sec=voice.duration_sec,
                mode_note="本地多动作母版预览模式（作揖/摊掌/侧引多动作编排+动态景别+实景B-Roll画卡+PiP+真实配音+硬字幕；切换 --avatar musetalk 可开启GPU真人口型同步）",
                metadata={
                    "broll_count": len(plan.broll_inserts) if plan else 0,
                    "camera_beats": len(plan.camera_beats) if plan else 0,
                    "action_beats": len(action_plan.beats) if action_plan else 0,
                    "action_sequence": [b.action_id for b in action_plan.beats] if action_plan else [],
                },
            )

        w_str, h_str = script.resolution.split("x")
        width, height = int(w_str), int(h_str)
        sub_escaped = _escape_ffmpeg_sub_path(voice.subtitle_srt_path)

        wave_w = int(width * 0.70)
        wave_h = 68 if width < height else 46
        wave_x = (width - wave_w) // 2
        if height >= 1700:
            wave_y = height - 295
        elif width < height:
            wave_y = height - 195
        else:
            wave_y = height - 142
        style = compute_subtitle_style(width=width, height=height, subtitle_font=subtitle_font)

        filter_complex = (
            f"[0:v]scale={width}:{height}:force_original_aspect_ratio=increase,"
            f"crop={width}:{height},setsar=1[bg];"
            f"[1:a]showwaves=s={wave_w}x{wave_h}:mode=p2p:rate={fps}:scale=sqrt:colors=0xE8C785@0.92[wave];"
            f"[bg][wave]overlay={wave_x}:{wave_y}:shortest=1,"
            f"subtitles='{sub_escaped}':charenc=UTF-8:force_style='{style}'[vout]"
        )

        output_video.parent.mkdir(parents=True, exist_ok=True)
        cmd = [
            "ffmpeg",
            "-y",
            "-loop",
            "1",
            "-framerate",
            str(fps),
            "-i",
            str(cover_path),
            "-i",
            str(voice.audio_path),
            "-filter_complex",
            filter_complex,
            "-map",
            "[vout]",
            "-map",
            "1:a",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-preset",
            "fast",
            "-crf",
            "20",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            "-shortest",
            "-movflags",
            "+faststart",
            str(output_video),
        ]
        subprocess.run(cmd, capture_output=True, text=True, check=True)
        return AvatarRenderResult(
            provider=self.name,
            video_path=output_video,
            cover_path=cover_path,
            resolution=script.resolution,
            duration_sec=voice.duration_sec,
            mode_note="本地快出预览模式（已含真实配音+音浪+硬字幕；启动 Duix-Avatar 或 MuseTalk 后切换即可口型驱动真人口播）",
        )


class DuixAvatarEngine:
    """复用成熟开源项目 GuijiAI/Duix-Avatar (原 HeyGem.ai) 的视频合成接口。"""

    name = "duix_avatar"

    def render(
        self,
        script: PlatformScript,
        voice: VoiceSynthesisResult,
        cover_path: Path,
        output_video: Path,
        avatar_cfg: dict[str, Any],
        video_cfg: dict[str, Any],
        hud_overlay_path: Path | None = None,
        base_video_path: Path | None = None,
    ) -> AvatarRenderResult:
        duix_cfg = avatar_cfg["duix_avatar"]
        base_video = base_video_path or _resolve_asset_path(avatar_cfg["base_video"])
        if not base_video.exists():
            raise FileNotFoundError(
                f"使用 Duix-Avatar 需要先放置数字人母版视频: {base_video.resolve()}\n"
                "请录制/生成 15-60 秒正面半身人物视频放至该路径，或先运行 --avatar local_preview 预览。"
            )

        shared_dir = Path(duix_cfg["shared_data_dir"])
        temp_dir = shared_dir / "temp"
        temp_dir.mkdir(parents=True, exist_ok=True)

        task_code = f"qz_{uuid.uuid4().hex[:12]}"
        staged_audio = temp_dir / f"{task_code}.wav"
        staged_video = temp_dir / f"{task_code}_base.mp4"
        shutil.copy2(voice.wav_path, staged_audio)
        shutil.copy2(base_video, staged_video)

        api_base = duix_cfg["api_base"].rstrip("/")
        payload = {
            "audio_url": f"temp/{staged_audio.name}",
            "video_url": f"temp/{staged_video.name}",
            "code": task_code,
            "chaofen": int(duix_cfg.get("chaofen", 0)),
            "watermark_switch": int(duix_cfg.get("watermark_switch", 0)),
            "pn": 1,
        }

        resp = httpx.post(f"{api_base}/easy/submit", json=payload, timeout=30.0)
        resp.raise_for_status()

        poll_interval = float(duix_cfg.get("poll_interval_sec", 3))
        deadline = time.time() + float(duix_cfg.get("timeout_sec", 600))
        result_rel: str | None = None
        while time.time() < deadline:
            q_resp = httpx.get(f"{api_base}/easy/query", params={"code": task_code}, timeout=15.0)
            q_resp.raise_for_status()
            body = q_resp.json()
            data = body.get("data", body)
            status = data.get("status")
            if status == 2:
                result_rel = str(data.get("result", "")).lstrip("/")
                break
            if status == 3:
                raise RuntimeError(f"Duix-Avatar 合成失败: {data.get('msg', body)}")
            time.sleep(poll_interval)

        if not result_rel:
            raise TimeoutError(f"Duix-Avatar 合成超时（task={task_code}）")

        # Duix-Avatar 输出一般位于 <shared_data_dir>/temp/<result> 或 <shared_data_dir>/<result>
        candidates = [temp_dir / result_rel, shared_dir / result_rel]
        raw_mp4 = next((c for c in candidates if c.exists()), None)
        if raw_mp4 is None:
            raise FileNotFoundError(f"未在共享目录找到 Duix-Avatar 输出视频: {candidates}")

        _, plan = compose_platform_video(
            raw_video=raw_mp4,
            audio_path=voice.audio_path,
            srt_path=voice.subtitle_srt_path,
            output_video=output_video,
            resolution=script.resolution,
            duration_sec=voice.duration_sec,
            video_cfg=video_cfg,
            hud_overlay_path=hud_overlay_path,
            loop_video=False,
            show_waveform=False,
        )
        return AvatarRenderResult(
            provider=self.name,
            video_path=output_video,
            cover_path=cover_path,
            resolution=script.resolution,
            duration_sec=voice.duration_sec,
            mode_note="已通过 Duix-Avatar 完成口型驱动，并叠加动态景别镜语与文旅实景混剪",
            metadata={
                "task_code": task_code,
                "raw_video": str(raw_mp4),
                "broll_count": len(plan.broll_inserts) if plan else 0,
                "camera_beats": len(plan.camera_beats) if plan else 0,
            },
        )


class MuseTalkAvatarEngine:
    """复用腾讯开源项目 TMElyralab/MuseTalk 1.5 进行本地 GPU 口型驱动（适配 8GB 显存）。"""

    name = "musetalk"

    def render(
        self,
        script: PlatformScript,
        voice: VoiceSynthesisResult,
        cover_path: Path,
        output_video: Path,
        avatar_cfg: dict[str, Any],
        video_cfg: dict[str, Any],
        hud_overlay_path: Path | None = None,
        base_video_path: Path | None = None,
    ) -> AvatarRenderResult:
        mt_cfg = avatar_cfg["musetalk"]
        repo_dir = Path(mt_cfg["repo_dir"])
        python_exe = Path(mt_cfg["python_exe"])
        base_video = base_video_path or _resolve_asset_path(avatar_cfg["base_video"])
        if not repo_dir.exists() or not python_exe.exists():
            raise FileNotFoundError(
                f"未检测到 MuseTalk 目录或虚拟环境: {repo_dir}。请先运行 scripts/setup_musetalk.ps1 部署。"
            )
        if not base_video.exists():
            raise FileNotFoundError(f"缺少数字人母版视频: {base_video}")

        director_plan = _prepare_director_plan(
            srt_path=voice.subtitle_srt_path,
            duration_sec=voice.duration_sec,
            video_cfg=video_cfg,
        )
        choreo_video, action_plan = _prepare_choreographed_base_video(
            srt_path=voice.subtitle_srt_path,
            duration_sec=voice.duration_sec,
            avatar_cfg=avatar_cfg,
            video_cfg=video_cfg,
            output_video=output_video,
            base_video_path=base_video,
            broll_inserts=director_plan.broll_inserts if director_plan else None,
        )
        drive_video = choreo_video if choreo_video is not None else base_video

        cache_root = repo_dir / "results" / "quzhou_cache"
        work_dir = cache_root / f"{script.platform}_{uuid.uuid4().hex[:8]}"
        work_dir.mkdir(parents=True, exist_ok=True)
        infer_cfg = {
            "task_0": {
                "video_path": drive_video.resolve().as_posix(),
                "audio_path": voice.wav_path.resolve().as_posix(),
                "result_name": f"{script.platform}_lipsync.mp4",
            }
        }
        cfg_path = work_dir / "inference.yaml"
        cfg_path.write_text(yaml.safe_dump(infer_cfg, allow_unicode=True), encoding="utf-8")

        version = str(mt_cfg.get("version", "v15"))
        unet_model = str(mt_cfg.get("unet_model_path", "models/musetalkV15/unet.pth"))
        unet_config = str(mt_cfg.get("unet_config", "models/musetalkV15/musetalk.json"))
        whisper_dir = str(mt_cfg.get("whisper_dir", "models/whisper"))
        batch_size = str(mt_cfg.get("batch_size", 4))
        parsing_mode = str(mt_cfg.get("parsing_mode", "jaw"))
        extra_margin = str(mt_cfg.get("extra_margin", 10))

        cmd = [
            str(python_exe),
            "-m",
            "scripts.inference",
            "--inference_config",
            cfg_path.resolve().as_posix(),
            "--result_dir",
            work_dir.resolve().as_posix(),
            "--unet_model_path",
            unet_model,
            "--unet_config",
            unet_config,
            "--whisper_dir",
            whisper_dir,
            "--version",
            version,
            "--batch_size",
            batch_size,
            "--parsing_mode",
            parsing_mode,
            "--extra_margin",
            extra_margin,
            "--saved_coord",
            "--use_saved_coord",
        ]
        if mt_cfg.get("use_float16", True):
            cmd.append("--use_float16")
        env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
        proc = subprocess.run(
            cmd,
            cwd=str(repo_dir),
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        if proc.returncode != 0:
            raise RuntimeError(
                f"MuseTalk 推理失败 (exit={proc.returncode}):\n{proc.stdout[-1200:]}\n{proc.stderr[-1200:]}"
            )

        mp4_files = sorted(work_dir.rglob("*.mp4"), key=lambda p: p.stat().st_mtime, reverse=True)
        if not mp4_files:
            raise RuntimeError(
                f"MuseTalk 执行完成但未在 {work_dir} 找到输出 MP4:\n{proc.stdout[-1200:]}\n{proc.stderr[-1200:]}"
            )
        raw_lipsync = output_video.with_name(f"{script.platform}_lipsync_raw.mp4")
        shutil.copy2(mp4_files[0], raw_lipsync)
        _, plan = compose_platform_video(
            raw_video=raw_lipsync,
            audio_path=voice.audio_path,
            srt_path=voice.subtitle_srt_path,
            output_video=output_video,
            resolution=script.resolution,
            duration_sec=voice.duration_sec,
            video_cfg=video_cfg,
            hud_overlay_path=hud_overlay_path,
            loop_video=False,
            show_waveform=False,
            director_plan=director_plan,
            topic_hint=f"{script.title} {script.cover_headline} {script.spoken_script[:80]}",
        )
        mode_note = (
            "已通过 MuseTalk 1.5 完成多动作真人口型同步，叠加动态景别、实景 B-Roll 画卡、圆角 PiP 及国风闪避配乐"
            if action_plan is not None
            else "已通过 MuseTalk 1.5 完成真人口型同步，叠加动态景别、实景 B-Roll 画卡、圆角 PiP 及国风闪避配乐"
        )
        return AvatarRenderResult(
            provider=self.name,
            video_path=output_video,
            cover_path=cover_path,
            resolution=script.resolution,
            duration_sec=voice.duration_sec,
            mode_note=mode_note,
            metadata={
                "raw_lipsync_video": str(raw_lipsync),
                "drive_base_video": str(drive_video),
                "action_beats": len(action_plan.beats) if action_plan else 0,
                "action_sequence": [b.action_id for b in action_plan.beats] if action_plan else [],
                "broll_count": len(plan.broll_inserts) if plan else 0,
                "camera_beats": len(plan.camera_beats) if plan else 0,
            },
        )


class DittoAvatarEngine:
    """复用蚂蚁集团开源项目 antgroup/ditto-talkinghead（PyTorch 版）进行端到端全脸音频驱动（眉眼+微表情+头姿+口型，适配 8GB 显存）。"""

    name = "ditto"

    def render(
        self,
        script: PlatformScript,
        voice: VoiceSynthesisResult,
        cover_path: Path,
        output_video: Path,
        avatar_cfg: dict[str, Any],
        video_cfg: dict[str, Any],
        hud_overlay_path: Path | None = None,
        base_video_path: Path | None = None,
    ) -> AvatarRenderResult:
        ditto_cfg = avatar_cfg.get("ditto", {})
        repo_dir = Path(ditto_cfg.get("repo_dir", PROJECT_ROOT / "third_party" / "ditto-talkinghead"))
        python_exe = Path(ditto_cfg.get("python_exe", repo_dir / ".venv" / "Scripts" / "python.exe"))
        data_root = Path(ditto_cfg.get("data_root", repo_dir / "checkpoints" / "ditto_pytorch"))
        cfg_pkl = Path(ditto_cfg.get("cfg_pkl", repo_dir / "checkpoints" / "ditto_cfg" / "v0.4_hubert_cfg_pytorch.pkl"))
        runner_script = PROJECT_ROOT / "scripts" / "run_ditto_avatar.py"

        if not repo_dir.exists() or not python_exe.exists():
            raise FileNotFoundError(
                f"未检测到 Ditto TalkingHead 目录或虚拟环境: {repo_dir}。请先运行 scripts/setup_ditto.ps1 部署。"
            )
        if not data_root.exists() or not cfg_pkl.exists():
            raise FileNotFoundError(
                f"未检测到 Ditto PyTorch 权重: {data_root} / {cfg_pkl}。请先运行 scripts/setup_ditto.ps1 下载权重。"
            )

        director_plan = _prepare_director_plan(
            srt_path=voice.subtitle_srt_path,
            duration_sec=voice.duration_sec,
            video_cfg=video_cfg,
        )

        source_mode = str(ditto_cfg.get("source_mode", "video")).strip().lower()
        action_plan: ActionChoreographyPlan | None = None
        if source_mode == "image":
            style = str(avatar_cfg.get("style", "realistic")).strip()
            portraits = avatar_cfg.get("portraits") or {}
            portrait_rel = str(portraits.get(style) or avatar_cfg.get("base_image", "assets/avatar/quyouli_real.png"))
            drive_source = _resolve_asset_path(portrait_rel)
            if not drive_source.exists():
                raise FileNotFoundError(f"缺少数字人基准图: {drive_source}")
        else:
            base_video = base_video_path or _resolve_asset_path(avatar_cfg["base_video"])
            if not base_video.exists():
                raise FileNotFoundError(f"缺少数字人母版视频: {base_video}")
            choreo_video, action_plan = _prepare_choreographed_base_video(
                srt_path=voice.subtitle_srt_path,
                duration_sec=voice.duration_sec,
                avatar_cfg=avatar_cfg,
                video_cfg=video_cfg,
                output_video=output_video,
                base_video_path=base_video,
                broll_inserts=director_plan.broll_inserts if director_plan else None,
            )
            drive_source = choreo_video if choreo_video is not None else base_video

        raw_lipsync = output_video.with_name(f"{script.platform}_lipsync_raw.mp4")
        emo_val = ditto_cfg.get("emo", [3, 4])
        emo_arg = json.dumps(emo_val) if isinstance(emo_val, (list, tuple)) else str(emo_val)
        drive_eye_val = ditto_cfg.get("drive_eye", True)
        if isinstance(drive_eye_val, bool):
            drive_eye_arg = "true" if drive_eye_val else "false"
        else:
            drive_eye_arg = str(drive_eye_val or "auto").lower()

        use_d_keys_cfg = ditto_cfg.get("use_d_keys_video" if source_mode != "image" else "use_d_keys_image")

        cmd = [
            str(python_exe),
            str(runner_script.resolve()),
            "--repo-dir",
            str(repo_dir.resolve()),
            "--data-root",
            str(data_root.resolve()),
            "--cfg-pkl",
            str(cfg_pkl.resolve()),
            "--audio-path",
            str(voice.wav_path.resolve()),
            "--source-path",
            str(drive_source.resolve()),
            "--output-path",
            str(raw_lipsync.resolve()),
            "--emo",
            emo_arg,
            "--sampling-timesteps",
            str(int(ditto_cfg.get("sampling_timesteps", 50))),
            "--drive-eye",
            drive_eye_arg,
            "--fade-in",
            str(int(ditto_cfg.get("fade_in", 8))),
            "--fade-out",
            str(int(ditto_cfg.get("fade_out", 8))),
            "--max-size",
            str(int(ditto_cfg.get("max_size", 1280))),
            "--template-n-frames",
            str(int(ditto_cfg.get("template_n_frames", 150) if source_mode != "image" else -1)),
            "--seed",
            str(int(ditto_cfg.get("seed", 1024))),
        ]
        if use_d_keys_cfg:
            cmd.extend(["--use-d-keys", json.dumps(use_d_keys_cfg)])

        env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
        proc = subprocess.run(
            cmd,
            cwd=str(repo_dir),
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        if proc.returncode != 0 or not raw_lipsync.exists():
            raise RuntimeError(
                f"Ditto TalkingHead 推理失败 (exit={proc.returncode}):\n{proc.stdout[-1200:]}\n{proc.stderr[-1200:]}"
            )

        _, plan = compose_platform_video(
            raw_video=raw_lipsync,
            audio_path=voice.audio_path,
            srt_path=voice.subtitle_srt_path,
            output_video=output_video,
            resolution=script.resolution,
            duration_sec=voice.duration_sec,
            video_cfg=video_cfg,
            hud_overlay_path=hud_overlay_path,
            loop_video=False,
            show_waveform=False,
            director_plan=director_plan,
            topic_hint=f"{script.title} {script.cover_headline} {script.spoken_script[:80]}",
        )
        mode_note = (
            "已通过 Ditto TalkingHead 完成全脸音频驱动（眉眼微表情+自然头姿+口型）并融合多动作库、动态景别、实景 B-Roll 与国风闪避配乐"
            if action_plan is not None
            else "已通过 Ditto TalkingHead 完成全脸音频驱动（眉眼微表情+自然头姿+口型），叠加动态景别、实景 B-Roll 与国风闪避配乐"
        )
        return AvatarRenderResult(
            provider=self.name,
            video_path=output_video,
            cover_path=cover_path,
            resolution=script.resolution,
            duration_sec=voice.duration_sec,
            mode_note=mode_note,
            metadata={
                "raw_lipsync_video": str(raw_lipsync),
                "drive_source": str(drive_source),
                "source_mode": source_mode,
                "action_beats": len(action_plan.beats) if action_plan else 0,
                "action_sequence": [b.action_id for b in action_plan.beats] if action_plan else [],
                "broll_count": len(plan.broll_inserts) if plan else 0,
                "camera_beats": len(plan.camera_beats) if plan else 0,
            },
        )


class LiveTalkingPushClient:
    """复用成熟开源项目 lipku/LiveTalking，将文案推送到 24 小时 AI 文旅直播间/景区导览屏。"""

    name = "livetalking"

    def push_script(self, text: str, live_cfg: dict[str, Any]) -> dict[str, Any]:
        api_base = live_cfg["api_base"].rstrip("/")
        payload = {
            "text": text,
            "type": "echo",
            "interrupt": False,
            "sessionid": int(live_cfg.get("session_id", 0)),
        }
        resp = httpx.post(f"{api_base}/human", json=payload, timeout=20.0)
        resp.raise_for_status()
        return {"status_code": resp.status_code, "response": resp.text}


class CommercialWebhookAvatarEngine:
    """通用商业数字人 API 适配器（可对接蝉镜/HeyGen/即梦/火山引擎等）。"""

    name = "commercial_webhook"

    def render(
        self,
        script: PlatformScript,
        voice: VoiceSynthesisResult,
        cover_path: Path,
        output_video: Path,
        avatar_cfg: dict[str, Any],
        video_cfg: dict[str, Any],
        hud_overlay_path: Path | None = None,
        base_video_path: Path | None = None,
    ) -> AvatarRenderResult:
        web_cfg = avatar_cfg["commercial_webhook"]
        endpoint = web_cfg.get("endpoint", "").strip()
        if not endpoint:
            raise ValueError("请在 config/runtime.yaml 的 avatar.commercial_webhook.endpoint 填入接口地址")
        api_key = os.getenv(web_cfg.get("api_key_env", "DIGITAL_HUMAN_API_KEY"), "")
        headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
        resp = httpx.post(
            endpoint,
            headers=headers,
            json={
                "platform": script.platform,
                "resolution": script.resolution,
                "script": script.spoken_script,
                "audio_path": str(voice.wav_path),
            },
            timeout=120.0,
        )
        resp.raise_for_status()
        data = resp.json()
        video_url = data.get("video_url")
        if not video_url:
            raise RuntimeError(f"商业数字人接口未返回 video_url: {data}")
        raw_mp4 = output_video.with_name(f"_raw_{output_video.name}")
        raw_mp4.write_bytes(httpx.get(video_url, timeout=180.0).content)
        _, plan = compose_platform_video(
            raw_video=raw_mp4,
            audio_path=voice.audio_path,
            srt_path=voice.subtitle_srt_path,
            output_video=output_video,
            resolution=script.resolution,
            duration_sec=voice.duration_sec,
            video_cfg=video_cfg,
            hud_overlay_path=hud_overlay_path,
            loop_video=False,
            show_waveform=False,
        )
        return AvatarRenderResult(
            provider=self.name,
            video_path=output_video,
            cover_path=cover_path,
            resolution=script.resolution,
            duration_sec=voice.duration_sec,
            mode_note="已通过商业数字人 Webhook API 生成视频并叠加动态景别与实景混剪",
            metadata={
                "broll_count": len(plan.broll_inserts) if plan else 0,
                "camera_beats": len(plan.camera_beats) if plan else 0,
            },
        )


def get_avatar_engine(provider: str):
    registry = {
        "wav2lip": Wav2LipAvatarEngine(),
        "local_preview": LocalPreviewAvatarEngine(),
        "duix_avatar": DuixAvatarEngine(),
        "musetalk": MuseTalkAvatarEngine(),
        "ditto": DittoAvatarEngine(),
        "commercial_webhook": CommercialWebhookAvatarEngine(),
    }
    if provider not in registry:
        raise ValueError(f"不支持的数字人视频引擎: {provider}，可选: {', '.join(registry.keys())}")
    return registry[provider]
