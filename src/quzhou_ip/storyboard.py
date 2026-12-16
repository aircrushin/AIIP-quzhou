"""Per-platform shot edits live beside, never inside, the original campaign."""
from __future__ import annotations

import json
import subprocess
import tempfile
import uuid
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from quzhou_ip.asset_catalog import ShotEdit, library, read_board, split_lines
from quzhou_ip.config_loader import load_runtime
from quzhou_ip.engines.avatar_engines import compose_platform_video
from quzhou_ip.engines.director import BrollInsert, DirectorPlan
from quzhou_ip.engines.tts_engine import build_proportional_srt, synthesize_voice
from quzhou_ip.errors import ServiceError
from quzhou_ip.studio_ai import StudioAI


class BoardRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    campaign_id: str = Field(pattern=r'^[A-Za-z0-9_-][A-Za-z0-9_.-]*$')
    platform: str = Field(pattern=r'^[a-z0-9_]+$')
    revision: int = Field(ge=0)
    operation: Literal['save', 'lock', 'unlock', 'preview', 'speech', 'fill', 'join']
    index: int = Field(default=0, ge=0)
    edit: ShotEdit | None = None
    ai: StudioAI | None = None


def _ffmpeg(*args: str, cwd: Path) -> None:
    subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', *args], cwd=cwd, check=True,
                   capture_output=True, timeout=180)


def render_shot(shot: dict, directory: Path, assets: dict, root: Path, size: tuple[int, int],
                voice: str, ai: StudioAI | None) -> str:
    """Use the same host / full-frame location cut as the final video, without lip-sync."""
    action = next(a for a in assets['actions'] if a['id'] == shot['action'])
    scene = next(s for s in assets['scenes'] if s['id'] == shot['scene'])
    w, h = size
    text = ' '.join(shot['text'].split())
    with tempfile.TemporaryDirectory(dir=directory) as tmp:
        work = Path(tmp)
        duration = max(3, len(text) / 4.5)
        if ai:
            config = load_runtime(root)['tts']
            config['minimax_speech'].update(studio_ai=ai, model=ai.speech_model)
            speech = synthesize_voice(text, work, 'line', config, 'minimax_speech', voice)
            duration, audio, srt = speech.duration_sec, speech.audio_path, speech.subtitle_srt_path
        else:
            audio, srt = work / 'silence.wav', work / 'line.srt'
            _ffmpeg('-f', 'lavfi', '-i', 'anullsrc=r=44100:cl=stereo', '-t', str(duration), str(audio), cwd=work)
            srt.write_text(build_proportional_srt(text, duration), encoding='utf-8')
        insert = BrollInsert(
            item_id=scene['id'], title=scene['label'], badge=scene.get('badge', ''),
            subtitle=scene['description'], tip='', accent='', motion='zoom_in',
            media_path=root / scene['url'].removeprefix('/files/'), matched_keyword='手选分镜',
            start_sec=min(2.2, duration*.4), end_sec=duration,
        )
        compose_platform_video(
            raw_video=root / action['url'].removeprefix('/files/'), audio_path=audio, srt_path=srt,
            output_video=work / 'clip.mp4', resolution=f'{w}x{h}', duration_sec=duration,
            video_cfg={'fps': 25, 'cinematic_edit': {'audio_design': {'enabled': False}}},
            director_plan=DirectorPlan(duration, 25, broll_inserts=[insert]), loop_video=True, root=root,
        )
        name = uuid.uuid4().hex + '.mp4'
        (work / 'clip.mp4').replace(directory / name)
        return name


def update_board(req: BoardRequest, root: Path) -> dict:
    # Called inside the studio worker lock. Only publish the revision after all files succeed.
    campaign = root / 'output' / req.campaign_id
    directory = campaign / 'media' / req.platform / 'storyboard'
    path = campaign / 'campaign_pack.json'
    if not path.is_file() or not directory.resolve().is_relative_to((root / 'output').resolve()):
        raise ServiceError('批次不存在。')
    pack = json.loads(path.read_text(encoding='utf-8'))
    script = pack['scripts'].get(req.platform)
    if not script or req.platform == 'wechat_mp':
        raise ServiceError('请选择视频平台。')
    assets = library(root)
    board = read_board(directory, script, assets, pack.get('studio_voice', 'warm_bestie'))
    if not board or req.revision != board['revision']:
        raise ServiceError('分镜已更新或素材缺失，请重新加载批次。')
    shots, op = board['shots'], req.operation
    if req.index >= len(shots):
        raise ServiceError('镜头不存在。')
    shot = shots[req.index]
    directory.mkdir(parents=True, exist_ok=True)
    if op in ('lock', 'unlock'):
        shot['locked'] = op == 'lock'
    elif op == 'join':
        if not all(s['clip'] and (directory / s['clip']).is_file() for s in shots):
            raise ServiceError('请先生成所有镜头。')
        with tempfile.TemporaryDirectory(dir=directory) as tmp:
            work = Path(tmp)
            (work / 'list.txt').write_text(''.join(f"file '../{s['clip']}'\n" for s in shots))
            _ffmpeg('-f', 'concat', '-safe', '0', '-i', 'list.txt', '-c', 'copy', '-movflags',
                    '+faststart', 'movie.mp4', cwd=work)
            board['movie'] = uuid.uuid4().hex + '.mp4'
            (work / 'movie.mp4').replace(directory / board['movie'])
    else:
        if op != 'fill':
            if shot['locked']:
                raise ServiceError('镜头已锁定，请先解锁。')
            if not req.edit:
                raise ServiceError('请提供镜头内容。')
            shot.update(req.edit.model_dump(), clip='', mode='')
        if op == 'speech' and not (req.ai and req.ai.minimax_key and req.ai.speech_model):
            raise ServiceError('请先在 API 设置填写 MiniMax 配音密钥和模型。')
        targets = [s for s in shots if not s['locked'] and not s['clip']] if op == 'fill' else [shot]
        w, h = map(int, script['resolution'].lower().split('x'))
        size = (540, round(270*h/w)*2) if h >= w else (round(270*w/h)*2, 540)
        for target in targets:
            for field, group in [('scene', 'scenes'), ('action', 'actions')]:
                if not any(a['id'] == target[field] for a in assets[group]):
                    raise ServiceError('请选择素材库中可用的场景和动作。')
            if op != 'save':
                ai = req.ai if op == 'speech' else None
                target['clip'] = render_shot(target, directory, assets, root, size, board['voice'], ai)
                target['mode'] = 'speech' if ai else 'preview'
        if targets:
            board['movie'] = ''
    board['revision'] += 1
    temp = directory / 'board.tmp'
    temp.write_text(json.dumps(board, ensure_ascii=False, indent=2), encoding='utf-8')
    temp.replace(directory / 'board.json')
    return {'campaign_id': req.campaign_id, 'platform': req.platform}
