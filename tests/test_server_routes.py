"""Focused tests for split studio_server route modules and dependency direction."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path
from threading import Thread
from typing import Any

import httpx
import pytest

from quzhou_ip import harness_history, studio_server
from quzhou_ip.config_loader import PROJECT_ROOT
from quzhou_ip.engines import anam_live
from quzhou_ip.provider_settings import ProviderSettingsStore
from quzhou_ip.server import routes_anam
from quzhou_ip.server.context import StudioContext
from quzhou_ip.server.jobs import StudioJobManager
from quzhou_ip.server.store import (
    build_overview_payload,
    list_campaigns_summary,
    load_campaign_detail,
    trash_campaign,
)


class _FakeHandler:
    def __init__(self) -> None:
        self.responses: list[tuple[int, Any]] = []

    def send_json(self, data: Any, status: int = 200) -> None:
        self.responses.append((int(status), data))


def _make_context(tmp_path: Path) -> StudioContext:
    return StudioContext(
        root=PROJECT_ROOT,
        provider_settings=ProviderSettingsStore(tmp_path / 'providers.json'),
        job_manager=StudioJobManager(root=PROJECT_ROOT),
        web_dist_dir=PROJECT_ROOT / 'web' / 'dist',
        template_path=PROJECT_ROOT / 'src' / 'quzhou_ip' / 'templates' / 'studio.html',
        allowed_file_roots=[(PROJECT_ROOT / 'output').resolve(), (PROJECT_ROOT / 'assets').resolve()],
        studio_token='',
        chat_enabled=True,
        history_store=harness_history.HarnessHistoryStore(tmp_path / 'history', project_root=PROJECT_ROOT),
    )


def test_routes_anam_unit_without_http_server(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    ctx = _make_context(tmp_path)
    handler = _FakeHandler()

    assert routes_anam.handle_anam(handler, ctx, '/local/chat/anam-config', {}) is True  # type: ignore[arg-type]
    status, body = handler.responses[-1]
    assert status == 200
    assert body['configured'] is False
    assert '衢有礼' in body['default_system_prompt']

    ctx.provider_settings.save({'anam_key': 'fixture-anam-key'})
    monkeypatch.setattr(anam_live, 'fetch_catalog', lambda key: {
        'avatars': [{'id': 'av-1', 'name': 'QuYouli'}],
        'voices': [{'id': 'vo-1', 'name': 'Xinyi'}],
        'llms': [{'id': 'llm-1', 'name': 'Gemini'}],
        'defaults': {'avatar_id': 'av-1', 'voice_id': 'vo-1', 'llm_id': 'llm-1'},
    })
    monkeypatch.setattr(anam_live, 'create_oneshot_avatar', lambda key, root, style: {'id': f'new-{style}'})
    monkeypatch.setattr(
        anam_live,
        'create_session_token',
        lambda key, **kw: {'session_token': 'tok-1', 'max_session_length_seconds': kw['max_session_length_seconds']},
    )

    assert routes_anam.handle_anam(handler, ctx, '/local/chat/anam-config', {}) is True  # type: ignore[arg-type]
    assert handler.responses[-1][1]['configured'] is True
    assert handler.responses[-1][1]['defaults']['avatar_id'] == 'av-1'

    assert routes_anam.handle_anam(handler, ctx, '/local/chat/anam-avatar', {'style': 'virtual_3d'}) is True  # type: ignore[arg-type]
    assert handler.responses[-1] == (201, {'id': 'new-virtual_3d'})

    assert routes_anam.handle_anam(handler, ctx, '/local/chat/anam-session', {'max_session_length_seconds': 'bad'}) is True  # type: ignore[arg-type]
    assert handler.responses[-1] == (200, {'session_token': 'tok-1', 'max_session_length_seconds': 180})

    assert routes_anam.handle_anam(handler, ctx, '/local/chat/unknown', {}) is False  # type: ignore[arg-type]


def test_anam_routes_over_http_respect_local_guards(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    path = tmp_path / 'private' / 'providers.json'
    monkeypatch.setattr('quzhou_ip.studio_server.ProviderSettingsStore', lambda: ProviderSettingsStore(path))
    monkeypatch.setenv('QUZHOU_LOCAL_CHAT', '1')
    monkeypatch.setenv('QUZHOU_STUDIO_TOKEN', 'anam-tok')

    server = studio_server.create_studio_server('127.0.0.1', 0, PROJECT_ROOT)
    worker = Thread(target=server.serve_forever, daemon=True)
    worker.start()
    origin = f'http://127.0.0.1:{server.server_port}'
    try:
        with httpx.Client(base_url=origin, headers={'Origin': origin, 'X-Studio-Token': 'anam-tok'}) as client:
            resp = client.post('/local/chat/anam-config', json={})
            assert resp.status_code == 200
            assert resp.json()['configured'] is False
            assert resp.headers['Cache-Control'] == 'no-store'

            bad = client.post('/local/chat/anam-session', json=[])
            assert bad.status_code == 400
    finally:
        server.shutdown()
        server.server_close()


def test_studio_server_facade_reexports_and_mcp_decoupled():
    assert studio_server.StudioJobManager is StudioJobManager
    assert studio_server.build_overview_payload is build_overview_payload
    assert studio_server.list_campaigns_summary is list_campaigns_summary
    assert studio_server.load_campaign_detail is load_campaign_detail
    assert studio_server.trash_campaign is trash_campaign

    proc = subprocess.run(
        [
            sys.executable,
            '-c',
            "import sys, quzhou_ip.studio_mcp; print('quzhou_ip.studio_server' in sys.modules)",
        ],
        capture_output=True,
        text=True,
        cwd=PROJECT_ROOT,
        check=True,
    )
    assert proc.stdout.strip() == 'False'
