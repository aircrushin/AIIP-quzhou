"""HTTP route handlers for Volcengine FlowAct-R1 real-time interactive digital human endpoints."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from pydantic import SecretStr

from quzhou_ip.engines import volc_live
from quzhou_ip.errors import ServiceError
from quzhou_ip.server.context import BaseStudioHandler, StudioContext
from quzhou_ip.studio_ai import StudioAI, _complete

VOLC_PATHS = frozenset({
    '/local/chat/volc-config',
    '/local/chat/volc-session',
    '/local/chat/volc-chat',
    '/local/chat/volc-speak',
    '/local/chat/volc-prompt',
    '/local/chat/volc-stop',
    '/local/chat/volc-status',
    '/local/chat/volc-close',
})


def _credentials(ctx: StudioContext) -> volc_live.VolcLiveCredentials:
    return volc_live.VolcLiveCredentials(**ctx.provider_settings.get_volc_credentials())


def _tts_options(ctx: StudioContext) -> volc_live.TtsOptions:
    saved = ctx.provider_settings.load()
    host = 'https://api.minimaxi.com' if saved.region == 'cn' else 'https://api.minimax.io'
    return volc_live.TtsOptions(minimax_key=saved.minimax_key, minimax_host=host)


def _session_id(payload: Any) -> str:
    if not isinstance(payload, dict):
        raise ServiceError('请检查实时会话参数。')
    session_id = str(payload.get('session_id') or '').strip()
    if not session_id:
        raise ServiceError('缺少实时会话 ID，请重新开始对话。')
    return session_id


def _ai_config(payload: dict[str, Any]) -> StudioAI:
    ai = payload.get('ai') if isinstance(payload.get('ai'), dict) else {}
    try:
        cfg = StudioAI(
            copy_provider=str(ai.get('copy_provider') or 'template'),
            copy_key=SecretStr(str(ai.get('copy_key') or '')),
            copy_api=str(ai.get('copy_api') or ''),
            openrouter_key=SecretStr(str(ai.get('openrouter_key') or '')),
            copy_model=str(ai.get('copy_model') or ''),
        )
        cfg.copy_target()
    except ServiceError:
        raise
    except Exception:
        raise ServiceError('请先在设置中配置对话模型（文案服务），实时对话才能作答。') from None
    return cfg


def handle_volc(handler: BaseStudioHandler, ctx: StudioContext, path: str, payload: Any) -> bool:
    if path == '/local/chat/volc-config':
        creds = _credentials(ctx)
        handler.send_json({
            'configured': creds.configured,
            'missing': creds.missing_labels(),
            'wss_token': volc_live.generate_wss_token(
                creds.access_key_id, creds.secret_access_key, sts_token=creds.sts_token,
            ) if creds.access_key_id and creds.secret_access_key else '',
            'avatar_image_url': creds.role_url,
            'default_system_prompt': volc_live.build_quyouli_system_prompt(ctx.root),
            'portraits': volc_live.available_portraits(ctx.root),
            'action_prompts': list(volc_live.ACTION_PROMPTS),
            'defaults': {'avatar_type': volc_live.AVATAR_TYPE, 'output': '480P@25fps'},
        })
        return True

    if path == '/local/chat/volc-session':
        handler.send_json(volc_live.create_live_session(_credentials(ctx)))
        return True

    if path == '/local/chat/volc-chat':
        if not isinstance(payload, dict):
            raise ServiceError('请检查实时会话参数。')
        text = str(payload.get('text') or '').strip()
        if not text:
            raise ServiceError('请输入要对「衢有礼」说的话。')
        session = volc_live.get_live_session(_session_id(payload))
        ai_cfg = _ai_config(payload)
        reply = volc_live.chat_with_session(
            session,
            complete_fn=lambda prompt: _complete(ai_cfg, prompt),
            system_prompt=str(payload.get('system_prompt') or volc_live.build_quyouli_system_prompt(ctx.root)),
            user_text=text[:1000],
            root=Path(ctx.root),
            tts=_tts_options(ctx),
        )
        handler.send_json({'reply': reply, 'speaking': True})
        return True

    if path == '/local/chat/volc-speak':
        if not isinstance(payload, dict):
            raise ServiceError('请检查实时会话参数。')
        text = str(payload.get('text') or '').strip()
        if not text:
            raise ServiceError('缺少要播报的文本。')
        session = volc_live.get_live_session(_session_id(payload))
        volc_live.speak_with_session(
            session,
            text=text[:1000],
            root=Path(ctx.root),
            tts=_tts_options(ctx),
            prompt=str(payload['prompt']) if payload.get('prompt') else None,
        )
        handler.send_json({'speaking': True})
        return True

    if path == '/local/chat/volc-prompt':
        if not isinstance(payload, dict):
            raise ServiceError('请检查实时会话参数。')
        prompt = str(payload.get('prompt') or '').strip()
        if prompt not in volc_live.ACTION_PROMPTS:
            raise ServiceError('不支持的动作提示词。')
        volc_live.get_live_session(_session_id(payload)).send_prompt(prompt)
        handler.send_json({'ok': True})
        return True

    if path == '/local/chat/volc-stop':
        volc_live.get_live_session(_session_id(payload)).stop_audio()
        handler.send_json({'speaking': False})
        return True

    if path == '/local/chat/volc-status':
        handler.send_json(volc_live.get_live_session(_session_id(payload)).status())
        return True

    if path == '/local/chat/volc-close':
        volc_live.close_live_session(_session_id(payload))
        handler.send_json({'ok': True})
        return True

    return False
