from __future__ import annotations

import copy
from datetime import datetime
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

from jinja2 import Environment, FileSystemLoader, select_autoescape

from quzhou_ip.config_loader import PROJECT_ROOT, default_avatar_provider, load_persona, load_runtime
from quzhou_ip.content_generator import generate_campaign_pack
from quzhou_ip.engines.avatar_engines import (
    LiveTalkingPushClient,
    compose_platform_video,
    get_avatar_engine,
)
from quzhou_ip.studio_ai import StudioAI
from quzhou_ip.engines.cloud_video import PROVIDERS, generate_clip
from quzhou_ip.engines.tts_engine import _convert_to_wav_16k, synthesize_voice
from quzhou_ip.engines.visual_renderer import (
    render_avatar_portrait,
    render_platform_cover,
    render_video_hud_overlay,
)
from quzhou_ip.engines.xhs_carousel import render_xhs_carousel
from quzhou_ip.models import AvatarRenderResult, CampaignPack, VoiceSynthesisResult
from quzhou_ip.publishers.manifest import export_publish_bundles


def _render_dashboard_html(
    pack: CampaignPack,
    campaign_dir: Path,
    renders: dict[str, AvatarRenderResult],
    covers: dict[str, Path],
    carousels: dict[str, list[Path]] | None = None,
    root: Path = PROJECT_ROOT,
) -> Path:
    tpl_dir = root / "src" / "quzhou_ip" / "templates"
    env = Environment(
        loader=FileSystemLoader(str(tpl_dir)),
        autoescape=select_autoescape(["html", "html.j2"]),
    )
    tpl = env.get_template("dashboard.html.j2")
    items = []
    for key, script in pack.scripts.items():
        render = renders.get(key)
        cover = covers.get(key)
        carousel_paths = (carousels or {}).get(key) or []
        items.append(
            {
                "script": script,
                "cover_rel": cover.relative_to(campaign_dir).as_posix() if cover and cover.exists() else "",
                "video_rel": render.video_path.relative_to(campaign_dir).as_posix() if render and render.video_path.exists() else "",
                "carousel_rels": [
                    p.relative_to(campaign_dir).as_posix() for p in carousel_paths if p.exists()
                ],
                "mode_note": render.mode_note if render else "图文/长文渠道（无需口播视频）",
                "duration_sec": round(render.duration_sec, 1) if render else 0,
                "provider": render.provider if render else "text_card",
            }
        )
    html_text = tpl.render(pack=pack, items=items)
    dashboard_path = campaign_dir / "campaign_dashboard.html"
    dashboard_path.write_text(html_text, encoding="utf-8")
    return dashboard_path


def resolve_portrait_path(
    avatar_cfg: dict[str, Any],
    avatar_style: str | None = None,
    root: Path = PROJECT_ROOT,
) -> Path | None:
    portraits = avatar_cfg.get("portraits", {}) or {}
    chosen_style = avatar_style or avatar_cfg.get("style", "realistic")
    candidates: list[str] = []
    if avatar_style and avatar_style in portraits:
        candidates.append(str(portraits[avatar_style]))
    custom_rel = str(avatar_cfg.get("custom_portrait", "")).strip()
    if custom_rel:
        candidates.append(custom_rel)
    if chosen_style in portraits:
        candidates.append(str(portraits[chosen_style]))
    for rel in portraits.values():
        candidates.append(str(rel))
    for rel in candidates:
        if not rel:
            continue
        path = Path(rel)
        resolved = path if path.is_absolute() else (root / path)
        if resolved.exists():
            return resolved
    return None


def resolve_base_video_path(
    avatar_cfg: dict[str, Any],
    avatar_style: str | None = None,
    root: Path = PROJECT_ROOT,
) -> Path | None:
    base_videos = avatar_cfg.get("base_videos", {}) or {}
    chosen_style = avatar_style or avatar_cfg.get("style", "realistic")
    if chosen_style in base_videos:
        rel = str(base_videos[chosen_style] or "").strip()
        if not rel:
            return None
        path = Path(rel)
        resolved = path if path.is_absolute() else (root / path)
        if resolved.exists():
            return resolved
    fallback_rel = str(avatar_cfg.get("base_video", "")).strip()
    if fallback_rel:
        path = Path(fallback_rel)
        resolved = path if path.is_absolute() else (root / path)
        if resolved.exists():
            return resolved
    return None


def run_campaign(
    topic_id: str | None = None,
    custom_brief: str | None = None,
    platforms: list[str] | None = None,
    video_platforms: list[str] | None = None,
    avatar_provider: str | None = None,
    avatar_style: str | None = None,
    tts_provider: str | None = None,
    voice_id: str | None = None,
    skip_video: bool = False,
    cinematic_edit: bool | None = None,
    root: Path = PROJECT_ROOT,
    studio_ai: StudioAI | None = None,
    approved_pack: CampaignPack | None = None,
) -> dict[str, Any]:
    runtime = load_runtime(root=root)
    if studio_ai is not None:
        tts_provider = studio_ai.speech_provider
        if tts_provider == 'edge_tts':
            runtime['tts'].setdefault('edge_tts', {}).update(
                rate=f'{studio_ai.edge_rate:+d}%', pitch=f'{studio_ai.edge_pitch:+d}Hz')
        if tts_provider == 'minimax_speech':
            runtime['tts'][tts_provider].update(studio_ai=studio_ai, model=studio_ai.speech_model)
    elif sys.platform == 'darwin':
        tts_provider = tts_provider or 'macos_say'
    persona = load_persona(root=root)
    pack = approved_pack or generate_campaign_pack(
        topic_id=topic_id,
        custom_brief=custom_brief,
        selected_platforms=platforms,
        studio_ai=studio_ai,
        root=root,
    )

    output_root = root / runtime.get("project", {}).get("output_root", "output")
    campaign_dir = output_root / pack.campaign_id
    campaign_dir.mkdir(parents=True, exist_ok=True)

    if voice_id in runtime.get('tts', {}).get('minimax_speech', {}).get('voice_presets', {}):
        pack.studio_voice = voice_id
    pack_json_path = campaign_dir / "campaign_pack.json"
    pack_json_path.write_text(pack.model_dump_json(indent=2), encoding="utf-8")

    video_cfg = copy.deepcopy(runtime.get("video", {}))
    if sys.platform == 'darwin':
        video_cfg['subtitle_font'] = 'PingFang SC'
    if cinematic_edit is not None:
        video_cfg.setdefault("cinematic_edit", {})["enabled"] = bool(cinematic_edit)
    edge_browser = video_cfg.get(
        "edge_browser_path",
        "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe",
    )

    # 确保资产目录有一张默认 IP 形象立绘供展示与图生视频参考
    avatar_cfg = runtime.get("avatar", {})
    custom_portrait = resolve_portrait_path(avatar_cfg, avatar_style=avatar_style, root=root)
    base_video_path = resolve_base_video_path(avatar_cfg, avatar_style=avatar_style, root=root)
    portrait_path = custom_portrait or (root / avatar_cfg.get("base_image", "assets/avatar/quyouli_portrait.png"))
    if not portrait_path.exists():
        render_avatar_portrait(portrait_path, edge_browser_path=edge_browser)

    covers: dict[str, Path] = {}
    carousels: dict[str, list[Path]] = {}
    renders: dict[str, AvatarRenderResult] = {}

    chosen_avatar = avatar_provider or default_avatar_provider(avatar_cfg)
    cloud = studio_ai is not None and chosen_avatar in PROVIDERS
    avatar_engine = None if skip_video or cloud else get_avatar_engine(chosen_avatar)
    clip = campaign_dir / 'cloud_clip.mp4'
    default_video_targets = set(video_platforms or ["douyin", "xiaohongshu", "shipinhao", "bilibili"])

    for key, script in pack.scripts.items():
        plat_dir = campaign_dir / "media" / key
        plat_dir.mkdir(parents=True, exist_ok=True)
        cover_path = plat_dir / f"{key}_cover.png"
        render_platform_cover(
            script=script,
            persona_name=persona["name"],
            brand_slogan=persona["brand_slogan"],
            output_png=cover_path,
            edge_browser_path=edge_browser,
            custom_portrait=custom_portrait,
        )
        covers[key] = cover_path
        if key == "xiaohongshu":
            carousel_res = render_xhs_carousel(
                pack=pack,
                script=script,
                output_dir=plat_dir / "carousel",
                edge_browser_path=edge_browser,
                portrait_path=portrait_path,
                root=root,
            )
            carousels[key] = [Path(s["path"]) for s in carousel_res["slides"]]

        if skip_video or key not in default_video_targets or key == "wechat_mp":
            continue

        voice = synthesize_voice(
            text=script.spoken_script,
            output_dir=plat_dir,
            stem=f"{key}_voice",
            tts_config=runtime.get("tts", {}),
            provider_override=tts_provider,
            voice_override=voice_id,
        )
        hud_overlay_path = plat_dir / f"{key}_hud.png"
        render_video_hud_overlay(
            script=script,
            persona_name=persona["name"],
            brand_slogan=persona["brand_slogan"],
            output_png=hud_overlay_path,
            edge_browser_path=edge_browser,
        )
        video_path = plat_dir / f"{key}_final.mp4"
        if cloud and studio_ai is not None:
            # A campaign shares one billed shot across all aspect ratios.
            if not clip.exists():
                generate_clip(chosen_avatar, studio_ai, portrait_path, pack.topic_title, clip)
            compose_platform_video(
                raw_video=clip, audio_path=voice.audio_path, srt_path=voice.subtitle_srt_path,
                output_video=video_path, resolution=script.resolution, duration_sec=voice.duration_sec,
                video_cfg=video_cfg, hud_overlay_path=hud_overlay_path, loop_video=True,
                topic_hint=pack.topic_title, root=root,
            )
            renders[key] = AvatarRenderResult(
                provider=chosen_avatar, video_path=video_path, cover_path=cover_path,
                resolution=script.resolution, duration_sec=voice.duration_sec,
                mode_note=f'{PROVIDERS[chosen_avatar]} 图生视频循环混剪，MiniMax 旁白，非口型同步',
                metadata={'model': studio_ai.video_model},
            )
            continue
        assert avatar_engine is not None
        renders[key] = avatar_engine.render(
            script=script,
            voice=voice,
            cover_path=cover_path,
            output_video=video_path,
            avatar_cfg=runtime.get("avatar", {}),
            video_cfg=video_cfg,
            hud_overlay_path=hud_overlay_path,
            base_video_path=base_video_path,
        )

    manifest_path = export_publish_bundles(pack, campaign_dir, renders, covers, carousels=carousels)
    dashboard_path = _render_dashboard_html(pack, campaign_dir, renders, covers, carousels=carousels, root=root)

    return {
        "campaign_id": pack.campaign_id,
        "campaign_dir": str(campaign_dir),
        "pack_json": str(pack_json_path),
        "manifest_json": str(manifest_path),
        "dashboard_html": str(dashboard_path),
        "portrait_png": str(portrait_path),
        "videos": {k: str(v.video_path) for k, v in renders.items()},
        "covers": {k: str(v) for k, v in covers.items()},
        "carousels": {k: [str(p) for p in paths] for k, paths in carousels.items()},
    }


def _probe_media_duration(media_path: Path) -> float:
    proc = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(media_path),
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    return float(proc.stdout.strip())


def recompose_campaign(
    campaign_dir: str | Path,
    out_dir: str | Path | None = None,
    video_platforms: list[str] | None = None,
    cinematic_edit: bool = True,
    redrive_avatar: bool = False,
    avatar_provider: str | None = None,
    root: Path = PROJECT_ROOT,
) -> dict[str, Any]:
    """复用已有高质量配音与字幕，零额外额度重新混剪；开启 redrive_avatar 时使用已选本地引擎驱动多动作库。"""
    src_dir = Path(campaign_dir)
    if not src_dir.is_absolute():
        src_dir = root / src_dir
    pack_path = src_dir / "campaign_pack.json"
    if not pack_path.exists():
        raise FileNotFoundError(f"未找到已有宣发包: {pack_path}")

    pack = CampaignPack.model_validate_json(pack_path.read_text(encoding="utf-8"))
    runtime = load_runtime(root=root)
    persona = load_persona(root=root)
    avatar_cfg = runtime.get("avatar", {})
    video_cfg = copy.deepcopy(runtime.get("video", {}))
    video_cfg.setdefault("cinematic_edit", {})["enabled"] = bool(cinematic_edit)
    edge_browser = video_cfg.get(
        "edge_browser_path",
        "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe",
    )

    now = datetime.now()
    suffix = "actions_cinematic" if redrive_avatar else "cinematic"
    new_campaign_id = f"{now.strftime('%Y%m%d_%H%M%S')}_{pack.topic_id}_{suffix}"
    if out_dir:
        dst_dir = Path(out_dir)
        if not dst_dir.is_absolute():
            dst_dir = root / dst_dir
    else:
        output_root = root / runtime.get("project", {}).get("output_root", "output")
        dst_dir = output_root / new_campaign_id
    dst_dir.mkdir(parents=True, exist_ok=True)

    new_pack = pack.model_copy(
        update={
            "campaign_id": dst_dir.name,
            "created_at": now.isoformat(timespec="seconds"),
        }
    )
    new_pack_path = dst_dir / "campaign_pack.json"
    new_pack_path.write_text(new_pack.model_dump_json(indent=2), encoding="utf-8")

    selected = set(video_platforms) if video_platforms else None
    covers: dict[str, Path] = {}
    carousels: dict[str, list[Path]] = {}
    renders: dict[str, AvatarRenderResult] = {}
    base_video_path = resolve_base_video_path(avatar_cfg, root=root) if redrive_avatar else None
    chosen_redrive_provider = avatar_provider or default_avatar_provider(avatar_cfg)
    redrive_engine = get_avatar_engine(chosen_redrive_provider) if redrive_avatar else None

    source_manifest = src_dir / 'publish_bundle' / 'publish_manifest.json'
    source_providers = {}
    if not redrive_avatar and source_manifest.is_file():
        items = json.loads(source_manifest.read_text(encoding='utf-8')).get('items', [])
        source_providers = {item['platform']: item.get('avatar_provider') for item in items}

    for key, script in new_pack.scripts.items():
        src_plat = src_dir / "media" / key
        dst_plat = dst_dir / "media" / key
        dst_plat.mkdir(parents=True, exist_ok=True)

        src_cover = src_plat / f"{key}_cover.png"
        dst_cover = dst_plat / f"{key}_cover.png"
        if src_cover.exists():
            shutil.copy2(src_cover, dst_cover)
            covers[key] = dst_cover

        src_carousel = src_plat / "carousel"
        dst_carousel = dst_plat / "carousel"
        if src_carousel.is_dir() and any(src_carousel.glob("slide_*.png")):
            shutil.copytree(src_carousel, dst_carousel, dirs_exist_ok=True)
            carousels[key] = sorted(dst_carousel.glob("slide_*.png"))
        elif key == "xiaohongshu":
            portrait_path = resolve_portrait_path(avatar_cfg, root=root)
            carousel_res = render_xhs_carousel(
                pack=new_pack,
                script=script,
                output_dir=dst_carousel,
                edge_browser_path=edge_browser,
                portrait_path=portrait_path,
                root=root,
            )
            carousels[key] = [Path(s["path"]) for s in carousel_res["slides"]]

        if key == "wechat_mp" or (selected is not None and key not in selected):
            continue

        src_raw = src_plat / f"{key}_lipsync_raw.mp4"
        src_audio = src_plat / f"{key}_voice.mp3"
        if not src_audio.exists():
            src_audio = src_plat / f"{key}_voice.wav"
        src_srt = src_plat / f"{key}_voice.srt"
        if not src_audio.exists() or not src_srt.exists():
            continue
        if (not redrive_avatar) and (not src_raw.exists()):
            continue

        dst_audio = dst_plat / src_audio.name
        dst_srt = dst_plat / src_srt.name
        shutil.copy2(src_audio, dst_audio)
        shutil.copy2(src_srt, dst_srt)

        # Re-render the signature: older batches contain a baked-in card layout.
        dst_hud = dst_plat / f"{key}_hud.png"
        render_video_hud_overlay(
            script=script,
            persona_name=persona["name"],
            brand_slogan=persona["brand_slogan"],
            output_png=dst_hud,
            edge_browser_path=edge_browser,
        )

        duration_sec = _probe_media_duration(dst_audio)
        dst_video = dst_plat / f"{key}_final.mp4"
        if redrive_avatar:
            assert redrive_engine is not None
            src_wav = src_plat / f"{key}_voice.wav"
            dst_wav = dst_plat / f"{key}_voice.wav"
            if src_wav.exists():
                shutil.copy2(src_wav, dst_wav)
            else:
                _convert_to_wav_16k(dst_audio, dst_wav)
            voice_obj = VoiceSynthesisResult(
                provider="reused_voice",
                voice_name="reused",
                audio_path=dst_audio,
                wav_path=dst_wav,
                subtitle_srt_path=dst_srt,
                duration_sec=duration_sec,
            )
            renders[key] = redrive_engine.render(
                script=script,
                voice=voice_obj,
                cover_path=dst_cover,
                output_video=dst_video,
                avatar_cfg=avatar_cfg,
                video_cfg=video_cfg,
                hud_overlay_path=dst_hud,
                base_video_path=base_video_path,
            )
            continue

        dst_raw = dst_plat / src_raw.name
        shutil.copy2(src_raw, dst_raw)
        src_action_plan = src_plat / f"{key}_final_action_plan.json"
        dst_action_plan = dst_plat / f"{key}_final_action_plan.json"
        action_beats_count = 0
        action_sequence: list[str] = []
        if src_action_plan.exists():
            shutil.copy2(src_action_plan, dst_action_plan)
            try:
                ap_data = json.loads(dst_action_plan.read_text(encoding="utf-8"))
                beats = ap_data.get("beats") or []
                action_beats_count = len(beats)
                action_sequence = [str(b.get("action_id", "")) for b in beats if b.get("action_id")]
            except Exception:
                pass
        _, plan = compose_platform_video(
            raw_video=dst_raw,
            audio_path=dst_audio,
            srt_path=dst_srt,
            output_video=dst_video,
            resolution=script.resolution,
            duration_sec=duration_sec,
            video_cfg=video_cfg,
            hud_overlay_path=dst_hud,
            loop_video=False,
            show_waveform=False,
            persona_name=persona["name"],
            topic_hint=f"{new_pack.topic_id} {new_pack.topic_title} {script.title}",
            root=root,
        )
        renders[key] = AvatarRenderResult(
            provider=source_providers.get(key) or "reused_lipsync",
            video_path=dst_video,
            cover_path=dst_cover,
            resolution=script.resolution,
            duration_sec=duration_sec,
            mode_note="已复用原批次的口型与配音，升级动态景别、全幅实景、竖排题签 及国风闪避配乐",
            metadata={
                "source_campaign": str(src_dir),
                "raw_lipsync_video": str(dst_raw),
                "broll_count": len(plan.broll_inserts) if plan else 0,
                "camera_beats": len(plan.camera_beats) if plan else 0,
                "action_beats": action_beats_count,
                "action_sequence": action_sequence,
            },
        )

    manifest_path = export_publish_bundles(new_pack, dst_dir, renders, covers, carousels=carousels)
    dashboard_path = _render_dashboard_html(new_pack, dst_dir, renders, covers, carousels=carousels, root=root)

    return {
        "campaign_id": new_pack.campaign_id,
        "campaign_dir": str(dst_dir),
        "pack_json": str(new_pack_path),
        "manifest_json": str(manifest_path),
        "dashboard_html": str(dashboard_path),
        "videos": {k: str(v.video_path) for k, v in renders.items()},
        "covers": {k: str(v) for k, v in covers.items()},
        "carousels": {k: [str(p) for p in paths] for k, paths in carousels.items()},
        "director_summary": {
            k: {
                "broll_count": v.metadata.get("broll_count", 0),
                "camera_beats": v.metadata.get("camera_beats", 0),
                "action_beats": v.metadata.get("action_beats", 0),
                "action_sequence": v.metadata.get("action_sequence", []),
            }
            for k, v in renders.items()
        },
    }


def generate_campaign_xhs_carousel(
    campaign_id: str,
    root: Path = PROJECT_ROOT,
) -> dict[str, Any]:
    """为已有作品批次零额度生成或重绘小红书 3:4 五图种草套图。"""
    if not isinstance(campaign_id, str) or not re.fullmatch(r"[A-Za-z0-9_.-]{1,160}", campaign_id):
        raise ValueError("作品批次编号无效。")
    output_root = (root / "output").resolve()
    campaign_dir = (output_root / campaign_id).resolve()
    if not campaign_dir.is_relative_to(output_root) or campaign_dir == output_root:
        raise ValueError("作品路径无效。")
    pack_path = campaign_dir / "campaign_pack.json"
    if not pack_path.is_file():
        raise FileNotFoundError("未找到该作品批次的文稿数据。")

    pack = CampaignPack.model_validate_json(pack_path.read_text(encoding="utf-8"))
    script = pack.scripts.get("xiaohongshu")
    if script is None:
        raise ValueError("该作品未包含小红书稿件，请先生成六端或小红书批次。")

    runtime = load_runtime(root=root)
    video_cfg = runtime.get("video", {})
    avatar_cfg = runtime.get("avatar", {})
    edge_browser = video_cfg.get(
        "edge_browser_path",
        "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe",
    )
    portrait_path = resolve_portrait_path(avatar_cfg, root=root)
    carousel_dir = campaign_dir / "media" / "xiaohongshu" / "carousel"
    return render_xhs_carousel(
        pack=pack,
        script=script,
        output_dir=carousel_dir,
        edge_browser_path=edge_browser,
        portrait_path=portrait_path,
        root=root,
    )


def push_to_livetalking(text: str, root: Path = PROJECT_ROOT) -> dict[str, Any]:
    runtime = load_runtime(root=root)
    client = LiveTalkingPushClient()
    return client.push_script(text=text, live_cfg=runtime["avatar"]["livetalking"])
