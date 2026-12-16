"""Image-to-video providers. Submit once, poll with a deadline, then fetch without API headers."""
from __future__ import annotations

import base64
import hmac
import io
import json
import time
from pathlib import Path
from typing import TYPE_CHECKING, Any
from urllib.parse import quote

import httpx
from PIL import Image

from quzhou_ip.errors import ServiceError

if TYPE_CHECKING:
    from quzhou_ip.studio_ai import StudioAI

KLING = 'https://api-beijing.klingai.com/v1/videos/image2video'
ARK = 'https://ark.cn-beijing.volces.com/api/v3/contents/generations/tasks'
PROVIDERS = {'minimax': 'MiniMax', 'kling': '可灵', 'seedance': 'Seedance'}


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode().rstrip('=')


def _kling_token(cfg: StudioAI) -> str:
    now = int(time.time())
    claims = {'iss': cfg.kling_access.get_secret_value(), 'nbf': now - 5, 'exp': now + 1800}
    header = _b64(b'{"alg":"HS256","typ":"JWT"}')
    body = header + '.' + _b64(json.dumps(claims).encode())
    signature = hmac.digest(cfg.kling_secret.get_secret_value().encode(), body.encode(), 'sha256')
    return body + '.' + _b64(signature)


def _portrait(path: Path) -> str:
    with Image.open(path) as image:
        image.thumbnail((1536, 1536))
        buf = io.BytesIO()
        image.convert('RGB').save(buf, 'JPEG', quality=93)
    return base64.b64encode(buf.getvalue()).decode()


def generate_clip(provider: str, cfg: StudioAI, portrait: Path, title: str, output: Path, *,
                  landscape: bool = False) -> None:
    name = PROVIDERS[provider]
    image = _portrait(portrait)
    uri = 'data:image/jpeg;base64,' + image
    prompt = ('保持首帧人物的五官、衣着和背景。衢州文旅推荐官面向镜头，微笑作揖，'
              '自然眨眼，缓慢抬手引荐，回到起始姿态。固定机位，不添加文字。主题：' + title[:120])
    if landscape:
        prompt = ('衢州文旅纪录片，严格保持首帧的地形、建筑轮廓、招牌文字和光线，单镜头平稳缓推。'
                  '仅让已有的树叶、水面、行人自然微动，不添加人物、建筑、烟花、字幕或标志。')
    mm = cfg.minimax_host + '/v1'

    def request(url: str, payload: dict | None = None, **params: str) -> dict[str, Any]:
        if provider == 'kling':
            token = _kling_token(cfg)
        else:
            token = (cfg.ark_key if provider == 'seedance' else cfg.minimax_key).get_secret_value()
        headers = {'Authorization': f'Bearer {token}'}
        response = (client.post(url, headers=headers, json=payload) if payload is not None
                    else client.get(url, headers=headers, params=params))
        response.raise_for_status()
        data = response.json()
        code = (data.get('base_resp') or {}).get('status_code', data.get('code', 0))
        if code not in (0, '0') or data.get('error'):
            detail = f'（{code}）' if type(code) is int else ''
            raise ServiceError(f'{name} 拒绝视频请求{detail}，请检查模型、权限和余额。')
        return data

    try:
        with httpx.Client(timeout=90) as client:
            if provider == 'minimax':
                task = request(mm + '/video_generation', {'model': cfg.video_model, 'prompt': prompt,
                               'first_frame_image': uri, 'duration': 6, 'resolution': '768P'})['task_id']
            elif provider == 'kling':
                task = request(KLING, {'model_name': cfg.video_model, 'image': image, 'prompt': prompt,
                               'duration': '5', 'mode': 'std'})['data']['task_id']
            else:
                task = request(ARK, {'model': cfg.video_model, 'content': [
                    {'type': 'text', 'text': prompt},
                    {'type': 'image_url', 'image_url': {'url': uri}, 'role': 'first_frame'},
                ]})['id']
            if not task:
                raise ValueError
            path = '/' + quote(str(task), safe='')
            deadline = time.monotonic() + 1200
            while time.monotonic() < deadline:
                if provider == 'minimax':
                    result = request(mm + '/query/video_generation', task_id=str(task))
                    state = result['status'].lower()
                    if state == 'success':
                        url = request(mm + '/files/retrieve', file_id=str(result['file_id']))['file']['download_url']
                        break
                elif provider == 'kling':
                    result = request(KLING + path)['data']
                    state = result['task_status'].lower()
                    if state == 'succeed':
                        url = result['task_result']['videos'][0]['url']
                        break
                else:
                    result = request(ARK + path)
                    state = result['status'].lower()
                    if state == 'succeeded':
                        url = result['content']['video_url']
                        break
                if state not in ('preparing', 'queueing', 'queued', 'pending', 'submitted', 'processing', 'running'):
                    raise ServiceError(f'{name} 视频生成失败，请在服务商控制台查看任务。')
                time.sleep(8)
            else:
                raise ServiceError(f'{name} 生成超过 20 分钟，请先核对云端任务，避免重复计费。')
            if not url.startswith('https://'):
                raise ValueError
            with client.stream('GET', url) as response:
                response.raise_for_status()
                with output.open('wb') as target:
                    for chunk in response.iter_bytes():
                        if target.tell() + len(chunk) > 256 * 1024 * 1024:
                            raise ServiceError('视频素材超过 256 MB。')
                        target.write(chunk)
            with output.open('rb') as clip:
                if clip.read(12)[4:8] != b'ftyp':
                    raise ValueError
    except httpx.HTTPStatusError as exc:
        raise ServiceError(f'{name} 视频请求失败（HTTP {exc.response.status_code}），请检查密钥和模型权限。') from None
    except httpx.HTTPError:
        raise ServiceError(f'{name} 网络异常，请先核对云端任务状态。') from None
    except (ValueError, KeyError, TypeError, AttributeError, IndexError):
        raise ServiceError(f'{name} 未返回有效任务或 MP4 素材。') from None
