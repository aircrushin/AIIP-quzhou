"""Request-scoped Studio configuration. No global settings or credentials are modified."""
from __future__ import annotations

import json
import sys
from typing import Literal

import httpx
from pydantic import BaseModel, Field, ConfigDict, SecretStr, ValidationError

from quzhou_ip.copy_catalog import PINNED, catalog, public_destination
from quzhou_ip.marketing import marketing_brief
from quzhou_ip.models import CampaignPack


class ServiceError(RuntimeError):
    """Only safe, static messages may be exposed through the public job endpoint."""


class StudioAI(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True, str_max_length=2048)
    copy_provider: str = 'openrouter'
    copy_key: SecretStr = SecretStr('')
    copy_api: str = ''  # Echo of the displayed destination, never used as the request URL.
    openrouter_key: SecretStr = SecretStr('')
    copy_model: str = ''
    minimax_key: SecretStr = SecretStr('')
    region: Literal['cn', 'global'] = 'cn'
    speech_provider: Literal['minimax_speech', 'macos_say', 'edge_tts'] = 'minimax_speech'
    edge_rate: int = Field(default=4, ge=-50, le=50)
    edge_pitch: int = Field(default=0, ge=-20, le=20)
    speech_model: str = 'speech-2.8-hd'
    video_model: str = ''
    kling_access: SecretStr = SecretStr('')
    kling_secret: SecretStr = SecretStr('')
    ark_key: SecretStr = SecretStr('')

    @property
    def minimax_host(self) -> str:
        return 'https://api.minimaxi.com' if self.region == 'cn' else 'https://api.minimax.io'

    def copy_target(self) -> tuple[dict, str, str]:
        target = catalog.resolve(self.copy_provider)
        if not target:
            raise ServiceError('未知文案服务，请刷新目录后重新选择。')
        if (self.copy_api or not target['pinned']) and self.copy_api != target['api']:
            raise ServiceError('文案服务地址已变更，请重新选择并确认地址。')
        key = self.copy_key.get_secret_value().strip()
        model = self.copy_model
        if self.copy_provider == 'openrouter' and not key:
            key = self.openrouter_key.get_secret_value().strip()
            if 'copy_model' not in self.model_fields_set:
                model = PINNED['openrouter']['legacy_model']
        if not (key and model):
            raise ServiceError('请填写 OpenRouter 密钥和模型，或选择内置模板。' if self.copy_provider == 'openrouter'
                               else '请填写所选文案服务的密钥和模型。')
        return target, key, model

    @classmethod
    def parse_job(cls, data: object, provider: str, skip_video: bool) -> StudioAI:
        try:
            cfg = cls.model_validate(data)
        except ValidationError:
            raise ServiceError('API 设置格式错误，请重新填写。') from None
        if cfg.copy_provider != 'template':
            cfg.copy_target()
        if skip_video:
            return cfg
        if provider == 'wav2lip' and sys.platform != 'darwin':
            raise ServiceError('Wav2Lip 调优版需要 Mac 的人脸定位服务。')
        if provider not in ('minimax', 'kling', 'seedance', 'local_preview', 'wav2lip', 'musetalk'):
            raise ServiceError('请选择支持的视频引擎。')
        if cfg.speech_provider == 'macos_say':
            if sys.platform != 'darwin' or provider not in ('wav2lip', 'local_preview') or cfg.copy_provider != 'template':
                raise ServiceError('Mac 本地模式需要 macOS、内置模板和本地视频引擎。')
            return cfg
        if provider == 'minimax' and not cfg.minimax_key:
            raise ServiceError('请填写 MiniMax 视频密钥。')
        if cfg.speech_provider == 'minimax_speech' and not (cfg.minimax_key and cfg.speech_model):
            raise ServiceError('请填写 MiniMax 配音密钥和模型。')
        if provider == 'kling' and not (cfg.kling_access and cfg.kling_secret):
            raise ServiceError('请填写可灵 Access Key 和 Secret Key。')
        if provider == 'seedance' and not cfg.ark_key:
            raise ServiceError('请填写火山方舟 API Key。')
        if provider not in ('wav2lip', 'local_preview', 'musetalk') and not cfg.video_model:
            raise ServiceError('请填写视频模型或接入点 ID。')
        return cfg


def _complete(cfg: StudioAI, prompt: str) -> str:
    target, key, model = cfg.copy_target()
    api = target['api']
    if not target['pinned'] and not public_destination(api):
        raise ServiceError('无法确认文案服务的公网地址，请检查网络或更换服务。')
    body = {'model': model, 'messages': [{'role': 'user', 'content': prompt}]}
    if target['protocol'] == 'anthropic':
        response = httpx.post(f'{api}/messages', timeout=120,
                              headers={'x-api-key': key, 'anthropic-version': '2023-06-01'},
                              json={**body, 'max_tokens': 8192})
        response.raise_for_status()
        return ''.join(block['text'] for block in response.json()['content'] if block['type'] == 'text')
    # JSON mode isn't universally supported by compatible providers. Validate output locally.
    response = httpx.post(f'{api}/chat/completions', timeout=120,
                          headers={'Authorization': f'Bearer {key}'}, json=body)
    response.raise_for_status()
    return response.json()['choices'][0]['message']['content']


def rewrite(pack: CampaignPack, cfg: StudioAI, persona: dict | None = None, *, instruction: str = '') -> CampaignPack:
    if cfg.copy_provider == 'template':
        return pack
    fields = ('title', 'spoken_script', 'caption_body')
    if instruction:
        fields += ('cover_headline', 'cover_subheadline')
    drafts = {key: {attr: getattr(script, attr) for attr in fields} for key, script in pack.scripts.items()}
    character = ''
    if persona:
        character = f"语气：{persona['voice']['style']}。性格与行为：{persona['personality']['traits']}。"
    prompt = (
        '你是衢州文旅推荐官「衢有礼」的主编。按平台特点重写标题、口播和发布正文，保留真实地名、美食、'
        '主题与原有篇幅，不编造政策、价格或活动。每个平台都要返回，严格保持输入 JSON 键名与结构，值是非空文本。'
        f'{marketing_brief(pack.scripts)}'
        f'{character}主题：{pack.topic_title}。要求：{pack.compliance_notes}。草稿：{json.dumps(drafts, ensure_ascii=False)}'
    )
    if instruction:
        prompt += f'\n本次仅按这项要求修改，未涉及的字段逐字保留：{instruction}'
    try:
        text = _complete(cfg, prompt + '\n只返回 JSON 对象，不要解释或 Markdown 标记。')
        if not isinstance(text, str):
            raise ValueError
        patches = json.loads(text.strip().removeprefix('```json').removeprefix('```').removesuffix('```'))
        for key in pack.scripts:
            for attr in fields:
                value = patches[key][attr]
                if not isinstance(value, str) or not value.strip():
                    raise ValueError
        for key, script in pack.scripts.items():
            for attr in fields:
                setattr(script, attr, patches[key][attr].strip())
    except httpx.HTTPStatusError as exc:
        raise ServiceError(f'文案请求失败（HTTP {exc.response.status_code}），请检查余额、密钥与模型权限。') from None
    except httpx.HTTPError:
        raise ServiceError('无法连接文案服务，请检查网络。') from None
    except (KeyError, IndexError, TypeError, ValueError):
        raise ServiceError('未返回完整文案，请选择支持 JSON 输出的对话模型。') from None
    return pack
