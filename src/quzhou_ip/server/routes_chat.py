"""HTTP route handlers for /local/chat/* endpoints (chat, SSE streaming, history, settings)."""
from __future__ import annotations

import json
import threading
import time
from typing import Any

from pydantic import ValidationError

from quzhou_ip import harness_history, local_harness, studio_chat
from quzhou_ip.server.context import BaseStudioHandler, StudioContext
from quzhou_ip.server.routes_anam import ANAM_PATHS, handle_anam
from quzhou_ip.studio_ai import ServiceError

LOCAL_CHAT_PATHS = frozenset({
    '/local/chat/provider-settings',
    '/local/chat/status',
    '/local/chat/models',
    '/local/chat/preview',
    '/local/chat/plan',
    '/local/chat/campaign',
    '/local/chat/stream',
    '/local/chat/render',
    '/local/chat/history/list',
    '/local/chat/history/get',
    '/local/chat/history/update',
    '/local/chat/history/delete',
}) | ANAM_PATHS


def _stream_campaign(handler: BaseStudioHandler, ctx: StudioContext, payload: dict[str, Any], plan_campaign: Any) -> None:
    handler.start_sse()
    cancel = threading.Event()
    next_heartbeat = time.monotonic() + 2

    def emit(name: str, data: dict[str, Any]) -> None:
        if not cancel.is_set() and not handler.send_sse(name, data):
            cancel.set()

    def heartbeat() -> None:
        nonlocal next_heartbeat
        if time.monotonic() >= next_heartbeat:
            emit('heartbeat', {})
            next_heartbeat = time.monotonic() + 2

    emit('phase', {'phase': 'preparing'})
    if cancel.is_set():
        return
    try:
        result = plan_campaign(payload, ctx.root, emit=emit, cancel_event=cancel, on_tick=heartbeat)
        emit('done', result)
    except ServiceError as exc:
        emit('error', {'error': str(exc)})
    except Exception:
        emit('error', {'error': '本机起稿未完成，请检查素材或重新检测 CLI。'})


def _stream_chat(
    handler: BaseStudioHandler,
    ctx: StudioContext,
    request: studio_chat.ChatRequest,
    assets: dict[str, Any],
    names: dict[str, dict[str, str]] | None,
    outbound: dict[str, Any] | None,
) -> None:
    handler.start_sse()
    cancel = threading.Event()

    def emit(event: dict[str, Any]) -> None:
        if not handler.send_sse('trace', event):
            cancel.set()

    try:
        result = studio_chat.run_stream(
            request, ctx.root, assets, names, outbound,
            on_event=emit, cancel_event=cancel,
        )
        if not cancel.is_set():
            result = ctx.persist_chat_turn(request, result)
            handler.send_sse('done', result)
    except local_harness.HarnessStreamError as exc:
        if not cancel.is_set():
            handler.send_sse('error', {'error': str(exc), 'trace': exc.trace})
    except ServiceError as exc:
        if not cancel.is_set():
            handler.send_sse('error', {'error': str(exc)})
    except Exception:
        if not cancel.is_set():
            handler.send_sse('error', {'error': '本机编排未完成，请检查素材或重新检测 CLI。'})


def _handle_history(handler: BaseStudioHandler, ctx: StudioContext, path: str, payload: Any) -> bool:
    if path == '/local/chat/history/list':
        provider = payload.get('provider') if isinstance(payload, dict) else None
        handler.send_json(ctx.history_store.list_records(provider or None))
        return True
    if path == '/local/chat/history/get':
        if not isinstance(payload, dict):
            raise harness_history.HarnessHistoryError('缺少历史记录参数。', status=400)
        handler.send_json(ctx.history_store.get_record(payload.get('provider', ''), payload.get('record_id', '')))
        return True
    if path == '/local/chat/history/update':
        if not isinstance(payload, dict):
            raise harness_history.HarnessHistoryError('缺少历史记录参数。', status=400)
        draft_payload = payload.get('draft')
        if draft_payload is not None and not isinstance(draft_payload, dict):
            raise harness_history.HarnessHistoryError('拍摄稿格式无效。', status=400)
        handler.send_json(ctx.history_store.update_record(
            payload.get('provider', ''),
            payload.get('record_id', ''),
            draft=draft_payload,
            title=payload.get('title') if isinstance(payload.get('title'), str) else None,
            platform=payload.get('platform') if isinstance(payload.get('platform'), str) else None,
            cli_session_id=payload.get('cli_session_id') if isinstance(payload.get('cli_session_id'), str) else None,
        ))
        return True
    if path == '/local/chat/history/delete':
        if not isinstance(payload, dict):
            raise harness_history.HarnessHistoryError('缺少历史记录参数。', status=400)
        handler.send_json(ctx.history_store.delete_record(payload.get('provider', ''), payload.get('record_id', '')))
        return True
    return False


def handle_local_chat(handler: BaseStudioHandler, ctx: StudioContext, path: str) -> None:
    if (
        not handler.local_chat_allowed()
        or not handler.headers.get('Origin')
        or handler.headers.get_content_type() != 'application/json'
    ):
        handler.send_json({'error': '对话出片仅限直接打开本机工坊。'}, 403)
        return
    if not handler.is_authorized({}):
        handler.send_json({'error': '请在 API 设置中填写工坊生成口令。'}, 401)
        return
    if path not in LOCAL_CHAT_PATHS:
        handler.send_json({'error': '没有此操作。'}, 404)
        return
    try:
        length = int(handler.headers.get('Content-Length', '0'))
        if path == '/local/chat/campaign':
            limit = 512 * 1024
        elif path == '/local/chat/history/update':
            limit = 256 * 1024
        else:
            limit = 65536
        if not 0 < length <= limit:
            raise ValueError
        payload = json.loads(handler.rfile.read(length).decode('utf-8'))

        if path == '/local/chat/provider-settings':
            try:
                config = ctx.provider_settings.load() if payload == {} else ctx.provider_settings.save(payload)
                handler.send_json(config.status())
            except ValidationError:
                handler.send_json({'error': '请检查服务区和 API Key 格式。'}, 400)
            return
        if path in ANAM_PATHS:
            handle_anam(handler, ctx, path, payload)
            return
        if path == '/local/chat/models':
            handler.send_json(local_harness.all_models())
            return
        if _handle_history(handler, ctx, path, payload):
            return
        if path == '/local/chat/preview':
            request = studio_chat.ChatRequest.model_validate(payload)
            handler.send_json(studio_chat.preview(request, ctx.root))
            return
        if path == '/local/chat/render':
            data = ctx.provider_settings.film_payload(payload)
            schema = studio_chat.BatchRenderRequest if isinstance(data, dict) and 'platforms' in data else studio_chat.RenderRequest
            request = schema.model_validate(data)
            handler.send_json(ctx.job_manager.start_chat_render(request), 202)
            return
        if path == '/local/chat/stream':
            request = studio_chat.ChatRequest.model_validate(payload)
            assets, names, outbound = studio_chat.prepare_stream(
                request, ctx.root, reviewed=handler.headers.get('X-Studio-Reviewed'),
            )
            if not ctx.chat_slot.acquire(blocking=False):
                handler.send_json({'error': '本机正在处理另一条对话，请稍后再试。'}, 409)
                return
            try:
                _stream_chat(handler, ctx, request, assets, names, outbound)
            finally:
                ctx.chat_slot.release()
            return

        if not ctx.chat_slot.acquire(blocking=False):
            handler.send_json({'error': '本机正在处理另一条对话，请稍后再试。'}, 409)
            return
        try:
            if path == '/local/chat/status':
                result: Any = {key: local_harness.status(key) for key in ('claude', 'codex')}
            elif path == '/local/chat/campaign':
                if not isinstance(payload, dict) or 'ai' in payload:
                    raise ServiceError('请检查六端策划请求。')
                from quzhou_ip.claude_campaign import plan_campaign
                if 'text/event-stream' in handler.headers.get('Accept', ''):
                    _stream_campaign(handler, ctx, payload, plan_campaign)
                    return
                result = plan_campaign(payload, ctx.root)
            else:
                chat_req = studio_chat.ChatRequest.model_validate(payload)
                result = studio_chat.plan(
                    chat_req, ctx.root,
                    reviewed=handler.headers.get('X-Studio-Reviewed'),
                )
                result = ctx.persist_chat_turn(chat_req, result)
        finally:
            ctx.chat_slot.release()
        handler.send_json(result)
    except harness_history.HarnessHistoryError as exc:
        handler.send_json({'error': str(exc)}, exc.status)
    except ServiceError as exc:
        handler.send_json({'error': str(exc)}, 400)
    except (ValueError, RecursionError):
        handler.send_json({'error': '请检查平台、片名、分镜和消息长度。'}, 400)
    except (BrokenPipeError, ConnectionResetError):
        return
    except Exception:
        handler.send_json({'error': '本机编排未完成，请检查素材或重新检测 CLI。'}, 500)
