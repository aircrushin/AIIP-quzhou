"""Optional Sync Labs lip sync for the approved action track. No public uploads required."""
from pathlib import Path
import subprocess
import time
from urllib.parse import quote

import httpx
from pydantic import SecretStr

from quzhou_ip.engines.media_probe import ffprobe_duration as _ffprobe_duration
from quzhou_ip.errors import ServiceError

ENDPOINT = 'https://api.sync.so/v2/generate'


def synchronize(video: Path, audio: Path, output: Path, key: SecretStr, duration: float, *,
                model: str = 'lipsync-2-pro') -> None:
    headers = {'x-api-key': key.get_secret_value()}
    try:
        with httpx.Client(timeout=120) as client:
            with video.open('rb') as frames, audio.open('rb') as voice:
                response = client.post(ENDPOINT, headers=headers, data={'model': model}, files={
                    'video': ('actions.mp4', frames, 'video/mp4'), 'audio': ('voice.wav', voice, 'audio/wav'),
                })
            task = response.raise_for_status().json()['id']
            if not isinstance(task, str) or not task:
                raise ValueError
            deadline = time.monotonic() + 1200
            while time.monotonic() < deadline:
                state = client.get(ENDPOINT + '/' + quote(task, safe=''), headers=headers).raise_for_status().json()
                if state['status'] == 'COMPLETED':
                    url = state['outputUrl']
                    break
                if state['status'] not in ('PENDING', 'PROCESSING', 'QUEUED'):
                    raise ServiceError('Sync 未生成有效口型，请检查人脸可见性与账户权限。')
                time.sleep(6)
            else:
                raise ServiceError('Sync 超过 20 分钟，请先核对服务商任务。')
            if not isinstance(url, str) or not url.startswith('https://'):
                raise ValueError
            with client.stream('GET', url) as download, output.open('wb') as target:
                download.raise_for_status()
                for chunk in download.iter_bytes():
                    if target.tell() + len(chunk) > 512 * 1024 * 1024:
                        raise ValueError
                    target.write(chunk)
            with output.open('rb') as movie:
                if movie.read(12)[4:8] != b'ftyp' or abs(_ffprobe_duration(output) - duration) > .2:
                    raise ValueError
    except httpx.HTTPStatusError as exc:
        raise ServiceError(f'Sync 口型请求失败（HTTP {exc.response.status_code}），请检查权限与余额。') from None
    except (httpx.HTTPError, OSError, subprocess.SubprocessError, KeyError, TypeError, ValueError):
        raise ServiceError('Sync 口型请求异常或返回文件时长不符，请先核对云端任务。') from None
