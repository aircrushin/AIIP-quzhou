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
    assert store.load().status() == {'region': 'cn', 'minimax': False, 'sync': False, 'openrouter': False, 'openrouter_model': '', 'volc': False, 'volc_access_key': False, 'volc_secret_key': False, 'volc_sts_token': False, 'volc_app_id': False, 'rtc_app_id': False, 'rtc_app_key': False, 'volc_role_url': False}
    store.save({'region': 'global', 'minimax_key': 'fixture-mm', 'sync_key': 'fixture-sync'})
    assert path.stat().st_mode & 0o777 == 0o600
    assert path.parent.stat().st_mode & 0o777 == 0o700
    reopened = ProviderSettingsStore(path)
    assert reopened.load().status() == {'region': 'global', 'minimax': True, 'sync': True, 'openrouter': False, 'openrouter_model': '', 'volc': False, 'volc_access_key': False, 'volc_secret_key': False, 'volc_sts_token': False, 'volc_app_id': False, 'rtc_app_id': False, 'rtc_app_key': False, 'volc_role_url': False}
    assert 'fixture-' not in repr(reopened.load()) + reopened.load().model_dump_json()
    with pytest.raises(ServiceError, match='更换'):
        store.save({'region': 'cn'})
    store.save({'sync_key': None})
    assert reopened.load().status() == {'region': 'global', 'minimax': True, 'sync': False, 'openrouter': False, 'openrouter_model': '', 'volc': False, 'volc_access_key': False, 'volc_secret_key': False, 'volc_sts_token': False, 'volc_app_id': False, 'rtc_app_id': False, 'rtc_app_key': False, 'volc_role_url': False}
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
            assert saved.json() == {'region': 'global', 'minimax': True, 'sync': True, 'openrouter': False, 'openrouter_model': '', 'volc': False, 'volc_access_key': False, 'volc_secret_key': False, 'volc_sts_token': False, 'volc_app_id': False, 'rtc_app_id': False, 'rtc_app_key': False, 'volc_role_url': False}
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


def test_saved_openrouter_key_feeds_live_slicer_ai(tmp_path):
    store = ProviderSettingsStore(tmp_path / 'settings.json')
    assert store.openrouter_ai() == {}
    with pytest.raises(Exception):
        store.save({'openrouter_model': 'not a model id'})
    store.save({'openrouter_key': 'fixture-or', 'openrouter_model': 'z-ai/glm-5.3-flash'})
    status = store.load().status()
    assert status['openrouter'] is True and status['openrouter_model'] == 'z-ai/glm-5.3-flash'
    assert 'fixture-or' not in store.load().model_dump_json()
    assert store.openrouter_ai() == {'copy_provider': 'openrouter', 'copy_key': 'fixture-or',
                                     'copy_api': 'https://openrouter.ai/api/v1',
                                     'copy_model': 'z-ai/glm-5.3-flash'}
    store.save({'openrouter_key': None})
    assert store.openrouter_ai() == {}
    assert store.load().openrouter_model == 'z-ai/glm-5.3-flash'


def test_live_slicer_route_uses_saved_openrouter_key_only_for_model_rerank(tmp_path, monkeypatch):
    path = tmp_path / 'private' / 'providers.json'
    monkeypatch.setattr('quzhou_ip.studio_server.ProviderSettingsStore', lambda: ProviderSettingsStore(path))
    monkeypatch.setenv('QUZHOU_LOCAL_CHAT', '1')
    monkeypatch.setenv('QUZHOU_STUDIO_TOKEN', 'fixture-studio')
    seen = []
    monkeypatch.setattr('quzhou_ip.server.routes_live_slicer.analyze_livestream',
                        lambda root, payload: seen.append(payload) or {'slices': []})
    server = create_studio_server('127.0.0.1', 0, PROJECT_ROOT)
    worker = Thread(target=server.serve_forever, daemon=True)
    worker.start()
    origin = f'http://127.0.0.1:{server.server_port}'
    url = '/api/live-slicer/analyze'
    saved_ai = {'copy_provider': 'openrouter', 'copy_key': 'fixture-or',
                'copy_api': 'https://openrouter.ai/api/v1', 'copy_model': 'deepseek/deepseek-v4.1-flash-1214'}
    try:
        headers = {'Origin': origin, 'X-Studio-Token': 'fixture-studio'}
        with httpx.Client(base_url=origin, headers=headers) as client:
            assert client.post('/local/chat/provider-settings',
                               json={'openrouter_key': 'fixture-or',
                                     'openrouter_model': 'deepseek/deepseek-v4.1-flash-1214'}).json()['openrouter'] is True
            client.post(url, json={'source_id': 'demo:x'})                                  # 本地规则
            client.post(url, json={'source_id': 'demo:x', 'ai_rerank': 'model'})            # 无 ai 块
            # 本地模式页面总是带上空的 copy_key：补齐为本机保存的密钥与模型
            client.post(url, json={'source_id': 'demo:x', 'ai_rerank': 'model',
                                   'ai': {'copy_provider': 'openrouter', 'copy_key': '', 'copy_api': '', 'copy_model': ''}})
            client.post(url, json={'source_id': 'demo:x', 'ai_rerank': 'model',
                                   'ai': {'copy_provider': 'openrouter', 'copy_key': '', 'copy_model': 'z-ai/glm-5.3-flash'}})
            client.post(url, json={'source_id': 'demo:x', 'ai_rerank': 'model',
                                   'ai': {'copy_provider': 'openrouter', 'copy_key': 'request-key'}})
            client.post('/local/chat/provider-settings', json={'openrouter_key': None})
            client.post(url, json={'source_id': 'demo:x', 'ai_rerank': 'model',
                                   'ai': {'copy_provider': 'openrouter', 'copy_key': ''}})
    finally:
        server.shutdown()
        server.server_close()
        worker.join()
    assert 'ai' not in seen[0]                                  # 本地规则模式从不读取已保存密钥
    assert seen[1]['ai'] == saved_ai                            # 未带 ai 块时补齐
    assert seen[2]['ai'] == saved_ai                            # 空 copy_key 时补齐
    assert seen[3]['ai'] == {**saved_ai, 'copy_model': 'z-ai/glm-5.3-flash'}  # 表单选的模型优先
    assert seen[4]['ai']['copy_key'] == 'request-key'           # 请求显式带密钥时优先
    assert seen[5]['ai']['copy_key'] == ''                      # 已清除保存的密钥：不补齐，由分析给出明确报错


def test_live_slicer_route_fills_empty_ai_key_from_saved_openrouter(tmp_path, monkeypatch):
    path = tmp_path / 'private' / 'providers.json'
    monkeypatch.setattr('quzhou_ip.studio_server.ProviderSettingsStore', lambda: ProviderSettingsStore(path))
    monkeypatch.setenv('QUZHOU_LOCAL_CHAT', '1')
    monkeypatch.setenv('QUZHOU_STUDIO_TOKEN', 'fixture-studio')
    seen = []
    monkeypatch.setattr('quzhou_ip.server.routes_live_slicer.analyze_livestream',
                        lambda root, payload: seen.append(payload) or {'slices': []})
    server = create_studio_server('127.0.0.1', 0, PROJECT_ROOT)
    worker = Thread(target=server.serve_forever, daemon=True)
    worker.start()
    origin = f'http://127.0.0.1:{server.server_port}'
    try:
        with httpx.Client(base_url=origin, headers={'Origin': origin, 'X-Studio-Token': 'fixture-studio'}) as client:
            client.post('/local/chat/provider-settings',
                        json={'openrouter_key': 'fixture-or', 'openrouter_model': 'deepseek/deepseek-v4.1-flash-1214'})
            url = '/api/live-slicer/analyze'
            # 本地模式页面仍会带上空的 copy_key：应补齐为本机保存的密钥
            client.post(url, json={'source_id': 'demo:x', 'ai_rerank': 'model',
                                   'ai': {'copy_provider': 'openrouter', 'copy_key': '', 'copy_api': '', 'copy_model': ''}})
            client.post(url, json={'source_id': 'demo:x', 'ai_rerank': 'model',
                                   'ai': {'copy_provider': 'openrouter', 'copy_key': '', 'copy_model': 'z-ai/glm-5.3-flash'}})
    finally:
        server.shutdown()
        server.server_close()
        worker.join()
    assert seen[0]['ai'] == {'copy_provider': 'openrouter', 'copy_key': 'fixture-or',
                             'copy_api': 'https://openrouter.ai/api/v1',
                             'copy_model': 'deepseek/deepseek-v4.1-flash-1214'}
    assert seen[1]['ai']['copy_key'] == 'fixture-or'
    assert seen[1]['ai']['copy_model'] == 'z-ai/glm-5.3-flash'  # 表单里显式选的模型优先
