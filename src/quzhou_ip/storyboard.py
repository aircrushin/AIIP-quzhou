"""Per-platform shot edits live beside, never inside, the original campaign."""
from __future__ import annotations

import json
import re
import subprocess
import tempfile
import uuid
from pathlib import Path
from typing import Any, Literal

from PIL import Image, ImageDraw, ImageFont, ImageOps
from pydantic import BaseModel, ConfigDict, Field

from quzhou_ip.config_loader import load_action_library, load_broll_library, load_persona, load_runtime
from quzhou_ip.engines.tts_engine import synthesize_voice
from quzhou_ip.studio_ai import ServiceError, StudioAI


class ShotEdit(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    text: str = Field(min_length=1, max_length=60)
    action: str
    scene: str


class BoardRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    campaign_id: str = Field(pattern=r'^[A-Za-z0-9_-][A-Za-z0-9_.-]*$')
    platform: str = Field(pattern=r'^[a-z0-9_]+$')
    revision: int = Field(ge=0)
    operation: Literal['save', 'lock', 'unlock', 'preview', 'speech', 'fill', 'join']
    index: int = Field(default=0, ge=0)
    edit: ShotEdit | None = None
    ai: StudioAI | None = None


def library(root: Path) -> dict[str, Any]:
    persona = load_persona(root)
    return {
        'signature': persona['appearance']['signature_elements'],
        'traits': persona['personality']['traits'],
        'voice_style': persona['voice']['style'],
        'voices': [{'id': key, 'url': f'/files/assets/avatar/voice_auditions/audition_{key}.mp3'}
                   for key in load_runtime(root)['tts']['minimax_speech']['voice_presets']
                   if (root / f'assets/avatar/voice_auditions/audition_{key}.mp3').is_file()],
        'actions': [{'id': a['id'], 'label': a['label'], 'url': '/files/' + a['path'], 'keywords': a['keywords']}
                    for a in load_action_library(root=root) if (root / a['path']).is_file()],
        'scenes': [{'id': s['id'], 'label': s['title'], 'url': '/files/' + s['media'],
                    'keywords': s.get('keywords', []), 'description': s['subtitle'],
                    'category': s.get('category', ''), 'region': s.get('region', ''),
                    'badge': s.get('badge', '')}
                   for s in load_broll_library(root=root) if (root / s['media']).is_file()],
    }


def split_lines(text: str) -> list[str]:
    # Keep punctuation and all of the original dialogue, including long unbroken sentences.
    lines: list[str] = []
    for part in re.split(r'(?<=[。！？；!?\n])', text.strip()):
        while len(part) > 40:
            cut = max(part.rfind(c, 14, 40) for c in '，、,：') + 1 or 40
            lines.append(part[:cut])
            part = part[cut:]
        if not part:
            continue
        if lines and len(lines[-1]) + len(part) <= 26:
            lines[-1] += part
        else:
            lines.append(part)
    return lines


def read_board(directory: Path, script: dict, assets: dict, voice: str) -> dict | None:
    path = directory / 'board.json'
    if path.is_file():
        return json.loads(path.read_text(encoding='utf-8'))
    lines = split_lines(script.get('spoken_script', ''))
    if not lines or not assets['actions'] or not assets['scenes']:
        return None

    def match(items: list[dict], text: str, fallback: str) -> str:
        def score(item: dict) -> int:
            return sum(len(word) for word in item['keywords'] if word in text)
        best = max(items, key=score)
        return best['id'] if score(best) else fallback

    actions, scenes = assets['actions'], assets['scenes']
    scene = match(scenes, script['title'] + script['spoken_script'], scenes[0]['id'])
    shots = []
    for i, text in enumerate(lines):
        scene = match(scenes, text, scene)
        action = match(actions, text, actions[min(1, len(actions)-1)]['id'])
        if i in (0, len(lines) - 1):
            action = actions[0]['id']
        shots.append(dict(text=text, action=action, scene=scene, locked=False, clip='', mode=''))
    return dict(revision=0, shots=shots, voice=voice, movie='')


def _font(size: int) -> ImageFont.FreeTypeFont:
    for name in ('/System/Library/Fonts/STHeiti Medium.ttc', 'C:/Windows/Fonts/msyh.ttc',
                 '/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc', 'NotoSansCJK-Regular.ttc'):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    raise ServiceError('请安装中文字体 Noto Sans CJK 后再生成分镜。')


def _ffmpeg(*args: str, cwd: Path) -> None:
    subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', *args], cwd=cwd, check=True,
                   capture_output=True, timeout=180)


def render_shot(shot: dict, directory: Path, assets: dict, root: Path, size: tuple[int, int],
                voice: str, ai: StudioAI | None) -> str:
    """Compose the real gesture footage over a location still. No lip-sync claim."""
    action = next(a for a in assets['actions'] if a['id'] == shot['action'])
    scene = next(s for s in assets['scenes'] if s['id'] == shot['scene'])
    w, h = size
    text = ' '.join(shot['text'].split())
    with tempfile.TemporaryDirectory(dir=directory) as tmp:
        work = Path(tmp)
        with Image.open(root / scene['url'].removeprefix('/files/')) as image:
            canvas = ImageOps.fit(image.convert('RGB'), size)
        draw = ImageDraw.Draw(canvas, 'RGBA')
        draw.rectangle((0, 0, w, 66), fill=(13, 43, 40, 215))
        draw.text((22, 32), '衢有礼  /  ' + scene['label'], font=_font(23), fill='white', anchor='lm')
        font = _font(25)
        lines = ['']
        for char in text:
            if font.getlength(lines[-1] + char) > w - 48:
                lines.append('')
            lines[-1] += char
        bottom = h - 42 - 35 * len(lines)
        draw.rectangle((0, bottom, w, h), fill=(13, 43, 40, 226))
        for i, line in enumerate(lines):
            draw.text((w//2, bottom + 36 + i*35), line, font=font, anchor='mm', fill='white')
        pw = min(240, (bottom - 106) * 3 // 4) // 6 * 6
        px, py = w-pw-20, bottom-pw*4//3-20
        draw.rectangle((px-3, py-3, w-17, bottom-17), fill='#f7f3ea')
        canvas.save(work / 'scene.png')
        duration = max(3, len(text) / 4.5)
        audio = ['-f', 'lavfi', '-i', 'anullsrc=r=44100:cl=stereo']
        if ai:
            config = load_runtime(root)['tts']
            config['minimax_speech'].update(studio_ai=ai, model=ai.speech_model)
            speech = synthesize_voice(text, work, 'line', config, 'minimax_speech', voice)
            duration, audio = speech.duration_sec, ['-i', str(speech.audio_path)]
        _ffmpeg('-loop', '1', '-i', 'scene.png', '-stream_loop', '-1', '-i',
                str(root / action['url'].removeprefix('/files/')), *audio,
                '-filter_complex', f'[1:v]scale={pw}:{pw*4//3},setsar=1[actor];[0:v][actor]overlay={px}:{py}[v]',
                '-map', '[v]', '-map', '2:a', '-t', str(duration), '-r', '25', '-c:v', 'libx264',
                '-preset', 'veryfast', '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-ar', '44100', '-ac', '2',
                '-movflags', '+faststart', 'clip.mp4', cwd=work)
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
