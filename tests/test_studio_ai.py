import json

import httpx
import pytest
from PIL import Image

from quzhou_ip.content_generator import generate_campaign_pack
from quzhou_ip.engines.cloud_video import generate_clip
from quzhou_ip.engines.tts_engine import _minimax_speech_synthesize
from quzhou_ip.studio_ai import ServiceError, StudioAI


def test_preflight():
    with pytest.raises(ServiceError, match='OpenRouter'):
        StudioAI.parse_job({}, 'minimax', True)
    with pytest.raises(ServiceError, match='可灵'):
        StudioAI.parse_job({'copy_provider': 'template', 'minimax_key': 'test'}, 'kling', False)
    StudioAI.parse_job({'copy_provider': 'template'}, 'minimax', True)


def test_openrouter(monkeypatch):
    cfg = StudioAI(openrouter_key='only-this-task')
    def post(url, **kwargs):
        assert url.startswith('https://openrouter.ai/')
        assert kwargs['headers']['Authorization'] == 'Bearer only-this-task'
        text = json.dumps({'douyin': {'title': '夜游', 'spoken_script': '作揖有礼', 'caption_body': '你好'}})
        return httpx.Response(200, request=httpx.Request('POST', url), json={'choices': [{'message': {'content': text}}]})
    monkeypatch.setattr(httpx, 'post', post)
    pack = generate_campaign_pack(selected_platforms=['douyin'], studio_ai=cfg)
    assert pack.scripts['douyin'].caption_body == '你好'
    assert 'only-this-task' not in pack.model_dump_json()


def test_speech(monkeypatch, tmp_path):
    def post(url, **kwargs):
        assert url == 'https://api.minimax.io/v1/t2a_v2'
        assert kwargs['headers']['Authorization'] == 'Bearer speech-test'
        assert kwargs['json']['voice_setting']['voice_id'] == 'voice'
        return httpx.Response(200, request=httpx.Request('POST', url), json={'data': {'audio': 'abcd'}})
    monkeypatch.setattr(httpx, 'post', post)
    cfg = StudioAI(region='global', minimax_key='speech-test')
    _minimax_speech_synthesize('你好', {'studio_ai': cfg}, tmp_path / 'a.mp3', 'voice')
    assert (tmp_path / 'a.mp3').read_bytes() == bytes.fromhex('abcd')


@pytest.mark.parametrize('provider', ['minimax', 'kling', 'seedance'])
def test_video(monkeypatch, tmp_path, provider):
    url = 'https://cdn.example/clip.mp4'
    cfg = StudioAI(minimax_key='mm', ark_key='ark', kling_access='ak', kling_secret='sk', video_model='model')
    def handle(req):
        if str(req.url) == url:
            assert 'Authorization' not in req.headers
            return httpx.Response(200, content=b'0000ftypisom')
        assert req.headers['Authorization'].startswith('Bearer ')
        if req.method == 'POST':
            data = json.loads(req.content)
            assert data.get('model', data.get('model_name')) == 'model'
            return httpx.Response(200, json={'id': '1', 'task_id': '1', 'data': {'task_id': '1'}})
        if provider == 'minimax':
            if req.url.path.endswith('retrieve'):
                return httpx.Response(200, json={'file': {'download_url': url}})
            return httpx.Response(200, json={'status': 'Success', 'file_id': '2'})
        if provider == 'kling':
            return httpx.Response(200, json={'data': {'task_status': 'succeed', 'task_result': {'videos': [{'url': url}]}}})
        return httpx.Response(200, json={'status': 'succeeded', 'content': {'video_url': url}})
    client = httpx.Client(transport=httpx.MockTransport(handle))
    monkeypatch.setattr(httpx, 'Client', lambda **kw: client)
    Image.new('RGB', (32, 32)).save(tmp_path / 'in.png')
    generate_clip(provider, cfg, tmp_path / 'in.png', '测试', tmp_path / 'out.mp4')
    assert (tmp_path / 'out.mp4').stat().st_size == 12


def test_mac_local_mode(monkeypatch):
    settings = {'copy_provider': 'template', 'speech_provider': 'macos_say'}
    monkeypatch.setattr('sys.platform', 'darwin')
    cfg = StudioAI.parse_job(settings, 'local_preview', False)
    assert cfg.speech_provider == 'macos_say'
    with pytest.raises(ServiceError, match='Mac'):
        StudioAI.parse_job(settings, 'minimax', False)
    monkeypatch.setattr('sys.platform', 'linux')
    with pytest.raises(ServiceError, match='Mac'):
        StudioAI.parse_job(settings, 'local_preview', False)
