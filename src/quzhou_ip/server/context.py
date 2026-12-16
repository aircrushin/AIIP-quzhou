"""Shared Studio server context and base HTTP transport helpers."""
from __future__ import annotations

import json
import mimetypes
import re
import threading
import urllib.parse
from dataclasses import dataclass, field
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from quzhou_ip import harness_history, studio_chat
    from quzhou_ip.provider_settings import ProviderSettingsStore
    from quzhou_ip.server.jobs import StudioJobManager


@dataclass
class StudioContext:
    root: Path
    provider_settings: ProviderSettingsStore
    job_manager: StudioJobManager
    web_dist_dir: Path
    template_path: Path
    allowed_file_roots: list[Path]
    studio_token: str
    chat_enabled: bool
    history_store: harness_history.HarnessHistoryStore
    chat_slot: threading.Lock = field(default_factory=threading.Lock)
    video_cut_slot: threading.Lock = field(default_factory=threading.Lock)
    carousel_slot: threading.Lock = field(default_factory=threading.Lock)
    live_slicer_export_slot: threading.Lock = field(default_factory=threading.Lock)

    def persist_chat_turn(self, request: studio_chat.ChatRequest, result: dict[str, Any]) -> dict[str, Any]:
        try:
            trace = result.get('trace') if isinstance(result.get('trace'), dict) else None
            cli_sid = ''
            if request.mode != 'sandbox':
                if trace and isinstance(trace.get('session_id'), str):
                    cli_sid = trace['session_id'].strip()
                elif request.session_id:
                    cli_sid = request.session_id.strip()
            saved = self.history_store.append_turn(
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


class BaseStudioHandler(BaseHTTPRequestHandler):
    """Transport, auth, SSE, and static/range file helpers backed by server.ctx."""

    @property
    def ctx(self) -> StudioContext:
        return self.server.ctx  # type: ignore[attr-defined]

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A003
        return

    def send_cors_headers(self) -> None:
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, X-Studio-Token")

    def is_authorized(self, payload: dict[str, Any]) -> bool:
        token = self.ctx.studio_token
        if not token:
            return True
        supplied = (
            self.headers.get("X-Studio-Token")
            or str(payload.get("token", ""))
        ).strip()
        return supplied == token

    def local_chat_allowed(self) -> bool:
        # A tunnel can itself be a loopback client. Require the direct Studio authority too.
        port = self.server.server_port
        host = self.headers.get('Host', '')
        return (
            self.ctx.chat_enabled
            and self.server.server_address[0] == '127.0.0.1'
            and self.client_address[0] == '127.0.0.1'
            and host in (f'127.0.0.1:{port}', f'localhost:{port}')
            and not any(
                h.lower().startswith(('forwarded', 'x-forwarded-', 'cf-', 'via', 'x-real-ip'))
                for h in self.headers
            )
            and self.headers.get('Sec-Fetch-Site', 'same-origin') == 'same-origin'
            and self.headers.get('Origin', f'http://{host}') == f'http://{host}'
        )

    def can_use_saved_keys(self) -> bool:
        return (
            self.local_chat_allowed()
            and bool(self.headers.get('Origin'))
            and self.headers.get_content_type() == 'application/json'
        )

    def send_json(self, data: Any, status: int = HTTPStatus.OK) -> None:
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        if self.path.startswith('/local/chat/'):
            self.send_header('Cache-Control', 'no-store')
        else:
            self.send_cors_headers()
        self.end_headers()
        self.wfile.write(body)

    def send_sse(self, event_name: str, data: Any) -> bool:
        payload = json.dumps(data, ensure_ascii=False, separators=(',', ':'))
        frame = f'event: {event_name}\ndata: {payload}\n\n'.encode('utf-8')
        try:
            self.wfile.write(frame)
            self.wfile.flush()
            return True
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError):
            return False

    def start_sse(self) -> None:
        self.send_response(HTTPStatus.OK)
        self.send_header('Content-Type', 'text/event-stream; charset=utf-8')
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Accel-Buffering', 'no')
        self.send_header('Connection', 'close')
        self.end_headers()

    def serve_index(self) -> None:
        dist_index = self.ctx.web_dist_dir / "index.html"
        html = dist_index.read_bytes() if dist_index.is_file() else self.ctx.template_path.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(html)))
        self.end_headers()
        self.wfile.write(html)

    def serve_web_dist_file(self, rel_path: str) -> bool:
        web_dist_dir = self.ctx.web_dist_dir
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

    def serve_file(self, rel_path: str) -> None:
        decoded = urllib.parse.unquote(rel_path).lstrip("/")
        target = (self.ctx.root / decoded).resolve()
        if not any(target.is_relative_to(base) for base in self.ctx.allowed_file_roots) or not target.is_file():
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
                    self.send_cors_headers()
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
        self.send_cors_headers()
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
