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
from quzhou_ip.errors import ServiceError
from quzhou_ip.engines import volc_live
from quzhou_ip.provider_settings import ProviderSettingsStore
from quzhou_ip.server import routes_volc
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


def test_routes_volc_unit_without_http_server(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    ctx = _make_context(tmp_path)
    handler = _FakeHandler()

    assert routes_volc.handle_volc(handler, ctx, '/local/chat/volc-config', {}) is True  # type: ignore[arg-type]
    status, body = handler.responses[-1]
    assert status == 200
    assert body['configured'] is False
    assert len(body['missing']) == 6
    assert body['defaults']['avatar_type'] == 'flowact-r1'
    assert '开场 - 招手' in body['action_prompts']
    assert '衢有礼' in body['default_system_prompt']

    ctx.provider_settings.save({
        'volc_access_key': 'fixture-ak', 'volc_secret_key': 'fixture-sk', 'volc_sts_token': 'fixture-sts',
        'volc_app_id': 'fixture-appid', 'rtc_app_id': 'fixture-rtc-id',
        'rtc_app_key': 'fixture-rtc-key', 'volc_role_url': 'https://example.invalid/q.jpg',
    })
    captured: dict = {}

    def fake_create(creds):
        captured['creds'] = creds
        return {'session_id': 'sess-1', 'live_id': 'live-1',
                'rtc': {'app_id': creds.rtc_app_id}, 'avatar_type': 'flowact-r1'}

    class FakeSession:
        def __init__(self) -> None:
            self.prompts: list[str] = []
            self.history: list[dict] = []
            self.stopped = False

        def send_prompt(self, prompt: str) -> None:
            self.prompts.append(prompt)

        def stop_audio(self) -> None:
            self.stopped = True

        def status(self) -> dict:
            return {'session_id': 'sess-1', 'speaking': False, 'closed': False, 'events': []}

    fake_session = FakeSession()
    closed: list[str] = []

    def fake_chat(session, **kw):
        captured['chat'] = {'user_text': kw['user_text'], 'has_ai': kw.get('complete_fn') is not None}
        return '欢迎来到衢州，我是衢有礼。'

    def fake_speak(session, *, text, root, tts, prompt=None):
        captured['speak'] = {'text': text, 'prompt': prompt}

    monkeypatch.setattr(volc_live, 'create_live_session', fake_create)
    monkeypatch.setattr(volc_live, 'get_live_session', lambda sid: fake_session)
    monkeypatch.setattr(volc_live, 'chat_with_session', fake_chat)
    monkeypatch.setattr(volc_live, 'speak_with_session', fake_speak)
    monkeypatch.setattr(volc_live, 'close_live_session', lambda sid: closed.append(sid))
    monkeypatch.setattr(routes_volc, '_ai_config', lambda payload: object())

    assert routes_volc.handle_volc(handler, ctx, '/local/chat/volc-session', {}) is True  # type: ignore[arg-type]
    assert handler.responses[-1][1]['session_id'] == 'sess-1'
    assert captured['creds'].access_key_id == 'fixture-ak'
    assert captured['creds'].sts_token == 'fixture-sts'
    assert captured['creds'].role_url.endswith('q.jpg')

    assert routes_volc.handle_volc(
        handler, ctx, '/local/chat/volc-chat',
        {'session_id': 'sess-1', 'text': '你好', 'ai': {}},
    ) is True  # type: ignore[arg-type]
    assert handler.responses[-1] == (200, {'reply': '欢迎来到衢州，我是衢有礼。', 'speaking': True})
    assert captured['chat']['user_text'] == '你好'

    assert routes_volc.handle_volc(
        handler, ctx, '/local/chat/volc-speak',
        {'session_id': 'sess-1', 'text': '打招呼', 'prompt': '开场 - 招手'},
    ) is True  # type: ignore[arg-type]
    assert captured['speak'] == {'text': '打招呼', 'prompt': '开场 - 招手'}

    assert routes_volc.handle_volc(
        handler, ctx, '/local/chat/volc-prompt',
        {'session_id': 'sess-1', 'prompt': '开场 - 招手'},
    ) is True  # type: ignore[arg-type]
    assert fake_session.prompts == ['开场 - 招手']
    with pytest.raises(ServiceError, match='不支持的动作'):
        routes_volc.handle_volc(
            handler, ctx, '/local/chat/volc-prompt',
            {'session_id': 'sess-1', 'prompt': '任意动作'},
        )
    assert routes_volc.handle_volc(handler, ctx, '/local/chat/volc-stop', {'session_id': 'sess-1'}) is True  # type: ignore[arg-type]
    assert fake_session.stopped is True
    assert routes_volc.handle_volc(handler, ctx, '/local/chat/volc-status', {'session_id': 'sess-1'}) is True  # type: ignore[arg-type]
    assert handler.responses[-1][1]['session_id'] == 'sess-1'
    assert routes_volc.handle_volc(handler, ctx, '/local/chat/volc-close', {'session_id': 'sess-1'}) is True  # type: ignore[arg-type]
    assert closed == ['sess-1']

    assert routes_volc.handle_volc(handler, ctx, '/local/chat/unknown', {}) is False  # type: ignore[arg-type]


def test_volc_routes_over_http_respect_local_guards(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    path = tmp_path / 'private' / 'providers.json'
    monkeypatch.setattr('quzhou_ip.studio_server.ProviderSettingsStore', lambda: ProviderSettingsStore(path))
    monkeypatch.setenv('QUZHOU_LOCAL_CHAT', '1')
    monkeypatch.setenv('QUZHOU_STUDIO_TOKEN', 'volc-tok')

    server = studio_server.create_studio_server('127.0.0.1', 0, PROJECT_ROOT)
    worker = Thread(target=server.serve_forever, daemon=True)
    worker.start()
    origin = f'http://127.0.0.1:{server.server_port}'
    try:
        with httpx.Client(base_url=origin, headers={'Origin': origin, 'X-Studio-Token': 'volc-tok'}) as client:
            resp = client.post('/local/chat/volc-config', json={})
            assert resp.status_code == 200
            assert resp.json()['configured'] is False
            assert resp.headers['Cache-Control'] == 'no-store'

            assert client.post('/local/chat/volc-session', json={}).status_code == 400
            assert client.post('/local/chat/volc-chat', json=['not-a-dict']).status_code == 400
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
