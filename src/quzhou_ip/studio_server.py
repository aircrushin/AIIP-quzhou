from __future__ import annotations

import json
import mimetypes
import os
import re
import sys
import threading
import time
import urllib.parse
import uuid
import webbrowser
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
    load_runtime,
    macos_avatar_provider,
)
from quzhou_ip.engines.action_choreographer import resolve_action_clips
from quzhou_ip.copy_catalog import catalog
from quzhou_ip.studio_ai import StudioAI, ServiceError
from quzhou_ip.storyboard import BoardRequest, library, read_board, update_board
from pydantic import ValidationError
from quzhou_ip.pipeline import recompose_campaign, run_campaign


class StudioJobManager:
    def __init__(self, root: Path = PROJECT_ROOT) -> None:
        self.root = root
        self._lock = threading.Lock()
        self._gpu_lock = threading.Lock()
        self._jobs: dict[str, dict[str, Any]] = {}

    def start_generate(self, payload: dict[str, Any]) -> dict[str, Any]:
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
        platforms_out[key] = {
            "script": script,
            "board": read_board(pdir / 'storyboard', script, assets, pack.get('studio_voice', 'warm_bestie'))
                     if key != 'wechat_mp' else None,
            "video_url": _safe_rel_url(video_path, root) if video_path.exists() else "",
            "video_path": str(video_path) if video_path.exists() else "",
            "cover_url": _safe_rel_url(cover_path, root) if cover_path.exists() else "",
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
        },
        "topics": topics,
        "campaigns": list_campaigns_summary(root=root),
    }


def create_studio_server(
    host: str = "127.0.0.1",
    port: int = 8765,
    root: Path = PROJECT_ROOT,
) -> ThreadingHTTPServer:
    job_manager = StudioJobManager(root=root)
    web_dist_dir = root / "web" / "dist"
    template_path = root / "src" / "quzhou_ip" / "templates" / "studio.html"
    if not template_path.exists():
        template_path = Path(__file__).resolve().parent / "templates" / "studio.html"
    allowed_file_roots = [(root / "output").resolve(), (root / "assets").resolve()]
    studio_token = os.getenv("QUZHOU_STUDIO_TOKEN", "").strip()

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

        def do_OPTIONS(self) -> None:  # noqa: N802
            self.send_response(HTTPStatus.NO_CONTENT)
            self._send_cors_headers()
            self.end_headers()

        def _send_json(self, data: Any, status: int = HTTPStatus.OK) -> None:
            body = json.dumps(data, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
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
                self._send_json(build_overview_payload(root=root))
                return
            if path == "/api/health":
                self._send_json(
                    {
                        "status": "ok",
                        "active_jobs": job_manager.active_count(),
                        "token_required": bool(studio_token),
                    }
                )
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

        def do_POST(self) -> None:  # noqa: N802
            parsed = urllib.parse.urlparse(self.path)
            length = int(self.headers.get("Content-Length", "0") or 0)
            raw = self.rfile.read(length) if length > 0 else b"{}"
            try:
                payload = json.loads(raw.decode("utf-8")) if raw else {}
            except Exception:
                self._send_json({"error": "Invalid JSON"}, status=HTTPStatus.BAD_REQUEST)
                return

            if parsed.path == '/api/storyboard':
                if not isinstance(payload, dict) or not self._is_authorized(payload):
                    self._send_json({'error': '需要有效的生成口令'}, status=HTTPStatus.UNAUTHORIZED)
                    return
                try:
                    request = BoardRequest.model_validate({k: v for k, v in payload.items() if k != 'token'})
                except ValidationError:
                    self._send_json({'error': '分镜参数无效，请检查台词和所选镜头。'}, status=HTTPStatus.BAD_REQUEST)
                    return
                self._send_json(job_manager.start_board(request), status=HTTPStatus.ACCEPTED)
                return
            if parsed.path == "/api/generate":
                if not self._is_authorized(payload):
                    self._send_json({"error": "需要有效的生成口令 (X-Studio-Token)"}, status=HTTPStatus.UNAUTHORIZED)
                    return
                try:
                    job = job_manager.start_generate(payload)
                except ServiceError as exc:
                    self._send_json({'error': str(exc)}, status=HTTPStatus.BAD_REQUEST)
                    return
                self._send_json(job, status=HTTPStatus.ACCEPTED)
                return
            if parsed.path == "/api/recompose":
                if not self._is_authorized(payload):
                    self._send_json({"error": "需要有效的生成口令 (X-Studio-Token)"}, status=HTTPStatus.UNAUTHORIZED)
                    return
                job = job_manager.start_recompose(payload)
                self._send_json(job, status=HTTPStatus.ACCEPTED)
                return
            self.send_error(HTTPStatus.NOT_FOUND, "Not found")

    return ThreadingHTTPServer((host, port), StudioHandler)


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
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
