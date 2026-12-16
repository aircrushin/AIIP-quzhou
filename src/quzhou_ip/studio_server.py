from __future__ import annotations

import io
import json
import mimetypes
import os
import re
import signal
import sys
import threading
import time
import urllib.parse
import uuid
import webbrowser
import zipfile
from email.parser import BytesParser
from email.policy import default as email_default_policy
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from quzhou_ip.config_loader import (
    PROJECT_ROOT,
    list_topics,
    load_action_library,
    load_broll_library,
    load_persona,
    load_platforms,
    load_runtime,
    macos_avatar_provider,
)
from quzhou_ip.engines import anam_live
from quzhou_ip.engines.action_choreographer import resolve_action_clips
from quzhou_ip.engines.xhs_carousel import load_carousel_slides
from quzhou_ip.live_slicer import (
    MAX_UPLOAD_BYTES,
    analyze_livestream,
    export_live_slices,
    list_live_sources,
    save_uploaded_source,
)
from quzhou_ip.copy_catalog import catalog
from quzhou_ip import chat_render, finals_showcase, harness_history, local_harness, studio_chat, studio_draft
from quzhou_ip.studio_ai import StudioAI, ServiceError
from quzhou_ip.provider_settings import ProviderSettingsStore
from quzhou_ip.storyboard import BoardRequest, library, read_board, update_board
from pydantic import ValidationError
from quzhou_ip.pipeline import generate_campaign_xhs_carousel, recompose_campaign, run_campaign


class StudioJobManager:
    def __init__(self, root: Path = PROJECT_ROOT) -> None:
        self.root = root
        self._lock = threading.Lock()
        self._gpu_lock = threading.Lock()
        self._jobs: dict[str, dict[str, Any]] = {}

    def start_generate(self, payload: dict[str, Any]) -> dict[str, Any]:
        approved = studio_draft.prepare(payload['draft'], self.root, final=True) if 'draft' in payload else None
        ai = None
        if 'ai' in payload:
            if sys.platform == 'darwin' and not payload.get('avatar_provider'):
                payload['avatar_provider'] = macos_avatar_provider(load_runtime(root=self.root)['avatar'])
            ai = StudioAI.parse_job(payload.pop('ai'), payload.get('avatar_provider'), bool(payload.get('skip_video')))
        job_id = uuid.uuid4().hex[:10]
        queued = self._gpu_lock.locked()
        job = {
            "job_id": job_id,
            "kind": "generate",
            "status": "running",
            "created_at": time.time(),
            "note": "排队中，等待当前本地 GPU 任务完成..." if queued else "正在生成全平台文案、封面、配音与数字人成片...",
            "result": None,
            "error": None,
        }
        with self._lock:
            self._jobs[job_id] = job

        def _worker() -> None:
            try:
                with self._gpu_lock:
                    with self._lock:
                        self._jobs[job_id]["note"] = "正在生成全平台文案、封面、配音与数字人成片..."
                    res = run_campaign(
                        studio_ai=ai,
                        approved_pack=approved,
                        topic_id=payload.get("topic_id") or None,
                        custom_brief=(payload.get("custom_brief") or "").strip() or None,
                        platforms=payload.get("platforms") or None,
                        video_platforms=payload.get("video_platforms") or ["douyin"],
                        avatar_provider=payload.get("avatar_provider") or None,
                        avatar_style=payload.get("avatar_style") or None,
                        tts_provider=payload.get("tts_provider") or None,
                        voice_id=payload.get("voice_id") or None,
                        skip_video=bool(payload.get("skip_video", False)),
                        cinematic_edit=payload.get("cinematic_edit"),
                        root=self.root,
                    )
                with self._lock:
                    self._jobs[job_id]["status"] = "completed"
                    self._jobs[job_id]["note"] = f"生成完成：{res['campaign_id']}"
                    self._jobs[job_id]["result"] = res
            except Exception as exc:
                with self._lock:
                    self._jobs[job_id]["status"] = "failed"
                    self._jobs[job_id]["note"] = "生成失败"
                    self._jobs[job_id]["error"] = (
                        str(exc) if ai is None or isinstance(exc, ServiceError)
                        else '生成失败，请检查本机 Chrome、FFmpeg、素材和引擎配置。'
                    )

        threading.Thread(target=_worker, daemon=True).start()
        return dict(job)

    def start_recompose(self, payload: dict[str, Any]) -> dict[str, Any]:
        job_id = uuid.uuid4().hex[:10]
        campaign_id = str(payload.get("campaign_id", "")).strip()
        redrive = bool(payload.get("redrive_avatar", False))
        queued = self._gpu_lock.locked()
        running_note = (
            "正在零额度重新混剪配乐与实景画卡..."
            if not redrive
            else "正在零额度重新驱动多动作库与混剪..."
        )
        job = {
            "job_id": job_id,
            "kind": "recompose",
            "status": "running",
            "created_at": time.time(),
            "note": "排队中，等待当前本地 GPU 任务完成..." if queued else running_note,
            "result": None,
            "error": None,
        }
        with self._lock:
            self._jobs[job_id] = job

        def _worker() -> None:
            try:
                with self._gpu_lock:
                    with self._lock:
                        self._jobs[job_id]["note"] = running_note
                    src_dir = self.root / "output" / campaign_id
                    res = recompose_campaign(
                        campaign_dir=src_dir,
                        video_platforms=payload.get("video_platforms") or None,
                        cinematic_edit=True,
                        redrive_avatar=redrive,
                        root=self.root,
                    )
                with self._lock:
                    self._jobs[job_id]["status"] = "completed"
                    self._jobs[job_id]["note"] = f"混剪完成：{res['campaign_id']}"
                    self._jobs[job_id]["result"] = res
            except Exception as exc:
                with self._lock:
                    self._jobs[job_id]["status"] = "failed"
                    self._jobs[job_id]["note"] = "混剪失败"
                    self._jobs[job_id]["error"] = str(exc)

        threading.Thread(target=_worker, daemon=True).start()
        return dict(job)

    def start_chat_render(self, req: studio_chat.RenderRequest | studio_chat.BatchRenderRequest) -> dict[str, Any]:
        req.draft.check_assets(library(self.root))
        renders = req.renders() if isinstance(req, studio_chat.BatchRenderRequest) else [req]
        multiple = len(renders) > 1
        labels = load_platforms(self.root) if multiple else {}
        job_id = uuid.uuid4().hex[:10]
        job = dict(job_id=job_id, kind='chat', status='running', created_at=time.time(),
                   note='等待本机渲染…', result=None, error=None)
        with self._lock:
            if any(j['kind'] == 'chat' and j['status'] == 'running' for j in self._jobs.values()):
                raise ServiceError('已有一份对话稿在渲染，请等它完成。')
            self._jobs[job_id] = job

        def progress(note: str) -> None:
            with self._lock:
                job['note'] = note

        def worker() -> None:
            result = None
            failures = []
            with self._gpu_lock:
                for index, render in enumerate(renders, 1):
                    label = labels.get(render.platform, {}).get('label', render.platform)
                    prefix = f'{index}/{len(renders)} · {label}：' if multiple else ''
                    progress(f'{prefix}开始渲染')
                    try:
                        output = chat_render.render(render, self.root, lambda note: progress(prefix + note))
                        if result is None:
                            result = output
                    except Exception as exc:
                        error = str(exc) if isinstance(exc, ServiceError) else '请检查本机 Chrome、FFmpeg、中文语音和素材。草稿仍可修改后重试。'
                        failures.append(f'{label}：{error}' if multiple else error)
            with self._lock:
                if failures:
                    note = (f'已导出 {len(renders) - len(failures)}/{len(renders)} 个平台，成功成片已保存到历史'
                            if multiple else '对话出片失败')
                    job.update(status='failed', note=note, result=result, error='；'.join(failures))
                else:
                    note = f'已导出 {len(renders)} 个平台' if multiple else '小礼的短片已生成'
                    job.update(status='completed', note=note, result=result)

        threading.Thread(target=worker, daemon=True).start()
        return dict(job)

    def start_board(self, request: BoardRequest) -> dict[str, Any]:
        job_id = uuid.uuid4().hex[:10]
        job = dict(job_id=job_id, kind='board', status='running', created_at=time.time(),
                   note='正在处理分镜…', result=None, error=None)
        with self._lock:
            self._jobs[job_id] = job

        def worker() -> None:
            try:
                with self._gpu_lock:
                    result = update_board(request, self.root)
                with self._lock:
                    job.update(status='completed', note='分镜已更新', result=result)
            except Exception as exc:
                with self._lock:
                    job.update(status='failed', note='分镜处理失败', error=str(exc) if isinstance(exc, ServiceError)
                               else '无法处理分镜，请检查本地素材、FFmpeg 和中文字体。')

        threading.Thread(target=worker, daemon=True).start()
        return dict(job)

    def get_job(self, job_id: str) -> dict[str, Any] | None:
        with self._lock:
            job = self._jobs.get(job_id)
            if job is None:
                return None
            out = dict(job)
            out["elapsed_sec"] = round(time.time() - float(job["created_at"]), 1)
            return out

    def active_count(self) -> int:
        with self._lock:
            return sum(1 for item in self._jobs.values() if item.get("status") == "running")


def _safe_rel_url(path: Path, root: Path) -> str:
    rel = path.resolve().relative_to(root.resolve()).as_posix()
    return "/files/" + urllib.parse.quote(rel, safe="/")


def trash_campaign(root: Path, cid: str) -> None:
    output = root / 'output'
    if not re.fullmatch(r'[A-Za-z0-9_-][A-Za-z0-9_.-]*', cid) or output.is_symlink():
        raise FileNotFoundError
    source = output / cid
    pack = source / 'campaign_pack.json'
    if source.is_symlink() or pack.is_symlink() or not pack.is_file():
        raise FileNotFoundError
    trash = output / '.trash'
    if trash.is_symlink():
        raise PermissionError
    trash.mkdir(exist_ok=True)
    source.rename(trash / f'{cid}_{uuid.uuid4().hex}')


def list_campaigns_summary(root: Path = PROJECT_ROOT) -> list[dict[str, Any]]:
    output_root = root / "output"
    if not output_root.exists():
        return []
    items: list[dict[str, Any]] = []
    for child in sorted(output_root.iterdir(), key=lambda p: p.stat().st_mtime, reverse=True):
        if not child.is_dir():
            continue
        pack_path = child / "campaign_pack.json"
        if not pack_path.exists():
            continue
        try:
            pack = json.loads(pack_path.read_text(encoding="utf-8"))
        except Exception:
            continue
        media_dir = child / "media"
        video_platforms: list[str] = []
        has_actions = False
        if media_dir.exists():
            for pdir in sorted(media_dir.iterdir()):
                if not pdir.is_dir():
                    continue
                if (pdir / f"{pdir.name}_final.mp4").exists():
                    video_platforms.append(pdir.name)
                if (pdir / f"{pdir.name}_final_action_plan.json").exists():
                    has_actions = True
        items.append(
            {
                "campaign_id": child.name,
                "topic_id": pack.get("topic_id", ""),
                "topic_title": pack.get("topic_title", child.name),
                "created_at": pack.get("created_at", ""),
                "video_platforms": video_platforms,
                "has_actions": has_actions,
            }
        )
    return items


def _serialize_carousel_slides(carousel_dir: Path, root: Path) -> list[dict[str, Any]]:
    slides = load_carousel_slides(carousel_dir)
    return [
        {
            "index": s["index"],
            "role": s["role"],
            "label": s["label"],
            "title": s["title"],
            "filename": s["filename"],
            "url": _safe_rel_url(s["file_path"], root),
            "scene_ids": s["scene_ids"],
        }
        for s in slides
    ]


def load_campaign_detail(campaign_id: str, root: Path = PROJECT_ROOT) -> dict[str, Any] | None:
    if not re.fullmatch(r"[A-Za-z0-9_.-]+", campaign_id):
        return None
    cdir = root / "output" / campaign_id
    pack_path = cdir / "campaign_pack.json"
    if not pack_path.exists():
        return None
    pack = json.loads(pack_path.read_text(encoding="utf-8"))
    platforms_out: dict[str, Any] = {}
    assets = library(root)
    for key, script in (pack.get("scripts") or {}).items():
        pdir = cdir / "media" / key
        video_path = pdir / f"{key}_final.mp4"
        cover_path = pdir / f"{key}_cover.png"
        action_plan_path = pdir / f"{key}_final_action_plan.json"
        director_plan_path = pdir / f"{key}_final_director_plan.json"
        carousel_slides = _serialize_carousel_slides(pdir / "carousel", root)
        platforms_out[key] = {
            "script": script,
            "board": read_board(pdir / 'storyboard', script, assets, pack.get('studio_voice', 'warm_bestie'))
                     if key != 'wechat_mp' else None,
            "video_url": _safe_rel_url(video_path, root) if video_path.exists() else "",
            "video_path": str(video_path) if video_path.exists() else "",
            "cover_url": _safe_rel_url(cover_path, root) if cover_path.exists() else "",
            "carousel_slides": carousel_slides,
            "carousel_zip_url": (
                f"/api/campaigns/{urllib.parse.quote(campaign_id)}/carousel.zip?platform={urllib.parse.quote(key)}"
                if carousel_slides
                else ""
            ),
            "action_plan": (
                json.loads(action_plan_path.read_text(encoding="utf-8"))
                if action_plan_path.exists()
                else None
            ),
            "director_plan": (
                json.loads(director_plan_path.read_text(encoding="utf-8"))
                if director_plan_path.exists()
                else None
            ),
        }
    showcase_path = root / "output" / "award_showcase" / "quyouli_award_showcase_60s.mp4"
    return {
        "campaign_id": campaign_id,
        "topic_id": pack.get("topic_id", ""),
        "topic_title": pack.get("topic_title", ""),
        "render_note": next(iter(pack.get('compliance_notes') or []), '') if pack.get('topic_id') == 'chat' else '',
        "created_at": pack.get("created_at", ""),
        "brand_slogan": pack.get("brand_slogan", "南孔圣地·衢州有礼"),
        "persona_name": pack.get("persona_name", "衢有礼"),
        "platforms": platforms_out,
        "showcase_url": _safe_rel_url(showcase_path, root) if showcase_path.exists() else "",
    }


def build_overview_payload(root: Path = PROJECT_ROOT) -> dict[str, Any]:
    persona = load_persona(root=root)
    runtime = load_runtime(root=root)
    topics = [t.model_dump() for t in list_topics(root=root)]
    actions = resolve_action_clips(load_action_library(root=root), root=root)
    brolls = load_broll_library(root=root)
    portrait = root / "assets" / "avatar" / "quyouli_real.png"
    showcase = root / "output" / "award_showcase" / "quyouli_award_showcase_60s.mp4"
    mt_dir = Path(runtime.get("avatar", {}).get("musetalk", {}).get("repo_dir", ""))
    ditto_cfg = runtime.get("avatar", {}).get("ditto", {})
    ditto_dir = Path(ditto_cfg.get("repo_dir", ""))
    ditto_weights = Path(ditto_cfg.get("data_root", ditto_dir / "checkpoints" / "ditto_pytorch"))
    return {
        "library": library(root),
        "persona": {
            "name": persona.get("name", "衢有礼"),
            "brand_slogan": persona.get("brand_slogan", "南孔圣地·衢州有礼"),
            "role": persona.get("role", "衢州文旅AI首席推荐官"),
            "portrait_url": _safe_rel_url(portrait, root) if portrait.exists() else "",
        },
        "capabilities": {
            "macos": sys.platform == "darwin",
            "macos_provider": macos_avatar_provider(runtime["avatar"]) if sys.platform == "darwin" else None,
            "musetalk_ready": mt_dir.exists(),
            "ditto_ready": ditto_dir.exists() and ditto_weights.exists(),
            "action_count": len(actions),
            "action_ids": list(actions.keys()),
            "broll_count": len(brolls),
            "audio_design_enabled": bool(
                runtime.get("video", {}).get("cinematic_edit", {}).get("audio_design", {}).get("enabled", True)
            ),
            "showcase_url": _safe_rel_url(showcase, root) if showcase.exists() else "",
            "live_slicer": True,
        },
        "topics": topics,
        "campaigns": list_campaigns_summary(root=root),
    }


def _parse_multipart_upload(content_type: str, body: bytes) -> tuple[str, bytes, str | None, str | None]:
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


def create_studio_server(
    host: str = "127.0.0.1",
    port: int = 8765,
    root: Path = PROJECT_ROOT,
    history_dir: Path | None = None,
) -> ThreadingHTTPServer:
    provider_settings = ProviderSettingsStore()
    job_manager = StudioJobManager(root=root)
    web_dist_dir = root / "web" / "dist"
    template_path = root / "src" / "quzhou_ip" / "templates" / "studio.html"
    if not template_path.exists():
        template_path = Path(__file__).resolve().parent / "templates" / "studio.html"
    allowed_file_roots = [(root / "output").resolve(), (root / "assets").resolve()]
    studio_token = os.getenv("QUZHOU_STUDIO_TOKEN", "").strip()
    chat_enabled = os.getenv('QUZHOU_LOCAL_CHAT', '1') == '1'
    chat_slot = threading.Lock()
    video_cut_slot = threading.Lock()
    carousel_slot = threading.Lock()
    live_slicer_export_slot = threading.Lock()
    resolved_history_dir = history_dir
    if resolved_history_dir is None:
        env_history_dir = os.getenv("QUZHOU_HARNESS_HISTORY_DIR", "").strip()
        resolved_history_dir = Path(env_history_dir) if env_history_dir else (root / harness_history.HARNESS_HISTORY_DIR_NAME)
    history_store = harness_history.HarnessHistoryStore(resolved_history_dir, project_root=root)

    def _persist_chat_turn(request: studio_chat.ChatRequest, result: dict[str, Any]) -> dict[str, Any]:
        try:
            trace = result.get('trace') if isinstance(result.get('trace'), dict) else None
            cli_sid = ''
            if request.mode != 'sandbox':
                if trace and isinstance(trace.get('session_id'), str):
                    cli_sid = trace['session_id'].strip()
                elif request.session_id:
                    cli_sid = request.session_id.strip()
            saved = history_store.append_turn(
                provider=request.provider,
                prompt=request.message,
                reply=str(result.get('reply') or ''),
                draft=result.get('draft'),
                fallback_draft=request.draft.model_dump() if request.draft else None,
                platform=request.platform,
                skill=str(result.get('skill') or ''),
                updated_draft=bool(result.get('draft')),
                model=request.model or '',
                mode=request.mode,
                cli_session_id=cli_sid,
                trace=trace,
                record_id=request.record_id or '',
            )
            return {
                **result,
                'history': {
                    'record_id': saved['record_id'],
                    'provider': saved['provider'],
                    'file_path': saved['file_path'],
                    'summary': saved['summary'],
                },
            }
        except Exception:
            return result

    class StudioHandler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:  # noqa: A003
            return

        def _send_cors_headers(self) -> None:
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type, X-Studio-Token")

        def _is_authorized(self, payload: dict[str, Any]) -> bool:
            if not studio_token:
                return True
            supplied = (
                self.headers.get("X-Studio-Token")
                or str(payload.get("token", ""))
            ).strip()
            return supplied == studio_token

        def _local_chat_allowed(self) -> bool:
            # A tunnel can itself be a loopback client. Require the direct Studio authority too.
            port = self.server.server_port
            host = self.headers.get('Host', '')
            return (chat_enabled and self.server.server_address[0] == '127.0.0.1'
                    and self.client_address[0] == '127.0.0.1'
                    and host in (f'127.0.0.1:{port}', f'localhost:{port}')
                    and not any(h.lower().startswith(('forwarded', 'x-forwarded-', 'cf-', 'via', 'x-real-ip'))
                                for h in self.headers)
                    and self.headers.get('Sec-Fetch-Site', 'same-origin') == 'same-origin'
                    and self.headers.get('Origin', f'http://{host}') == f'http://{host}')

        def _local_chat(self, path: str) -> None:
            if (not self._local_chat_allowed() or not self.headers.get('Origin')
                    or self.headers.get_content_type() != 'application/json'):
                self._send_json({'error': '对话出片仅限直接打开本机工坊。'}, 403)
                return
            if not self._is_authorized({}):
                self._send_json({'error': '请在 API 设置中填写工坊生成口令。'}, 401)
                return
            if path != '/local/chat/provider-settings' and path not in ('/local/chat/status', '/local/chat/models', '/local/chat/preview', '/local/chat/plan',
                            '/local/chat/campaign', '/local/chat/stream', '/local/chat/render',
                            '/local/chat/history/list', '/local/chat/history/get',
                            '/local/chat/history/update', '/local/chat/history/delete',
                            '/local/chat/anam-config', '/local/chat/anam-avatar', '/local/chat/anam-session'):
                self._send_json({'error': '没有此操作。'}, 404)
                return
            try:
                length = int(self.headers.get('Content-Length', '0'))
                if path == '/local/chat/campaign':
                    limit = 512 * 1024
                elif path == '/local/chat/history/update':
                    limit = 256 * 1024
                else:
                    limit = 65536
                if not 0 < length <= limit:
                    raise ValueError
                payload = json.loads(self.rfile.read(length).decode('utf-8'))
                if path == '/local/chat/provider-settings':
                    try:
                        config = provider_settings.load() if payload == {} else provider_settings.save(payload)
                        self._send_json(config.status())
                    except ValidationError:
                        self._send_json({'error': '请检查服务区和 API Key 格式。'}, 400)
                    return
                if path == '/local/chat/anam-config':
                    key = provider_settings.get_anam_key()
                    config = {
                        'configured': key is not None,
                        'default_system_prompt': anam_live.build_quyouli_system_prompt(root),
                        'portraits': anam_live.available_portraits(root),
                        'avatars': [],
                        'voices': [],
                        'llms': [],
                        'defaults': {'avatar_id': '', 'voice_id': '', 'llm_id': ''},
                    }
                    if key:
                        config.update(anam_live.fetch_catalog(key))
                    self._send_json(config)
                    return
                if path == '/local/chat/anam-avatar':
                    style = str(payload.get('style') or 'realistic') if isinstance(payload, dict) else 'realistic'
                    self._send_json(
                        anam_live.create_oneshot_avatar(provider_settings.require_anam_key(), root, style),
                        201,
                    )
                    return
                if path == '/local/chat/anam-session':
                    if not isinstance(payload, dict):
                        raise ServiceError('请检查实时会话参数。')
                    try:
                        max_seconds = int(payload.get('max_session_length_seconds') or 180)
                    except (TypeError, ValueError):
                        max_seconds = 180
                    self._send_json(anam_live.create_session_token(
                        provider_settings.require_anam_key(),
                        avatar_id=str(payload.get('avatar_id') or ''),
                        voice_id=str(payload.get('voice_id') or ''),
                        llm_id=str(payload.get('llm_id') or ''),
                        system_prompt=str(payload.get('system_prompt') or anam_live.build_quyouli_system_prompt(root)),
                        max_session_length_seconds=max_seconds,
                    ))
                    return
                if path == '/local/chat/models':
                    self._send_json(local_harness.all_models())
                    return
                if path == '/local/chat/history/list':
                    provider = payload.get('provider') if isinstance(payload, dict) else None
                    self._send_json(history_store.list_records(provider or None))
                    return
                if path == '/local/chat/history/get':
                    if not isinstance(payload, dict):
                        raise harness_history.HarnessHistoryError('缺少历史记录参数。', status=400)
                    self._send_json(history_store.get_record(payload.get('provider', ''), payload.get('record_id', '')))
                    return
                if path == '/local/chat/history/update':
                    if not isinstance(payload, dict):
                        raise harness_history.HarnessHistoryError('缺少历史记录参数。', status=400)
                    draft_payload = payload.get('draft')
                    if draft_payload is not None and not isinstance(draft_payload, dict):
                        raise harness_history.HarnessHistoryError('拍摄稿格式无效。', status=400)
                    self._send_json(history_store.update_record(
                        payload.get('provider', ''),
                        payload.get('record_id', ''),
                        draft=draft_payload,
                        title=payload.get('title') if isinstance(payload.get('title'), str) else None,
                        platform=payload.get('platform') if isinstance(payload.get('platform'), str) else None,
                        cli_session_id=payload.get('cli_session_id') if isinstance(payload.get('cli_session_id'), str) else None,
                    ))
                    return
                if path == '/local/chat/history/delete':
                    if not isinstance(payload, dict):
                        raise harness_history.HarnessHistoryError('缺少历史记录参数。', status=400)
                    self._send_json(history_store.delete_record(payload.get('provider', ''), payload.get('record_id', '')))
                    return
                if path == '/local/chat/preview':
                    request = studio_chat.ChatRequest.model_validate(payload)
                    self._send_json(studio_chat.preview(request, root))
                    return
                if path == '/local/chat/render':
                    data = provider_settings.film_payload(payload)
                    schema = studio_chat.BatchRenderRequest if isinstance(data, dict) and 'platforms' in data else studio_chat.RenderRequest
                    request = schema.model_validate(data)
                    self._send_json(job_manager.start_chat_render(request), 202)
                    return
                if path == '/local/chat/stream':
                    request = studio_chat.ChatRequest.model_validate(payload)
                    assets, names, outbound = studio_chat.prepare_stream(
                        request, root, reviewed=self.headers.get('X-Studio-Reviewed'),
                    )
                    if not chat_slot.acquire(blocking=False):
                        self._send_json({'error': '本机正在处理另一条对话，请稍后再试。'}, 409)
                        return
                    try:
                        self._stream_chat(request, assets, names, outbound)
                    finally:
                        chat_slot.release()
                    return
                if not chat_slot.acquire(blocking=False):
                    self._send_json({'error': '本机正在处理另一条对话，请稍后再试。'}, 409)
                    return
                try:
                    if path == '/local/chat/status':
                        result = {key: local_harness.status(key) for key in ('claude', 'codex')}
                    elif path == '/local/chat/campaign':
                        if not isinstance(payload, dict) or 'ai' in payload:
                            raise ServiceError('请检查六端策划请求。')
                        from .claude_campaign import plan_campaign
                        if 'text/event-stream' in self.headers.get('Accept', ''):
                            self._stream_campaign(payload, plan_campaign)
                            return
                        result = plan_campaign(payload, root)
                    else:
                        chat_req = studio_chat.ChatRequest.model_validate(payload)
                        result = studio_chat.plan(chat_req, root,
                                                  reviewed=self.headers.get('X-Studio-Reviewed'))
                        result = _persist_chat_turn(chat_req, result)
                finally:
                    chat_slot.release()
                self._send_json(result)
            except harness_history.HarnessHistoryError as exc:
                self._send_json({'error': str(exc)}, exc.status)
            except ServiceError as exc:
                self._send_json({'error': str(exc)}, 400)
            except (ValueError, RecursionError):
                self._send_json({'error': '请检查平台、片名、分镜和消息长度。'}, 400)
            except (BrokenPipeError, ConnectionResetError):
                return
            except Exception:
                self._send_json({'error': '本机编排未完成，请检查素材或重新检测 CLI。'}, 500)

        def _send_sse(self, event_name: str, data: Any) -> bool:
            payload = json.dumps(data, ensure_ascii=False, separators=(',', ':'))
            frame = f'event: {event_name}\ndata: {payload}\n\n'.encode('utf-8')
            try:
                self.wfile.write(frame)
                self.wfile.flush()
                return True
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError):
                return False

        def _start_sse(self) -> None:
            self.send_response(HTTPStatus.OK)
            self.send_header('Content-Type', 'text/event-stream; charset=utf-8')
            self.send_header('Cache-Control', 'no-store')
            self.send_header('X-Accel-Buffering', 'no')
            self.send_header('Connection', 'close')
            self.end_headers()

        def _stream_campaign(self, payload: dict, plan_campaign) -> None:
            self._start_sse()
            cancel = threading.Event()
            next_heartbeat = time.monotonic() + 2

            def emit(name: str, data: dict) -> None:
                if not cancel.is_set() and not self._send_sse(name, data):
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
                result = plan_campaign(payload, root, emit=emit, cancel_event=cancel, on_tick=heartbeat)
                emit('done', result)
            except ServiceError as exc:
                emit('error', {'error': str(exc)})
            except Exception:
                emit('error', {'error': '本机起稿未完成，请检查素材或重新检测 CLI。'})

        def _stream_chat(self, request: studio_chat.ChatRequest, assets: dict,
                         names: dict[str, dict[str, str]] | None, outbound: dict | None) -> None:
            self._start_sse()
            cancel = threading.Event()

            def emit(event: dict[str, Any]) -> None:
                if not self._send_sse('trace', event):
                    cancel.set()

            try:
                result = studio_chat.run_stream(
                    request, root, assets, names, outbound,
                    on_event=emit, cancel_event=cancel,
                )
                if not cancel.is_set():
                    result = _persist_chat_turn(request, result)
                    self._send_sse('done', result)
            except local_harness.HarnessStreamError as exc:
                if not cancel.is_set():
                    self._send_sse('error', {'error': str(exc), 'trace': exc.trace})
            except ServiceError as exc:
                if not cancel.is_set():
                    self._send_sse('error', {'error': str(exc)})
            except Exception:
                if not cancel.is_set():
                    self._send_sse('error', {'error': '本机编排未完成，请检查素材或重新检测 CLI。'})

        def do_OPTIONS(self) -> None:  # noqa: N802
            self.send_response(HTTPStatus.NO_CONTENT)
            if not self.path.startswith('/local/chat/'):
                self._send_cors_headers()
            self.end_headers()

        def _send_json(self, data: Any, status: int = HTTPStatus.OK) -> None:
            body = json.dumps(data, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            if self.path.startswith('/local/chat/'):
                self.send_header('Cache-Control', 'no-store')
            else:
                self._send_cors_headers()
            self.end_headers()
            self.wfile.write(body)

        def _serve_web_dist_file(self, rel_path: str) -> bool:
            if not web_dist_dir.exists():
                return False
            decoded = urllib.parse.unquote(rel_path).lstrip("/")
            if not decoded:
                return False
            dist_resolved = web_dist_dir.resolve()
            target = (web_dist_dir / decoded).resolve()
            if not target.is_relative_to(dist_resolved) or not target.is_file():
                return False
            mime, _ = mimetypes.guess_type(str(target))
            suffix = target.suffix.lower()
            if suffix == ".js":
                content_type = "application/javascript; charset=utf-8"
            elif suffix == ".css":
                content_type = "text/css; charset=utf-8"
            elif suffix == ".svg":
                content_type = "image/svg+xml"
            elif suffix == ".woff2":
                content_type = "font/woff2"
            else:
                content_type = mime or "application/octet-stream"
            data = target.read_bytes()
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(data)))
            if decoded.startswith("assets/"):
                self.send_header("Cache-Control", "public, max-age=31536000, immutable")
            self.end_headers()
            self.wfile.write(data)
            return True

        def _serve_file(self, rel_path: str) -> None:
            decoded = urllib.parse.unquote(rel_path).lstrip("/")
            target = (root / decoded).resolve()
            if not any(target.is_relative_to(base) for base in allowed_file_roots) or not target.is_file():
                self.send_error(HTTPStatus.NOT_FOUND, "File not found")
                return
            mime, _ = mimetypes.guess_type(str(target))
            content_type = mime or "application/octet-stream"
            file_size = target.stat().st_size
            range_header = self.headers.get("Range")

            if range_header and range_header.startswith("bytes="):
                match = re.match(r"bytes=(\d*)-(\d*)", range_header)
                if match:
                    start = int(match.group(1)) if match.group(1) else 0
                    end = int(match.group(2)) if match.group(2) else file_size - 1
                    end = min(end, file_size - 1)
                    if start <= end < file_size:
                        length = end - start + 1
                        self.send_response(HTTPStatus.PARTIAL_CONTENT)
                        self.send_header("Content-Type", content_type)
                        self.send_header("Accept-Ranges", "bytes")
                        self.send_header("Content-Range", f"bytes {start}-{end}/{file_size}")
                        self.send_header("Content-Length", str(length))
                        self._send_cors_headers()
                        self.end_headers()
                        try:
                            with target.open("rb") as fh:
                                fh.seek(start)
                                remaining = length
                                while remaining > 0:
                                    chunk = fh.read(min(65536, remaining))
                                    if not chunk:
                                        break
                                    self.wfile.write(chunk)
                                    remaining -= len(chunk)
                        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                            pass
                        return

            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", content_type)
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Content-Length", str(file_size))
            self._send_cors_headers()
            self.end_headers()
            try:
                with target.open("rb") as fh:
                    while True:
                        chunk = fh.read(65536)
                        if not chunk:
                            break
                        self.wfile.write(chunk)
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                pass

        def do_GET(self) -> None:  # noqa: N802
            parsed = urllib.parse.urlparse(self.path)
            path = parsed.path
            if path == "/" or path == "/index.html":
                dist_index = web_dist_dir / "index.html"
                html = dist_index.read_bytes() if dist_index.is_file() else template_path.read_bytes()
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(html)))
                self.end_headers()
                self.wfile.write(html)
                return
            if path == '/api/copy-providers':
                self._send_json(catalog.get(refresh=urllib.parse.parse_qs(parsed.query).get('refresh') == ['1']))
                return
            if path == "/api/overview":
                overview = build_overview_payload(root=root)
                chat_allowed = self._local_chat_allowed()
                overview['capabilities'].update(
                    local_chat=chat_allowed,
                    chat_preview=chat_allowed,
                    chat_stream=chat_allowed,
                    chat_workspace=chat_allowed,
                    chat_history=chat_allowed,
                    chat_history_dir=history_store.relative_root() if chat_allowed else '',
                    desktop_app=os.environ.get('QUZHOU_DESKTOP_APP') == '1',
                    workspace_name=root.name if chat_allowed else '',
                )
                self._send_json(overview)
                return
            if path == "/api/health":
                self._send_json(
                    {
                        "status": "ok",
                        "active_jobs": job_manager.active_count(),
                        "token_required": bool(studio_token),
                        "desktop_app": os.environ.get("QUZHOU_DESKTOP_APP") == "1",
                    }
                )
                return
            if path == "/api/live-slicer/sources":
                self._send_json({"sources": list_live_sources(root)})
                return
            carousel_zip_match = re.fullmatch(r"/api/campaigns/([A-Za-z0-9_.-]+)/carousel\.zip", path)
            if carousel_zip_match:
                cid = carousel_zip_match.group(1)
                qs = urllib.parse.parse_qs(parsed.query)
                platform = (qs.get("platform") or ["xiaohongshu"])[0]
                if not re.fullmatch(r"[a-z0-9_]{1,32}", platform):
                    self._send_json({"error": "平台参数无效"}, status=HTTPStatus.BAD_REQUEST)
                    return
                output_root = (root / "output").resolve()
                cdir = (output_root / cid).resolve()
                if not cdir.is_relative_to(output_root) or cdir == output_root:
                    self._send_json({"error": "Campaign not found"}, status=HTTPStatus.NOT_FOUND)
                    return
                slides = load_carousel_slides(cdir / "media" / platform / "carousel")
                if not slides:
                    self._send_json({"error": "该作品暂未生成小红书套图"}, status=HTTPStatus.NOT_FOUND)
                    return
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
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "application/zip")
                self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
                self.send_header("Content-Length", str(len(payload_bytes)))
                self._send_cors_headers()
                self.end_headers()
                self.wfile.write(payload_bytes)
                return
            if path.startswith("/api/campaigns/"):
                cid = path[len("/api/campaigns/") :].strip("/")
                detail = load_campaign_detail(cid, root=root)
                if detail is None:
                    self._send_json({"error": "Campaign not found"}, status=HTTPStatus.NOT_FOUND)
                else:
                    self._send_json(detail)
                return
            if path.startswith("/api/jobs/"):
                jid = path[len("/api/jobs/") :].strip("/")
                job = job_manager.get_job(jid)
                if job is None:
                    self._send_json({"error": "Job not found"}, status=HTTPStatus.NOT_FOUND)
                else:
                    self._send_json(job)
                return
            if path.startswith("/files/"):
                self._serve_file(path[len("/files/") :])
                return
            if self._serve_web_dist_file(path):
                return
            self.send_error(HTTPStatus.NOT_FOUND, "Not found")

        def do_DELETE(self) -> None:  # noqa: N802
            if not self._local_chat_allowed():
                self._send_json({'error': '仅限本地工坊删除作品'}, 403)
                return
            match = re.fullmatch(r'/api/campaigns/([^/]+)', self.path)
            if not match:
                self._send_json({'error': '路径无效'}, 404)
                return
            try:
                trash_campaign(root, match[1])
            except FileNotFoundError:
                self._send_json({'error': '作品不存在'}, 404)
            except OSError:
                self._send_json({'error': '无法移动作品，请检查目录权限'}, 500)
            else:
                self._send_json({'deleted': True})

        def _can_use_saved_keys(self) -> bool:
            return (self._local_chat_allowed() and bool(self.headers.get('Origin'))
                    and self.headers.get_content_type() == 'application/json')

        def do_POST(self) -> None:  # noqa: N802
            parsed = urllib.parse.urlparse(self.path)
            if parsed.path.startswith('/local/chat/'):
                self._local_chat(parsed.path)
                return
            length = int(self.headers.get("Content-Length", "0") or 0)
            if parsed.path == "/api/live-slicer/upload":
                if not self._is_authorized({}):
                    self._send_json({'error': '请检查工坊生成口令。'}, HTTPStatus.UNAUTHORIZED)
                    return
                max_body = MAX_UPLOAD_BYTES + 2 * 1024 * 1024
                if length <= 0 or length > max_body:
                    self._send_json({'error': '上传文件大小超出限制（最大 200MB）。'}, HTTPStatus.REQUEST_ENTITY_TOO_LARGE if length > max_body else HTTPStatus.BAD_REQUEST)
                    return
                raw_upload = self.rfile.read(length)
                try:
                    filename, video_bytes, srt_text, title = _parse_multipart_upload(
                        self.headers.get("Content-Type", ""),
                        raw_upload,
                    )
                    self._send_json(
                        save_uploaded_source(
                            root,
                            filename,
                            video_bytes,
                            srt_text=srt_text,
                            title=title,
                        )
                    )
                except ValueError as exc:
                    self._send_json({'error': str(exc)}, HTTPStatus.BAD_REQUEST)
                except Exception as exc:
                    self._send_json({'error': f'上传直播回放失败：{exc}'}, HTTPStatus.INTERNAL_SERVER_ERROR)
                return
            if parsed.path == '/api/video-cut' and (
                not 0 < length <= 4096 or self.headers.get_content_type() != 'application/json'
                or self.headers.get('Sec-Fetch-Site', 'same-origin') not in ('same-origin', 'none')
            ):
                self._send_json({'error': '剪切请求格式无效。'}, HTTPStatus.BAD_REQUEST)
                return
            raw = self.rfile.read(length) if length > 0 else b"{}"
            try:
                payload = json.loads(raw.decode("utf-8")) if raw else {}
            except Exception:
                self._send_json({"error": "Invalid JSON"}, status=HTTPStatus.BAD_REQUEST)
                return

            if parsed.path == '/api/video-cut':
                from quzhou_ip.video_cut import export_cut

                if not isinstance(payload, dict) or not self._is_authorized(payload):
                    self._send_json({'error': '请检查工坊生成口令。'}, HTTPStatus.UNAUTHORIZED)
                    return
                if not video_cut_slot.acquire(blocking=False):
                    self._send_json({'error': '本机正在导出另一个剪切版，请稍后再试。'}, HTTPStatus.CONFLICT)
                    return
                try:
                    movie = export_cut(root, payload)
                except ValueError as exc:
                    self._send_json({'error': str(exc)}, HTTPStatus.BAD_REQUEST)
                except RuntimeError as exc:
                    self._send_json({'error': str(exc)}, HTTPStatus.INTERNAL_SERVER_ERROR)
                else:
                    self._send_json({'url': _safe_rel_url(movie, root)})
                finally:
                    video_cut_slot.release()
                return

            if parsed.path == "/api/live-slicer/analyze":
                if not isinstance(payload, dict) or not self._is_authorized(payload):
                    self._send_json({'error': '请检查工坊生成口令。'}, HTTPStatus.UNAUTHORIZED)
                    return
                try:
                    self._send_json(analyze_livestream(root, payload))
                except ValueError as exc:
                    self._send_json({'error': str(exc)}, HTTPStatus.BAD_REQUEST)
                except Exception as exc:
                    self._send_json({'error': f'AI 直播切片分析失败：{exc}'}, HTTPStatus.INTERNAL_SERVER_ERROR)
                return

            if parsed.path == "/api/live-slicer/export":
                if not isinstance(payload, dict) or not self._is_authorized(payload):
                    self._send_json({'error': '请检查工坊生成口令。'}, HTTPStatus.UNAUTHORIZED)
                    return
                if not live_slicer_export_slot.acquire(blocking=False):
                    self._send_json({'error': '本机正在导出另一批直播切片，请稍后再试。'}, HTTPStatus.CONFLICT)
                    return
                try:
                    self._send_json(export_live_slices(root, payload))
                except ValueError as exc:
                    self._send_json({'error': str(exc)}, HTTPStatus.BAD_REQUEST)
                except Exception as exc:
                    self._send_json({'error': f'直播切片导出失败：{exc}'}, HTTPStatus.INTERNAL_SERVER_ERROR)
                finally:
                    live_slicer_export_slot.release()
                return
            if parsed.path == '/api/storyboard':
                if not isinstance(payload, dict) or not self._is_authorized(payload):
                    self._send_json({'error': '需要有效的生成口令'}, status=HTTPStatus.UNAUTHORIZED)
                    return
                try:
                    if payload.get('operation') == 'speech' and self._can_use_saved_keys():
                        payload = provider_settings.use_minimax(payload)
                    request = BoardRequest.model_validate({k: v for k, v in payload.items() if k != 'token'})
                except ServiceError as exc:
                    self._send_json({'error': str(exc)}, HTTPStatus.BAD_REQUEST)
                    return
                except ValidationError:
                    self._send_json({'error': '分镜参数无效，请检查台词和所选镜头。'}, status=HTTPStatus.BAD_REQUEST)
                    return
                self._send_json(job_manager.start_board(request), status=HTTPStatus.ACCEPTED)
                return
            if parsed.path == '/api/plan':
                if not isinstance(payload, dict) or not self._is_authorized(payload):
                    self._send_json({'error': '请检查工坊生成口令。'}, HTTPStatus.UNAUTHORIZED)
                    return
                try:
                    self._send_json(studio_draft.plan(payload, root))
                except ServiceError as exc:
                    self._send_json({'error': str(exc)}, HTTPStatus.BAD_REQUEST)
                return
            if parsed.path == "/api/generate":
                if not self._is_authorized(payload):
                    self._send_json({"error": "需要有效的生成口令 (X-Studio-Token)"}, status=HTTPStatus.UNAUTHORIZED)
                    return
                try:
                    if isinstance(payload, dict) and self._can_use_saved_keys():
                        payload = provider_settings.use_minimax(payload)
                    job = job_manager.start_generate(payload)
                except ServiceError as exc:
                    self._send_json({'error': str(exc)}, status=HTTPStatus.BAD_REQUEST)
                    return
                self._send_json(job, status=HTTPStatus.ACCEPTED)
                return
            if parsed.path == "/api/xiaohongshu-cards":
                if not isinstance(payload, dict) or not self._is_authorized(payload):
                    self._send_json({"error": "需要有效的生成口令 (X-Studio-Token)"}, status=HTTPStatus.UNAUTHORIZED)
                    return
                cid = payload.get("campaign_id")
                if not isinstance(cid, str) or not re.fullmatch(r"[A-Za-z0-9_.-]{1,160}", cid):
                    self._send_json({"error": "作品批次编号无效。"}, status=HTTPStatus.BAD_REQUEST)
                    return
                if not carousel_slot.acquire(blocking=False):
                    self._send_json({"error": "正在绘制另一套小红书图文，请稍后再试。"}, status=HTTPStatus.CONFLICT)
                    return
                try:
                    generate_campaign_xhs_carousel(cid, root=root)
                except FileNotFoundError as exc:
                    self._send_json({"error": str(exc)}, status=HTTPStatus.NOT_FOUND)
                except ValueError as exc:
                    self._send_json({"error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
                except Exception as exc:
                    self._send_json({"error": f"小红书套图生成失败：{exc}"}, status=HTTPStatus.INTERNAL_SERVER_ERROR)
                else:
                    slides = _serialize_carousel_slides(
                        root / "output" / cid / "media" / "xiaohongshu" / "carousel",
                        root,
                    )
                    self._send_json(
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
                    carousel_slot.release()
                return
            if parsed.path == "/api/recompose":
                if not self._is_authorized(payload):
                    self._send_json({"error": "需要有效的生成口令 (X-Studio-Token)"}, status=HTTPStatus.UNAUTHORIZED)
                    return
                job = job_manager.start_recompose(payload)
                self._send_json(job, status=HTTPStatus.ACCEPTED)
                return
            self.send_error(HTTPStatus.NOT_FOUND, "Not found")

    class _StudioHTTPServer(ThreadingHTTPServer):
        daemon_threads = True
        allow_reuse_address = True

    return _StudioHTTPServer((host, port), StudioHandler)


def run_studio_server(
    host: str = "127.0.0.1",
    port: int = 8765,
    open_browser: bool = False,
    root: Path = PROJECT_ROOT,
) -> None:
    server = create_studio_server(host=host, port=port, root=root)
    url = f"http://{host}:{port}"
    print(f"衢有礼 AI 文旅数字人内容工坊已启动: {url}", flush=True)
    if open_browser:
        webbrowser.open(url)
    previous_sigterm = None
    if threading.current_thread() is threading.main_thread():
        def _handle_sigterm(_signum: int, _frame: Any) -> None:
            threading.Thread(target=server.shutdown, daemon=True).start()

        previous_sigterm = signal.signal(signal.SIGTERM, _handle_sigterm)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        if previous_sigterm is not None:
            signal.signal(signal.SIGTERM, previous_sigterm)
        server.server_close()
