"""HTTP server entry point and backward-compatible facade for QuYouli Studio."""
from __future__ import annotations

import json
import os
import signal
import threading
import urllib.parse
import webbrowser
from http import HTTPStatus
from http.server import ThreadingHTTPServer
from pathlib import Path
from typing import Any

from quzhou_ip import harness_history
from quzhou_ip.config_loader import PROJECT_ROOT
from quzhou_ip.provider_settings import ProviderSettingsStore
from quzhou_ip.server import (
    routes_campaigns,
    routes_chat,
    routes_live_slicer,
    routes_video_cut,
)
from quzhou_ip.server.context import BaseStudioHandler, StudioContext
from quzhou_ip.server.jobs import StudioJobManager
from quzhou_ip.server.routes_live_slicer import _parse_multipart_upload
from quzhou_ip.server.store import (
    _safe_rel_url,
    _serialize_carousel_slides,
    build_overview_payload,
    list_campaigns_summary,
    load_campaign_detail,
    trash_campaign,
)

__all__ = [
    'ProviderSettingsStore',
    'StudioContext',
    'StudioHandler',
    'StudioJobManager',
    '_parse_multipart_upload',
    '_safe_rel_url',
    '_serialize_carousel_slides',
    'build_overview_payload',
    'create_studio_server',
    'list_campaigns_summary',
    'load_campaign_detail',
    'run_studio_server',
    'trash_campaign',
]


class StudioHandler(BaseStudioHandler):
    def do_OPTIONS(self) -> None:  # noqa: N802
        self.send_response(HTTPStatus.NO_CONTENT)
        if not self.path.startswith('/local/chat/'):
            self.send_cors_headers()
        self.end_headers()

    def do_GET(self) -> None:  # noqa: N802
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        if path == '/' or path == '/index.html':
            self.serve_index()
            return
        if routes_campaigns.handle_get(self, self.ctx, parsed):
            return
        if routes_live_slicer.handle_get(self, self.ctx, path):
            return
        if path.startswith('/files/'):
            self.serve_file(path[len('/files/'):])
            return
        if self.serve_web_dist_file(path):
            return
        self.send_error(HTTPStatus.NOT_FOUND, 'Not found')

    def do_DELETE(self) -> None:  # noqa: N802
        routes_campaigns.handle_delete(self, self.ctx)

    def do_POST(self) -> None:  # noqa: N802
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        if path.startswith('/local/chat/'):
            routes_chat.handle_local_chat(self, self.ctx, path)
            return
        length = int(self.headers.get('Content-Length', '0') or 0)
        if path == '/api/live-slicer/upload':
            routes_live_slicer.handle_upload(self, self.ctx, length)
            return
        if path == '/api/video-cut' and not routes_video_cut.validate_request(self, length):
            return
        raw = self.rfile.read(length) if length > 0 else b'{}'
        try:
            payload = json.loads(raw.decode('utf-8')) if raw else {}
        except Exception:
            self.send_json({'error': 'Invalid JSON'}, status=HTTPStatus.BAD_REQUEST)
            return
        if path == '/api/video-cut':
            routes_video_cut.handle_post(self, self.ctx, payload)
            return
        if routes_live_slicer.handle_post(self, self.ctx, path, payload):
            return
        if routes_campaigns.handle_post(self, self.ctx, path, payload):
            return
        self.send_error(HTTPStatus.NOT_FOUND, 'Not found')


class _StudioHTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(
        self,
        server_address: tuple[str, int],
        handler_cls: type[BaseStudioHandler],
        ctx: StudioContext,
    ) -> None:
        self.ctx = ctx
        super().__init__(server_address, handler_cls)


def create_studio_server(
    host: str = '127.0.0.1',
    port: int = 8765,
    root: Path = PROJECT_ROOT,
    history_dir: Path | None = None,
) -> ThreadingHTTPServer:
    provider_settings = ProviderSettingsStore()
    job_manager = StudioJobManager(root=root)
    web_dist_dir = root / 'web' / 'dist'
    template_path = root / 'src' / 'quzhou_ip' / 'templates' / 'studio.html'
    if not template_path.exists():
        template_path = Path(__file__).resolve().parent / 'templates' / 'studio.html'
    resolved_history_dir = history_dir
    if resolved_history_dir is None:
        env_history_dir = os.getenv('QUZHOU_HARNESS_HISTORY_DIR', '').strip()
        resolved_history_dir = (
            Path(env_history_dir)
            if env_history_dir
            else (root / harness_history.HARNESS_HISTORY_DIR_NAME)
        )
    context = StudioContext(
        root=root,
        provider_settings=provider_settings,
        job_manager=job_manager,
        web_dist_dir=web_dist_dir,
        template_path=template_path,
        allowed_file_roots=[(root / 'output').resolve(), (root / 'assets').resolve()],
        studio_token=os.getenv('QUZHOU_STUDIO_TOKEN', '').strip(),
        chat_enabled=os.getenv('QUZHOU_LOCAL_CHAT', '1') == '1',
        history_store=harness_history.HarnessHistoryStore(resolved_history_dir, project_root=root),
    )
    return _StudioHTTPServer((host, port), StudioHandler, ctx=context)


def run_studio_server(
    host: str = '127.0.0.1',
    port: int = 8765,
    open_browser: bool = False,
    root: Path = PROJECT_ROOT,
) -> None:
    server = create_studio_server(host=host, port=port, root=root)
    url = f'http://{host}:{port}'
    print(f'衢有礼 AI 文旅数字人内容工坊已启动: {url}', flush=True)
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
