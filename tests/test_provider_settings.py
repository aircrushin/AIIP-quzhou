from pathlib import Path
from threading import Thread

import httpx
import pytest

from quzhou_ip.config_loader import PROJECT_ROOT
from quzhou_ip.provider_settings import ProviderSettingsStore
from quzhou_ip.studio_ai import ServiceError
from quzhou_ip.studio_server import StudioJobManager, create_studio_server


def test_persist_replace_and_clear_provider_settings(tmp_path):
    path = tmp_path / 'private' / 'settings.json'
    store = ProviderSettingsStore(path)
    assert store.load().status() == {'region': 'cn', 'minimax': False, 'sync': False, 'volc': False, 'volc_access_key': False, 'volc_secret_key': False, 'volc_sts_token': False, 'volc_app_id': False, 'rtc_app_id': False, 'rtc_app_key': False, 'volc_role_url': False}
    store.save({'region': 'global', 'minimax_key': 'fixture-mm', 'sync_key': 'fixture-sync'})
    assert path.stat().st_mode & 0o777 == 0o600
    assert path.parent.stat().st_mode & 0o777 == 0o700
    reopened = ProviderSettingsStore(path)
    assert reopened.load().status() == {'region': 'global', 'minimax': True, 'sync': True, 'volc': False, 'volc_access_key': False, 'volc_secret_key': False, 'volc_sts_token': False, 'volc_app_id': False, 'rtc_app_id': False, 'rtc_app_key': False, 'volc_role_url': False}
    assert 'fixture-' not in repr(reopened.load()) + reopened.load().model_dump_json()
    with pytest.raises(ServiceError, match='更换'):
        store.save({'region': 'cn'})
    store.save({'sync_key': None})
    assert reopened.load().status() == {'region': 'global', 'minimax': True, 'sync': False, 'volc': False, 'volc_access_key': False, 'volc_secret_key': False, 'volc_sts_token': False, 'volc_app_id': False, 'rtc_app_id': False, 'rtc_app_key': False, 'volc_role_url': False}
    store.save({'region': 'cn', 'minimax_key': None})
    assert not reopened.load().minimax_key
    store.save({'volc_access_key': 'fixture-ak', 'volc_secret_key': 'fixture-sk', 'volc_sts_token': 'fixture-sts',
                'volc_app_id': 'fixture-volc-appid', 'rtc_app_id': 'fixture-rtc-appid',
                'rtc_app_key': 'fixture-rtc-appkey', 'volc_role_url': 'https://example.invalid/quyouli.jpg'})
    creds = reopened.get_volc_credentials()
    assert creds['access_key_id'] == 'fixture-ak'
    assert creds['sts_token'] == 'fixture-sts'
    assert creds['role_url'].endswith('quyouli.jpg')
    assert reopened.load().status()['volc'] is True
    assert 'fixture-' not in reopened.load().model_dump_json()
    store.save({'volc_role_url': None})
    assert reopened.load().status()['volc'] is False


def test_saved_minimax_only_supplies_requested_service(tmp_path):
    store = ProviderSettingsStore(tmp_path / 'settings.json')
    store.save({'region': 'global', 'minimax_key': 'fixture-mm', 'sync_key': 'fixture-sync'})
    local = {'ai': {'speech_provider': 'macos_say'}}
    assert store.use_minimax(local) is local
    speech = {'ai': {'minimax_key': '', 'speech_model': 'speech-2.8-turbo', 'region': 'cn'}}
    assert store.use_minimax(speech) == {'ai': {'minimax_key': 'fixture-mm', 'speech_model': 'speech-2.8-turbo', 'region': 'global'}}
    assert speech['ai']['minimax_key'] == ''


def test_local_settings_to_export_without_reentering_keys(tmp_path, monkeypatch):
    path = tmp_path / 'private' / 'providers.json'
    monkeypatch.setattr('quzhou_ip.studio_server.ProviderSettingsStore', lambda: ProviderSettingsStore(path))
    monkeypatch.setenv('QUZHOU_LOCAL_CHAT', '1')
    monkeypatch.setenv('QUZHOU_STUDIO_TOKEN', 'fixture-studio')
    calls = []

    def start(_manager, req):
        calls.append(req)
        return {'job_id': 'fixture-job'}

    monkeypatch.setattr(StudioJobManager, 'start_chat_render', start)
    server = create_studio_server('127.0.0.1', 0, PROJECT_ROOT)
    worker = Thread(target=server.serve_forever, daemon=True)
    worker.start()
    origin = f'http://127.0.0.1:{server.server_port}'
    options = {'confirmed': True, 'speech_model': 'speech-2.8-turbo', 'video_model': 'MiniMax-Hailuo-2.3-Fast',
               'sync_model': 'lipsync-2', 'scenes': ['shuitingmen_gate']}
    film = {'engine': 'cloud_film', 'platform': 'douyin', 'cloud': options, 'draft': {'title': '水亭门', 'shots': [
        {'text': '来水亭门看飞檐。', 'action': 'action_zuoyi', 'scene': 'shuitingmen_gate'}]}}
    try:
        with httpx.Client(base_url=origin, headers={'Origin': origin, 'X-Studio-Token': 'fixture-studio'}) as client:
            settings = '/local/chat/provider-settings'
            render = '/local/chat/render'
            assert client.post(settings, json={}, headers={'Origin': 'https://other.example'}).status_code == 403
            assert client.post(settings, json={}, headers={'X-Forwarded-Host': 'other.example'}).status_code == 403
            assert client.post(settings, json={}, headers={'X-Studio-Token': ''}).status_code == 401
            assert client.post(render, json=film).status_code == 400
            saved = client.post(settings, json={'region': 'global', 'minimax_key': 'fixture-mm', 'sync_key': 'fixture-sync'})
            assert saved.json() == {'region': 'global', 'minimax': True, 'sync': True, 'volc': False, 'volc_access_key': False, 'volc_secret_key': False, 'volc_sts_token': False, 'volc_app_id': False, 'rtc_app_id': False, 'rtc_app_key': False, 'volc_role_url': False}
            assert saved.headers['Cache-Control'] == 'no-store'
            assert 'Access-Control-Allow-Origin' not in saved.headers
            assert client.post(settings, json={}).json() == saved.json()
            assert client.post(render, json={**film, 'cloud': {**options, 'minimax_key': 'wrong'}}).status_code == 400
            assert client.post(render, json={**film, 'cloud': {**options, 'speech_model': 'unknown'}}).status_code == 400
            assert client.post(render, json=film).status_code == 202
            assert calls[0].cloud.region == 'global'
            assert calls[0].cloud.minimax_key.get_secret_value() == 'fixture-mm'
            assert calls[0].cloud.sync_key.get_secret_value() == 'fixture-sync'
            assert calls[0].cloud.video_model == 'MiniMax-Hailuo-2.3-Fast'
            assert 'fixture-' not in calls[0].model_dump_json() + repr(calls[0])
            assert client.post(settings, json={'sync_key': None}).json()['sync'] is False
            assert client.post(render, json=film).status_code == 400
            assert client.post(render, json={**film, 'cloud': {**options, 'sync_model': None}}).status_code == 202
            assert calls[1].cloud.sync_key is None
            assert client.post(settings, json={'minimax_key': None}).json()['minimax'] is False
            assert client.post(render, json=film).status_code == 400
            volc = client.post('/local/chat/volc-config', json={})
            assert volc.status_code == 200
            assert volc.json()['configured'] is False
            assert len(volc.json()['missing']) == 6
            assert '衢有礼' in volc.json()['default_system_prompt']
            assert client.post('/local/chat/volc-session', json={}).status_code == 400
            assert client.post(settings, json={
                'volc_access_key': 'fixture-ak', 'volc_secret_key': 'fixture-sk',
                'volc_app_id': 'fixture-appid', 'rtc_app_id': 'fixture-rtc',
                'rtc_app_key': 'fixture-rtc-key', 'volc_role_url': 'https://example.invalid/q.jpg',
            }).json()['volc'] is True
    finally:
        server.shutdown()
        server.server_close()
        worker.join()
