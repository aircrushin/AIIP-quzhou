"""Request-scoped Studio configuration. No global settings or credentials are modified."""
from __future__ import annotations

import json
import sys
from typing import Literal

import httpx
from pydantic import BaseModel, ConfigDict, SecretStr, ValidationError

from quzhou_ip.models import CampaignPack


class ServiceError(RuntimeError):
    """Only safe, static messages may be exposed through the public job endpoint."""


class StudioAI(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True, str_max_length=2048)
    copy_provider: Literal['openrouter', 'template'] = 'openrouter'
    openrouter_key: SecretStr = SecretStr('')
    copy_model: str = 'openai/gpt-4o-mini'
    minimax_key: SecretStr = SecretStr('')
    region: Literal['cn', 'global'] = 'cn'
    speech_provider: Literal['minimax_speech', 'macos_say'] = 'minimax_speech'
    speech_model: str = 'speech-2.8-hd'
    video_model: str = ''
    kling_access: SecretStr = SecretStr('')
    kling_secret: SecretStr = SecretStr('')
    ark_key: SecretStr = SecretStr('')

    @property
    def minimax_host(self) -> str:
        return 'https://api.minimaxi.com' if self.region == 'cn' else 'https://api.minimax.io'

    @classmethod
    def parse_job(cls, data: object, provider: str, skip_video: bool) -> StudioAI:
        try:
            cfg = cls.model_validate(data)
        except ValidationError:
            raise ServiceError('API 设置格式错误，请重新填写。') from None
        if cfg.copy_provider == 'openrouter' and not (cfg.openrouter_key and cfg.copy_model):
            raise ServiceError('请填写 OpenRouter 密钥和模型，或选择内置模板。')
        if skip_video:
            return cfg
        if provider not in ('minimax', 'kling', 'seedance', 'local_preview', 'musetalk'):
            raise ServiceError('请选择支持的视频引擎。')
        if cfg.speech_provider == 'macos_say':
            if sys.platform != 'darwin' or provider != 'local_preview' or cfg.copy_provider != 'template':
                raise ServiceError('Mac 本地模式需要 macOS、内置模板和本地预览引擎。')
            return cfg
        if not (cfg.minimax_key and cfg.speech_model):
            raise ServiceError('请填写 MiniMax 配音密钥和模型。')
        if provider == 'kling' and not (cfg.kling_access and cfg.kling_secret):
            raise ServiceError('请填写可灵 Access Key 和 Secret Key。')
        if provider == 'seedance' and not cfg.ark_key:
            raise ServiceError('请填写火山方舟 API Key。')
        if provider not in ('local_preview', 'musetalk') and not cfg.video_model:
            raise ServiceError('请填写视频模型或接入点 ID。')
        return cfg


def rewrite(pack: CampaignPack, cfg: StudioAI, persona: dict | None = None) -> CampaignPack:
    if cfg.copy_provider == 'template':
        return pack
    fields = ('title', 'spoken_script', 'caption_body')
    drafts = {key: {attr: getattr(script, attr) for attr in fields} for key, script in pack.scripts.items()}
    character = ''
    if persona:
        character = f"语气：{persona['voice']['style']}。性格与行为：{persona['personality']['traits']}。"
    prompt = (
        '你是衢州文旅推荐官「衢有礼」的主编。按平台特点重写标题、口播和发布正文，保留真实地名、美食、'
        '主题与原有篇幅，不编造政策、价格或活动。每个平台都要返回，严格保持输入 JSON 键名与结构，值是非空文本。'
        f'{character}主题：{pack.topic_title}。要求：{pack.compliance_notes}。草稿：{json.dumps(drafts, ensure_ascii=False)}'
    )
    try:
        response = httpx.post('https://openrouter.ai/api/v1/chat/completions', timeout=120,
            headers={'Authorization': f'Bearer {cfg.openrouter_key.get_secret_value()}'},
            json={'model': cfg.copy_model, 'messages': [{'role': 'user', 'content': prompt}],
                  'response_format': {'type': 'json_object'}})
        response.raise_for_status()
        patches = json.loads(response.json()['choices'][0]['message']['content'])
        for key, script in pack.scripts.items():
            for attr in fields:
                text = patches[key][attr]
                if not isinstance(text, str) or not text.strip():
                    raise ValueError
                setattr(script, attr, text.strip())
    except httpx.HTTPStatusError as exc:
        raise ServiceError(f'OpenRouter 请求失败（HTTP {exc.response.status_code}），请检查余额、密钥与模型权限。') from None
    except httpx.HTTPError:
        raise ServiceError('无法连接 OpenRouter，请检查网络。') from None
    except (KeyError, IndexError, TypeError, ValueError):
        raise ServiceError('OpenRouter 未返回完整文案，请检查模型是否支持 JSON 输出。') from None
    return pack
