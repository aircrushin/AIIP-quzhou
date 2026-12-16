"""HTTP route handler for /api/video-cut."""
from __future__ import annotations

from http import HTTPStatus
from typing import Any

from quzhou_ip.server.context import BaseStudioHandler, StudioContext
from quzhou_ip.server.store import safe_rel_url


def validate_request(handler: BaseStudioHandler, length: int) -> bool:
    if (
        not 0 < length <= 4096
        or handler.headers.get_content_type() != 'application/json'
        or handler.headers.get('Sec-Fetch-Site', 'same-origin') not in ('same-origin', 'none')
    ):
        handler.send_json({'error': '剪切请求格式无效。'}, HTTPStatus.BAD_REQUEST)
        return False
    return True


def handle_post(handler: BaseStudioHandler, ctx: StudioContext, payload: Any) -> None:
    from quzhou_ip.video_cut import export_cut

    if not isinstance(payload, dict) or not handler.is_authorized(payload):
        handler.send_json({'error': '请检查工坊生成口令。'}, HTTPStatus.UNAUTHORIZED)
        return
    if not ctx.video_cut_slot.acquire(blocking=False):
        handler.send_json({'error': '本机正在导出另一个剪切版，请稍后再试。'}, HTTPStatus.CONFLICT)
        return
    try:
        movie = export_cut(ctx.root, payload)
    except ValueError as exc:
        handler.send_json({'error': str(exc)}, HTTPStatus.BAD_REQUEST)
    except RuntimeError as exc:
        handler.send_json({'error': str(exc)}, HTTPStatus.INTERNAL_SERVER_ERROR)
    else:
        handler.send_json({'url': safe_rel_url(movie, ctx.root)})
    finally:
        ctx.video_cut_slot.release()
