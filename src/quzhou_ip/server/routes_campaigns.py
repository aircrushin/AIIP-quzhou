"""HTTP route handlers for overview, campaigns, jobs, storyboard, plan, generate, and carousel."""
from __future__ import annotations

import io
import os
import re
import urllib.parse
import zipfile
from http import HTTPStatus
from typing import Any

from pydantic import ValidationError

from quzhou_ip import studio_draft
from quzhou_ip.copy_catalog import catalog
from quzhou_ip.engines.xhs_carousel import load_carousel_slides
from quzhou_ip.pipeline import generate_campaign_xhs_carousel
from quzhou_ip.server.context import BaseStudioHandler, StudioContext
from quzhou_ip.server.store import (
    build_overview_payload,
    load_campaign_detail,
    serialize_carousel_slides,
    trash_campaign,
)
from quzhou_ip.storyboard import BoardRequest
from quzhou_ip.studio_ai import ServiceError


def handle_get(handler: BaseStudioHandler, ctx: StudioContext, parsed: urllib.parse.ParseResult) -> bool:
    path = parsed.path
    if path == '/api/copy-providers':
        handler.send_json(catalog.get(refresh=urllib.parse.parse_qs(parsed.query).get('refresh') == ['1']))
        return True

    if path == "/api/overview":
        overview = build_overview_payload(root=ctx.root)
        chat_allowed = handler.local_chat_allowed()
        overview['capabilities'].update(
            local_chat=chat_allowed,
            chat_preview=chat_allowed,
            chat_stream=chat_allowed,
            chat_workspace=chat_allowed,
            chat_history=chat_allowed,
            chat_history_dir=ctx.history_store.relative_root() if chat_allowed else '',
            desktop_app=os.environ.get('QUZHOU_DESKTOP_APP') == '1',
            workspace_name=ctx.root.name if chat_allowed else '',
        )
        handler.send_json(overview)
        return True

    if path == "/api/health":
        handler.send_json(
            {
                "status": "ok",
                "active_jobs": ctx.job_manager.active_count(),
                "token_required": bool(ctx.studio_token),
                "desktop_app": os.environ.get("QUZHOU_DESKTOP_APP") == "1",
            }
        )
        return True

    carousel_zip_match = re.fullmatch(r"/api/campaigns/([A-Za-z0-9_.-]+)/carousel\.zip", path)
    if carousel_zip_match:
        cid = carousel_zip_match.group(1)
        qs = urllib.parse.parse_qs(parsed.query)
        platform = (qs.get("platform") or ["xiaohongshu"])[0]
        if not re.fullmatch(r"[a-z0-9_]{1,32}", platform):
            handler.send_json({"error": "平台参数无效"}, status=HTTPStatus.BAD_REQUEST)
            return True
        output_root = (ctx.root / "output").resolve()
        cdir = (output_root / cid).resolve()
        if not cdir.is_relative_to(output_root) or cdir == output_root:
            handler.send_json({"error": "Campaign not found"}, status=HTTPStatus.NOT_FOUND)
            return True
        slides = load_carousel_slides(cdir / "media" / platform / "carousel")
        if not slides:
            handler.send_json({"error": "该作品暂未生成小红书套图"}, status=HTTPStatus.NOT_FOUND)
            return True
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            for slide in slides:
                safe_label = re.sub(r"[^\w一-鿿-]+", "", slide["label"]) or f"slide{slide['index']}"
                arcname = f"{slide['index']:02d}_{safe_label}.png"
                zf.write(slide["file_path"], arcname=arcname)
            copy_md = cdir / "publish_bundle" / platform / "copywriting.md"
            if copy_md.is_file():
                zf.write(copy_md, arcname="小红书发布文案.md")
        payload_bytes = buf.getvalue()
        filename = f"{cid}_{platform}_carousel.zip"
        handler.send_response(HTTPStatus.OK)
        handler.send_header("Content-Type", "application/zip")
        handler.send_header("Content-Disposition", f'attachment; filename="{filename}"')
        handler.send_header("Content-Length", str(len(payload_bytes)))
        handler.send_cors_headers()
        handler.end_headers()
        handler.wfile.write(payload_bytes)
        return True

    if path.startswith("/api/campaigns/"):
        cid = path[len("/api/campaigns/"):].strip("/")
        detail = load_campaign_detail(cid, root=ctx.root)
        if detail is None:
            handler.send_json({"error": "Campaign not found"}, status=HTTPStatus.NOT_FOUND)
        else:
            handler.send_json(detail)
        return True

    if path.startswith("/api/jobs/"):
        jid = path[len("/api/jobs/"):].strip("/")
        job = ctx.job_manager.get_job(jid)
        if job is None:
            handler.send_json({"error": "Job not found"}, status=HTTPStatus.NOT_FOUND)
        else:
            handler.send_json(job)
        return True

    return False


def handle_delete(handler: BaseStudioHandler, ctx: StudioContext) -> None:
    if not handler.local_chat_allowed():
        handler.send_json({'error': '仅限本地工坊删除作品'}, 403)
        return
    match = re.fullmatch(r'/api/campaigns/([^/]+)', handler.path)
    if not match:
        handler.send_json({'error': '路径无效'}, 404)
        return
    try:
        trash_campaign(ctx.root, match[1])
    except FileNotFoundError:
        handler.send_json({'error': '作品不存在'}, 404)
    except OSError:
        handler.send_json({'error': '无法移动作品，请检查目录权限'}, 500)
    else:
        handler.send_json({'deleted': True})


def handle_post(handler: BaseStudioHandler, ctx: StudioContext, path: str, payload: Any) -> bool:
    if path == '/api/storyboard':
        if not isinstance(payload, dict) or not handler.is_authorized(payload):
            handler.send_json({'error': '需要有效的生成口令'}, status=HTTPStatus.UNAUTHORIZED)
            return True
        try:
            if payload.get('operation') == 'speech' and handler.can_use_saved_keys():
                payload = ctx.provider_settings.use_minimax(payload)
            request = BoardRequest.model_validate({k: v for k, v in payload.items() if k != 'token'})
        except ServiceError as exc:
            handler.send_json({'error': str(exc)}, HTTPStatus.BAD_REQUEST)
            return True
        except ValidationError:
            handler.send_json({'error': '分镜参数无效，请检查台词和所选镜头。'}, status=HTTPStatus.BAD_REQUEST)
            return True
        handler.send_json(ctx.job_manager.start_board(request), status=HTTPStatus.ACCEPTED)
        return True

    if path == '/api/plan':
        if not isinstance(payload, dict) or not handler.is_authorized(payload):
            handler.send_json({'error': '请检查工坊生成口令。'}, HTTPStatus.UNAUTHORIZED)
            return True
        try:
            handler.send_json(studio_draft.plan(payload, ctx.root))
        except ServiceError as exc:
            handler.send_json({'error': str(exc)}, HTTPStatus.BAD_REQUEST)
        return True

    if path == "/api/generate":
        if not handler.is_authorized(payload):
            handler.send_json({"error": "需要有效的生成口令 (X-Studio-Token)"}, status=HTTPStatus.UNAUTHORIZED)
            return True
        try:
            if isinstance(payload, dict) and handler.can_use_saved_keys():
                payload = ctx.provider_settings.use_minimax(payload)
            job = ctx.job_manager.start_generate(payload)
        except ServiceError as exc:
            handler.send_json({'error': str(exc)}, status=HTTPStatus.BAD_REQUEST)
            return True
        handler.send_json(job, status=HTTPStatus.ACCEPTED)
        return True

    if path == "/api/xiaohongshu-cards":
        if not isinstance(payload, dict) or not handler.is_authorized(payload):
            handler.send_json({"error": "需要有效的生成口令 (X-Studio-Token)"}, status=HTTPStatus.UNAUTHORIZED)
            return True
        cid = payload.get("campaign_id")
        if not isinstance(cid, str) or not re.fullmatch(r"[A-Za-z0-9_.-]{1,160}", cid):
            handler.send_json({"error": "作品批次编号无效。"}, status=HTTPStatus.BAD_REQUEST)
            return True
        if not ctx.carousel_slot.acquire(blocking=False):
            handler.send_json({"error": "正在绘制另一套小红书图文，请稍后再试。"}, status=HTTPStatus.CONFLICT)
            return True
        try:
            generate_campaign_xhs_carousel(cid, root=ctx.root)
        except FileNotFoundError as exc:
            handler.send_json({"error": str(exc)}, status=HTTPStatus.NOT_FOUND)
        except ValueError as exc:
            handler.send_json({"error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
        except Exception as exc:
            handler.send_json({"error": f"小红书套图生成失败：{exc}"}, status=HTTPStatus.INTERNAL_SERVER_ERROR)
        else:
            slides = serialize_carousel_slides(
                ctx.root / "output" / cid / "media" / "xiaohongshu" / "carousel",
                ctx.root,
            )
            handler.send_json(
                {
                    "campaign_id": cid,
                    "platform": "xiaohongshu",
                    "slides": slides,
                    "zip_url": f"/api/campaigns/{urllib.parse.quote(cid)}/carousel.zip?platform=xiaohongshu"
                    if slides
                    else "",
                }
            )
        finally:
            ctx.carousel_slot.release()
        return True

    if path == "/api/recompose":
        if not handler.is_authorized(payload):
            handler.send_json({"error": "需要有效的生成口令 (X-Studio-Token)"}, status=HTTPStatus.UNAUTHORIZED)
            return True
        job = ctx.job_manager.start_recompose(payload)
        handler.send_json(job, status=HTTPStatus.ACCEPTED)
        return True

    return False
