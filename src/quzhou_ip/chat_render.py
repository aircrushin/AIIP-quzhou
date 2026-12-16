"""Render a reviewed draft without re-prompting or re-matching approved scenes."""
from __future__ import annotations

from datetime import datetime
import json
import math
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from typing import Callable
import uuid
import wave

from quzhou_ip.config_loader import (load_action_library, load_broll_library, load_persona,
                                    load_platforms, load_runtime)
from quzhou_ip.engines import cloud_lipsync, cloud_video
from quzhou_ip.asset_catalog import library, resolve_action_clips, resolve_portrait_path
from quzhou_ip.engines.action_choreographer import ActionBeat, ActionChoreographyPlan
from quzhou_ip.engines.avatar_engines import compose_platform_video, drive_wav2lip
from quzhou_ip.engines.director import BrollInsert, DirectorPlan, parse_srt, plan_camera_beats
from quzhou_ip.engines.tts_engine import format_srt_ts, synthesize_voice
from quzhou_ip.engines.visual_renderer import render_platform_cover, render_video_hud_overlay
from quzhou_ip.errors import ServiceError
from quzhou_ip.models import AvatarRenderResult, CampaignPack, PlatformScript, VoiceSynthesisResult
from quzhou_ip.publishers.manifest import (
    export_publish_bundles,
    render_dashboard_html as _render_dashboard_html,
)
from quzhou_ip.studio_ai import StudioAI
from quzhou_ip.studio_chat import RenderRequest, frame_ratio

Progress = Callable[[str], None]


def _voice(req: RenderRequest, folder: Path, progress: Progress, tts: dict) -> tuple[VoiceSynthesisResult, list[float]]:
    wav = folder / f'{req.platform}_voice.wav'
    srt = wav.with_suffix('.srt')
    boundaries = [0.0]
    blocks = []
    rate = 44100 if req.cloud else 16000
    provider = 'minimax_speech' if req.cloud else 'macos_say'
    voice_id = req.cloud.voice if req.cloud else None
    with TemporaryDirectory(dir=folder) as tmp, wave.open(str(wav), 'wb') as track:
        track.setparams((1, 2, rate, 0, 'NONE', 'not compressed'))
        for i, shot in enumerate(req.draft.shots):
            progress(f'小礼配音 · 第 {i+1}/{len(req.draft.shots)} 镜')
            voice = synthesize_voice(shot.text, Path(tmp), 'line', tts, provider, voice_id)
            with wave.open(str(voice.wav_path), 'rb') as part:
                if part.getparams()[:3] != (1, 2, rate) or not 0 < part.getnframes() <= rate * 40:
                    raise ServiceError('语音长度或格式异常，请缩短台词。')
                track.writeframes(part.readframes(part.getnframes()))
            start = boundaries[-1]
            boundaries.append(track.getnframes() / rate)
            for cue in parse_srt(voice.subtitle_srt_path):
                begin, end = format_srt_ts(start + cue.start_sec), format_srt_ts(start + cue.end_sec)
                blocks.append(f'{len(blocks)+1}\n{begin} --> {end}\n{cue.text}\n')
    srt.write_text('\n'.join(blocks), encoding='utf-8')
    return VoiceSynthesisResult(provider=provider, audio_path=wav, wav_path=wav,
                                subtitle_srt_path=srt, duration_sec=boundaries[-1]), boundaries


def _timeline(req: RenderRequest, boundaries: list[float], srt: Path, root: Path) -> tuple[ActionChoreographyPlan, DirectorPlan]:
    clips = resolve_action_clips(load_action_library(root=root), root=root)
    items = {s['id']: s for s in load_broll_library(root=root)}
    actions = ActionChoreographyPlan(boundaries[-1], boundaries[-1], 25, 0)
    director = DirectorPlan(boundaries[-1], 25)
    for shot, start, end in zip(req.draft.shots, boundaries, boundaries[1:]):
        clip, item = clips[shot.action], items[shot.scene]
        actions.beats.append(ActionBeat(clip.action_id, clip.label, clip.role, clip.path, start, end,
                                        end-start, 'approved_storyboard'))
        # Give the host screen time before each location card, especially on the greeting.
        enter = start + min((end-start) * 0.35, 2.2 if not start else 1.2)
        if req.cloud:
            # Give a new location a continuous establishing shot instead of a host flash every line.
            previous = director.broll_inserts[-1] if director.broll_inserts else None
            if previous and previous.item_id != shot.scene and end < boundaries[-1]:
                enter = start
            elif previous:
                enter = start + min(1.8, (end-start)*.45)
        director.broll_inserts.append(BrollInsert(
            item_id=shot.scene, title=item['title'], badge=item.get('badge', '衢州实景'),
            subtitle=item['subtitle'], tip=item.get('tip', ''), accent=item.get('accent', '#E2B466'),
            media_path=root / item['media'], motion=item.get('motion', 'zoom_in'),
            start_sec=enter, end_sec=end, matched_keyword='手选分镜'))
    director.camera_beats = plan_camera_beats(parse_srt(srt), boundaries[-1], director.broll_inserts)
    return actions, director


def _assemble(actions: ActionChoreographyPlan, dest: Path) -> None:
    inputs, filters = [], []
    for i, beat in enumerate(actions.beats):
        # Round cumulative frame positions, not individual durations, to avoid drift.
        frames = max(1, math.ceil(beat.end_sec * 25) - math.ceil(beat.start_sec * 25))
        inputs.extend(['-stream_loop', '-1', '-i', str(beat.clip_path)])
        filters.append(f'[{i}:v]fps=25,trim=end_frame={frames},setpts=PTS-STARTPTS,setsar=1[v{i}]')
    labels = ''.join(f'[v{i}]' for i in range(len(actions.beats)))
    filters.append(f'{labels}concat=n={len(actions.beats)}:v=1:a=0[out]')
    subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', *inputs, '-filter_complex', ';'.join(filters),
                    '-map', '[out]', '-an', '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-preset', 'veryfast',
                    '-crf', '17', str(dest)], check=True, capture_output=True, timeout=300)


def render(req: RenderRequest, root: Path, progress: Progress) -> dict:
    if sys.platform != 'darwin':
        raise ServiceError('短片合成目前仅支持 macOS，请在 Mac 运行工坊。')
    req.draft.check_assets(library(root))
    now = datetime.now()
    cid = f"{now:%Y%m%d_%H%M%S}_chat_{uuid.uuid4().hex[:8]}"
    directory = root / 'output' / cid
    directory.mkdir(parents=True, exist_ok=False)
    try:
        _render_into(req, root, directory, now, progress)
    except Exception as exc:
        shutil.rmtree(directory, ignore_errors=True)
        if req.cloud:
            reason = str(exc) if isinstance(exc, ServiceError) else '请检查本机合成环境与云端任务。'
            raise ServiceError(reason + ' 已提交的请求可能已计费，重试前请核对账单。') from None
        raise
    return {'campaign_id': cid, 'platform': req.platform}


def _render_into(req: RenderRequest, root: Path, directory: Path, now: datetime, progress: Progress) -> None:
    key, draft = req.platform, req.draft
    folder = directory / 'media' / key
    folder.mkdir(parents=True)
    runtime, persona, p = load_runtime(root), load_persona(root), load_platforms(root)[key]
    if req.cloud:
        cfg = StudioAI(copy_provider='template', region=req.cloud.region, minimax_key=req.cloud.minimax_key,
                       video_model=req.cloud.video_model)
        tts = {'minimax_speech': dict(runtime['tts']['minimax_speech'], studio_ai=cfg, pcm_rate=44100,
                                      sample_rate=44100, speed=req.cloud.speed, model=req.cloud.speech_model,
                                      reviewed_shot=True)}
    else:
        tts = {}
    voice, boundaries = _voice(req, folder, progress, tts)
    actions, director = _timeline(req, boundaries, voice.subtitle_srt_path, root)
    spoken = ''.join(s.text for s in draft.shots)
    script = PlatformScript(
        platform=key, platform_label=p['label'], resolution=p['resolution'], aspect_ratio=frame_ratio(p['resolution']),
        title=draft.title, cover_headline=draft.title[:14], cover_subheadline=director.broll_inserts[0].title,
        spoken_script=spoken, caption_body='\n'.join(s.text for s in draft.shots),
        hashtags=['衢有礼', '衢州文旅', '衢州旅行'], cta=draft.shots[-1].text,
        estimated_duration_sec=round(voice.duration_sec), publish_channel=p.get('publish_channel', ''),
        storyboard=[dict(segment=f'第 {i+1} 镜', visual=beat.label, broll=ins.title)
                    for i, (beat, ins) in enumerate(zip(actions.beats, director.broll_inserts))])
    note = ('Wav2Lip 口型版，仅供内部非商业评估' if req.engine == 'wav2lip' else '本机有声预览，不同步口型')
    if req.cloud:
        note = f'{req.cloud.speech_model} 配音 · ' + (f'Sync {req.cloud.sync_model} 口型' if req.cloud.sync_model else '画外音，不同步口型')
        if req.cloud.scenes:
            note += f' · {req.cloud.video_model} AI 动态演绎 {len(req.cloud.scenes)} 处，请核对地标与署名'
    pack = CampaignPack(campaign_id=directory.name, created_at=now.isoformat(timespec='seconds'),
                        topic_id='chat', topic_title=draft.title, persona_name=persona['name'],
                        brand_slogan=persona['brand_slogan'], scripts={key: script},
                        compliance_notes=[note, '发布前核实事实、素材授权及 AI 标识。'])
    progress('制作封面与分镜动作')
    video_cfg = dict(runtime['video'], fps=25, subtitle_font='PingFang SC')
    video_cfg.setdefault('cinematic_edit', {})['enabled'] = True
    browser = video_cfg.get('edge_browser_path', '')
    cover, hud, movie = (folder / f'{key}_{suffix}' for suffix in ('cover.png', 'hud.png', 'final.mp4'))
    render_platform_cover(script, pack.persona_name, pack.brand_slogan, cover, browser,
                          custom_portrait=resolve_portrait_path(runtime['avatar'], 'realistic', root))
    render_video_hud_overlay(script, pack.persona_name, pack.brand_slogan, hud, browser)
    raw = folder / f'{key}_actions.mp4'
    _assemble(actions, raw)
    if req.engine == 'wav2lip':
        progress('本机口型驱动中，可能需要几分钟')
        driven = folder / f'{key}_lipsync_raw.mp4'
        drive_wav2lip(raw, voice, driven, runtime['avatar'])
        raw = driven
    if req.cloud:
        for index, scene in enumerate(req.cloud.scenes, 1):
            shots = [ins for ins in director.broll_inserts if ins.item_id == scene]
            source = shots[0].media_path
            assert source is not None
            progress(f'海螺动态景点 {index}/{len(req.cloud.scenes)} · {shots[0].title}')
            clip = folder / f'cloud_scene_{index}.mp4'
            cloud_video.generate_clip('minimax', cfg, source, '', clip, landscape=True)
            for ins in shots:
                ins.media_path = clip
        if req.cloud.sync_key and req.cloud.sync_model:
            progress('Sync · 同步小礼口型')
            driven = folder / f'{key}_lipsync_raw.mp4'
            cloud_lipsync.synchronize(raw, voice.wav_path, driven, req.cloud.sync_key, voice.duration_sec,
                                     model=req.cloud.sync_model)
            raw = driven
    progress('混合实景、字幕、配乐和人声')
    compose_platform_video(raw_video=raw, audio_path=voice.wav_path, srt_path=voice.subtitle_srt_path,
                           output_video=movie, resolution=script.resolution, duration_sec=voice.duration_sec,
                           video_cfg=video_cfg, hud_overlay_path=hud, director_plan=director,
                           topic_hint=draft.title + spoken[:100], root=root)
    (folder / f'{key}_final_action_plan.json').write_text(json.dumps(actions.to_dict(), ensure_ascii=False), encoding='utf-8')
    board_dir = folder / 'storyboard'
    board_dir.mkdir()
    board = dict(revision=0, shots=[dict(**s.model_dump(), locked=False, clip='', mode='') for s in draft.shots],
                 voice=pack.studio_voice, movie='')
    (board_dir / 'board.json').write_text(json.dumps(board, ensure_ascii=False), encoding='utf-8')
    renders = {key: AvatarRenderResult(provider=req.engine, video_path=movie, cover_path=cover,
                                       resolution=script.resolution, duration_sec=voice.duration_sec, mode_note=note)}
    export_publish_bundles(pack, directory, renders, {key: cover})
    _render_dashboard_html(pack, directory, renders, {key: cover}, root=root)
    # The pack is the history index's commit marker. Never list a half-rendered job.
    tmp = directory / 'campaign_pack.tmp'
    tmp.write_text(pack.model_dump_json(indent=2), encoding='utf-8')
    tmp.replace(directory / 'campaign_pack.json')
