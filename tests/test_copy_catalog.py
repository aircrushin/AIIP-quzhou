import json

import httpx
import pytest

from quzhou_ip.content_generator import generate_campaign_pack
from quzhou_ip.copy_catalog import Catalog, PINNED
from quzhou_ip.studio_ai import ServiceError, StudioAI


def test_dynamic_catalog(monkeypatch):
    catalog = Catalog()
    models = {'chat': {'modalities': {'input': ['text'], 'output': ['text']}},
              'audio': {'modalities': {'input': ['text'], 'output': ['audio']}}}
    item = {'models': models, 'npm': '@ai-sdk/openai-compatible', 'api': 'https://example.org/v1/'}
    data = {'new': item, 'openai': item, 'invalid': {**item, 'api': 'http://localhost'},
            'unsupported': {**item, 'npm': 'unknown'}}
    def fetch(url, **kw):
        assert url == 'https://models.dev/api.json' and 'headers' not in kw
        return httpx.Response(200, request=httpx.Request('GET', url), json=data)
    monkeypatch.setattr(httpx, 'get', fetch)
    assert not catalog.get()['stale']
    assert catalog.resolve('openai')['api'] == PINNED['openai']['api']
    assert not catalog.resolve('invalid') and not catalog.resolve('unsupported')
    assert [m['id'] for m in catalog.resolve('new')['models']] == ['chat']
    monkeypatch.setattr('quzhou_ip.studio_ai.catalog', catalog)
    job = {'copy_provider': 'new', 'copy_model': 'manual', 'copy_key': 'secret'}
    with pytest.raises(ServiceError, match='地址'):
        StudioAI.parse_job({**job, 'copy_api': 'https://wrong.example.org'}, '', True)
    StudioAI.parse_job({**job, 'copy_api': 'https://example.org/v1'}, '', True)
    data.clear()
    assert not catalog.get()['stale']
    catalog.next_attempt = 0
    assert catalog.get(refresh=True)['stale'] and catalog.resolve('new')


@pytest.mark.parametrize('provider', ['openai', 'deepseek', 'anthropic', 'google'])
def test_direct_copy(monkeypatch, provider):
    def post(url, **kwargs):
        headers = kwargs['headers']
        assert kwargs['json']['model'] == 'user-selected'
        text = json.dumps({'douyin': {'title': '夜游', 'spoken_script': '作揖有礼', 'caption_body': '你好'}})
        api = PINNED[provider]['api']
        if provider == 'anthropic':
            assert url == api + '/messages' and headers['x-api-key'] == 'test'
            body = {'content': [{'type': 'thinking'}, {'type': 'text', 'text': f'```json\n{text}\n```'}]}
        else:
            assert url == api + '/chat/completions' and headers['Authorization'] == 'Bearer test'
            body = {'choices': [{'message': {'content': text}}]}
        return httpx.Response(200, request=httpx.Request('POST', url), json=body)
    monkeypatch.setattr(httpx, 'post', post)
    cfg = StudioAI.parse_job({'copy_provider': provider, 'copy_model': 'user-selected', 'copy_key': 'test'}, '', True)
    pack = generate_campaign_pack(selected_platforms=['douyin'], studio_ai=cfg)
    assert pack.scripts['douyin'].title == '夜游'


def test_never_reuse_router_key():
    with pytest.raises(ServiceError, match='密钥'):
        StudioAI.parse_job({'copy_provider': 'openai', 'copy_model': 'id', 'openrouter_key': 'old'}, '', True)
