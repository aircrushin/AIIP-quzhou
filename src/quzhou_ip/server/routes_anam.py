"""HTTP route handlers for Anam real-time interactive digital human endpoints."""
from __future__ import annotations

from typing import Any

from quzhou_ip.engines import anam_live
from quzhou_ip.server.context import BaseStudioHandler, StudioContext
from quzhou_ip.studio_ai import ServiceError

ANAM_PATHS = frozenset({
    '/local/chat/anam-config',
    '/local/chat/anam-avatar',
    '/local/chat/anam-session',
})


def handle_anam(handler: BaseStudioHandler, ctx: StudioContext, path: str, payload: Any) -> bool:
    if path == '/local/chat/anam-config':
        key = ctx.provider_settings.get_anam_key()
        config: dict[str, Any] = {
            'configured': key is not None,
            'default_system_prompt': anam_live.build_quyouli_system_prompt(ctx.root),
            'portraits': anam_live.available_portraits(ctx.root),
            'avatars': [],
            'voices': [],
            'llms': [],
            'defaults': {'avatar_id': '', 'voice_id': '', 'llm_id': ''},
        }
        if key:
            config.update(anam_live.fetch_catalog(key))
        handler.send_json(config)
        return True

    if path == '/local/chat/anam-avatar':
        style = str(payload.get('style') or 'realistic') if isinstance(payload, dict) else 'realistic'
        handler.send_json(
            anam_live.create_oneshot_avatar(ctx.provider_settings.require_anam_key(), ctx.root, style),
            201,
        )
        return True

    if path == '/local/chat/anam-session':
        if not isinstance(payload, dict):
            raise ServiceError('请检查实时会话参数。')
        try:
            max_seconds = int(payload.get('max_session_length_seconds') or 180)
        except (TypeError, ValueError):
            max_seconds = 180
        handler.send_json(anam_live.create_session_token(
            ctx.provider_settings.require_anam_key(),
            avatar_id=str(payload.get('avatar_id') or ''),
            voice_id=str(payload.get('voice_id') or ''),
            llm_id=str(payload.get('llm_id') or ''),
            system_prompt=str(payload.get('system_prompt') or anam_live.build_quyouli_system_prompt(ctx.root)),
            max_session_length_seconds=max_seconds,
        ))
        return True

    return False
