"""HTTP route handlers for AI live slicer endpoints and multipart upload parsing."""
from __future__ import annotations

from email.parser import BytesParser
from email.policy import default as email_default_policy
from http import HTTPStatus
from typing import Any

from quzhou_ip.live_slicer import (
    MAX_UPLOAD_BYTES,
    analyze_livestream,
    export_live_slices,
    list_live_sources,
    save_uploaded_source,
)
from quzhou_ip.server.context import BaseStudioHandler, StudioContext


def parse_multipart_upload(content_type: str, body: bytes) -> tuple[str, bytes, str | None, str | None]:
    if not content_type or "multipart/form-data" not in content_type.lower():
        raise ValueError("请使用 multipart/form-data 格式上传直播回放视频。")
    header_block = f"Content-Type: {content_type}\r\nMIME-Version: 1.0\r\n\r\n".encode("latin-1", errors="replace")
    msg = BytesParser(policy=email_default_policy).parsebytes(header_block + body)
    if not msg.is_multipart():
        raise ValueError("上传数据格式无效，缺少 multipart 分段。")

    filename = ""
    video_bytes = b""
    srt_text: str | None = None
    title: str | None = None

    for part in msg.iter_parts():
        name = (part.get_param("name", header="content-disposition") or "").strip().lower()
        part_filename = part.get_filename()
        payload = part.get_payload(decode=True) or b""
        if name in ("video", "file"):
            filename = part_filename or "upload.mp4"
            video_bytes = payload
        elif name in ("srt_text", "srt", "subtitle", "subtitles"):
            decoded = payload.decode("utf-8", errors="replace").strip()
            if decoded:
                srt_text = decoded
        elif name == "title":
            decoded = payload.decode("utf-8", errors="replace").strip()
            if decoded:
                title = decoded

    if not video_bytes:
        raise ValueError("请上传直播回放视频文件（MP4/MOV/M4V）。")
    return filename, video_bytes, srt_text, title


_parse_multipart_upload = parse_multipart_upload


def handle_get(handler: BaseStudioHandler, ctx: StudioContext, path: str) -> bool:
    if path == "/api/live-slicer/sources":
        handler.send_json({"sources": list_live_sources(ctx.root)})
        return True
    return False


def handle_upload(handler: BaseStudioHandler, ctx: StudioContext, length: int) -> None:
    if not handler.is_authorized({}):
        handler.send_json({'error': '请检查工坊生成口令。'}, HTTPStatus.UNAUTHORIZED)
        return
    max_body = MAX_UPLOAD_BYTES + 2 * 1024 * 1024
    if length <= 0 or length > max_body:
        handler.send_json(
            {'error': '上传文件大小超出限制（最大 200MB）。'},
            HTTPStatus.REQUEST_ENTITY_TOO_LARGE if length > max_body else HTTPStatus.BAD_REQUEST,
        )
        return
    raw_upload = handler.rfile.read(length)
    try:
        filename, video_bytes, srt_text, title = parse_multipart_upload(
            handler.headers.get("Content-Type", ""),
            raw_upload,
        )
        handler.send_json(
            save_uploaded_source(
                ctx.root,
                filename,
                video_bytes,
                srt_text=srt_text,
                title=title,
            )
        )
    except ValueError as exc:
        handler.send_json({'error': str(exc)}, HTTPStatus.BAD_REQUEST)
    except Exception as exc:
        handler.send_json({'error': f'上传直播回放失败：{exc}'}, HTTPStatus.INTERNAL_SERVER_ERROR)


def handle_post(handler: BaseStudioHandler, ctx: StudioContext, path: str, payload: Any) -> bool:
    if path == "/api/live-slicer/analyze":
        if not isinstance(payload, dict) or not handler.is_authorized(payload):
            handler.send_json({'error': '请检查工坊生成口令。'}, HTTPStatus.UNAUTHORIZED)
            return True
        if payload.get('ai_rerank') == 'model':
            # Saved-on-this-Mac OpenRouter key; only touched when the caller asked for model rerank.
            payload = ctx.provider_settings.use_openrouter(payload)
        try:
            handler.send_json(analyze_livestream(ctx.root, payload))
        except ValueError as exc:
            handler.send_json({'error': str(exc)}, HTTPStatus.BAD_REQUEST)
        except Exception as exc:
            handler.send_json({'error': f'AI 直播切片分析失败：{exc}'}, HTTPStatus.INTERNAL_SERVER_ERROR)
        return True

    if path == "/api/live-slicer/export":
        if not isinstance(payload, dict) or not handler.is_authorized(payload):
            handler.send_json({'error': '请检查工坊生成口令。'}, HTTPStatus.UNAUTHORIZED)
            return True
        if not ctx.live_slicer_export_slot.acquire(blocking=False):
            handler.send_json({'error': '本机正在导出另一批直播切片，请稍后再试。'}, HTTPStatus.CONFLICT)
            return True
        try:
            handler.send_json(export_live_slices(ctx.root, payload))
        except ValueError as exc:
            handler.send_json({'error': str(exc)}, HTTPStatus.BAD_REQUEST)
        except Exception as exc:
            handler.send_json({'error': f'直播切片导出失败：{exc}'}, HTTPStatus.INTERNAL_SERVER_ERROR)
        finally:
            ctx.live_slicer_export_slot.release()
        return True

    return False
