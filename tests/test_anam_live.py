from pathlib import Path
import json

import httpx
from pydantic import SecretStr
import pytest

from quzhou_ip.engines import anam_live
from quzhou_ip.studio_ai import ServiceError


class _FakeResponse:
    def __init__(self, status_code: int, body: dict):
        self.status_code = status_code
        self._body = body
        self.request = httpx.Request('GET', 'https://api.anam.ai')

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            raise httpx.HTTPStatusError('err', request=self.request, response=self)  # type: ignore[arg-type]

    def json(self) -> dict:
        return self._body


def test_build_quyouli_system_prompt_includes_persona_and_counties():
    prompt = anam_live.build_quyouli_system_prompt()
    assert '衢有礼' in prompt
    assert '水亭门' in prompt
    assert '龙游石窟' in prompt
    assert '严禁编造' in prompt


def test_fetch_catalog_prioritizes_quyouli_avatar_and_chinese_voice(monkeypatch: pytest.MonkeyPatch):
    calls: list[str] = []

    class FakeClient:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def get(self, url: str, params=None, headers=None):
            calls.append(url)
            assert headers['Authorization'] == 'Bearer anam-test-key'
            if url.endswith('/v1/avatars'):
                return _FakeResponse(200, {
                    'data': [
                        {'id': 'stock-1', 'displayName': 'Cara', 'variantName': 'sofa', 'imageUrl': 'https://storage.googleapis.com/anam-public-assets/cara.jpg'},
                        {'id': 'custom-3d', 'displayName': 'QuYouli 3D', 'variantName': '', 'imageUrl': 'https://cdn.example/qyl-3d.jpg'},
                        {'id': 'custom-qyl', 'displayName': 'QuYouli Realistic', 'variantName': '', 'imageUrl': 'https://cdn.example/qyl.jpg'},
                    ],
                    'meta': {'lastPage': 1, 'next': None},
                })
            if url.endswith('/v1/voices'):
                return _FakeResponse(200, {
                    'data': [
                        {'id': 'en-1', 'displayName': 'Cara', 'gender': 'female', 'country': 'US', 'provider': 'ELEVENLABS', 'description': ''},
                        {'id': anam_live.DEFAULT_VOICE_ID, 'displayName': 'Xinyi', 'gender': 'female', 'country': 'China', 'provider': 'ELEVENLABS', 'description': 'Chinese female'},
                    ],
                })
            if url.endswith('/v1/llms'):
                return _FakeResponse(200, {
                    'data': [
                        {'id': 'other-llm', 'displayName': 'Other', 'modelName': 'other', 'llmFormat': 'OPENAI'},
                        {'id': anam_live.DEFAULT_LLM_ID, 'displayName': 'Gemini 2.5 Flash', 'modelName': 'gemini-2.5-flash', 'llmFormat': 'GOOGLE'},
                    ],
                })
            raise AssertionError(url)

    monkeypatch.setattr(anam_live.httpx, 'Client', FakeClient)
    catalog = anam_live.fetch_catalog(SecretStr('anam-test-key'))
    assert catalog['defaults']['avatar_id'] == 'custom-qyl'
    assert catalog['defaults']['voice_id'] == anam_live.DEFAULT_VOICE_ID
    assert catalog['defaults']['llm_id'] == anam_live.DEFAULT_LLM_ID
    assert [item['id'] for item in catalog['avatars'][:2]] == ['custom-qyl', 'custom-3d']
    assert catalog['avatars'][0]['is_custom'] is True
    assert catalog['voices'][0]['is_chinese'] is True
    assert len(calls) == 3


def test_create_session_token_sends_chinese_persona_and_clamps_duration(monkeypatch: pytest.MonkeyPatch):
    captured: dict = {}

    class FakeClient:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def post(self, url: str, headers=None, json=None):
            captured['url'] = url
            captured['headers'] = headers
            captured['json'] = json
            return _FakeResponse(200, {'sessionToken': 'tok-live-123'})

    monkeypatch.setattr(anam_live.httpx, 'Client', FakeClient)
    result = anam_live.create_session_token(
        SecretStr('anam-secret'),
        avatar_id='av-1',
        voice_id='vo-1',
        llm_id='llm-1',
        system_prompt='你是衢有礼。',
        max_session_length_seconds=9999,
    )
    assert result['session_token'] == 'tok-live-123'
    assert result['max_session_length_seconds'] == 600
    assert captured['url'] == 'https://api.anam.ai/v1/auth/session-token'
    assert captured['json']['personaConfig']['languageCode'] == 'zh'
    assert captured['json']['personaConfig']['maxSessionLengthSeconds'] == 600
    assert 'anam-secret' not in json.dumps(result)


def test_create_oneshot_avatar_rejects_unknown_style(tmp_path: Path):
    with pytest.raises(ServiceError, match='不支持的形象风格'):
        anam_live.create_oneshot_avatar(SecretStr('anam-secret'), tmp_path, style='../etc/passwd')


def test_create_oneshot_avatar_compresses_oversized_portrait(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    import os
    from PIL import Image

    image = tmp_path / 'assets/avatar/quyouli_virtual_3d.png'
    image.parent.mkdir(parents=True)
    Image.frombytes('RGB', (480, 480), os.urandom(480 * 480 * 3)).save(image, format='PNG')
    original_size = image.stat().st_size
    monkeypatch.setattr(anam_live, '_MAX_AVATAR_UPLOAD_BYTES', original_size - 1)
    captured: dict = {}

    class FakeClient:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def post(self, url: str, headers=None, data=None, files=None):
            name, handle, content_type = files['imageFile']
            captured['name'] = name
            captured['type'] = content_type
            captured['size'] = len(handle.read())
            captured['display'] = data['displayName']
            return _FakeResponse(201, {
                'id': 'id-3d',
                'displayName': 'QuYouli 3D',
                'imageUrl': 'https://cdn.example/3d.jpg',
            })

    monkeypatch.setattr(anam_live.httpx, 'Client', FakeClient)
    result = anam_live.create_oneshot_avatar(SecretStr('anam-secret'), tmp_path, style='virtual_3d')
    assert result['id'] == 'id-3d'
    assert result['is_custom'] is True
    assert captured['display'] == 'QuYouli 3D'
    assert captured['type'] == 'image/jpeg'
    assert captured['name'].endswith('.jpg')
    assert captured['size'] <= original_size - 1
    assert image.stat().st_size == original_size


def test_resolve_anam_proxy_falls_back_to_system_proxy_when_only_no_proxy_is_set(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(anam_live.urllib.request, 'getproxies_environment', lambda: {'no': '127.0.0.1,localhost'})
    monkeypatch.setattr(anam_live, '_read_system_proxies', lambda host: {'https': 'http://127.0.0.1:7890'})
    assert anam_live._resolve_anam_proxy() == 'http://127.0.0.1:7890'

    captured_kwargs: dict = {}

    class FakeClient:
        def __init__(self, *args, **kwargs):
            captured_kwargs.update(kwargs)

    monkeypatch.setattr(anam_live.httpx, 'Client', FakeClient)
    anam_live._anam_client(20.0)
    assert captured_kwargs == {'timeout': 20.0, 'proxy': 'http://127.0.0.1:7890'}


def test_resolve_anam_proxy_respects_explicit_env_proxy_and_no_proxy_exclusions(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(anam_live, '_read_system_proxies', lambda host: {'https': 'http://127.0.0.1:7890'})

    monkeypatch.setattr(
        anam_live.urllib.request,
        'getproxies_environment',
        lambda: {'https': 'http://127.0.0.1:9999', 'no': '127.0.0.1,localhost'},
    )
    assert anam_live._resolve_anam_proxy() is None

    monkeypatch.setattr(anam_live.urllib.request, 'getproxies_environment', lambda: {'no': '*'})
    assert anam_live._resolve_anam_proxy() is None

    monkeypatch.setattr(anam_live.urllib.request, 'getproxies_environment', lambda: {'no': '.anam.ai'})
    assert anam_live._resolve_anam_proxy() is None


def test_resolve_anam_proxy_skips_unsupported_socks_only_system_proxy(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(anam_live.urllib.request, 'getproxies_environment', lambda: {'no': '127.0.0.1,localhost'})
    monkeypatch.setattr(anam_live, '_read_system_proxies', lambda host: {'all': 'socks5://127.0.0.1:7890'})
    assert anam_live._resolve_anam_proxy() is None


def test_fetch_catalog_reports_proxy_error_distinctly(monkeypatch: pytest.MonkeyPatch):
    class FailingClient:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def get(self, *args, **kwargs):
            raise httpx.ProxyError('proxy refused')

    monkeypatch.setattr(anam_live.httpx, 'Client', FailingClient)
    with pytest.raises(ServiceError, match='代理'):
        anam_live.fetch_catalog(SecretStr('anam-test-key'))
