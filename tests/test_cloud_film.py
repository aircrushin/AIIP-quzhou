from datetime import datetime
import wave

import pytest
from pydantic import ValidationError

from quzhou_ip import chat_render
from quzhou_ip.config_loader import PROJECT_ROOT
from quzhou_ip.engines.tts_engine import build_proportional_srt, build_srt_from_minimax_segments
from quzhou_ip.models import VoiceSynthesisResult
from quzhou_ip.studio_ai import ServiceError
from quzhou_ip.studio_chat import RenderRequest


def request(**cloud):
    draft = dict(title='水亭门', shots=[
        dict(text=text, action='action_zuoyi', scene=scene) for text, scene in (
            ('来水亭门看飞檐。', 'shuitingmen_gate'), ('从门洞往里走。', 'shuitingmen_gate'),
            ('这张照片是那年的元宵灯会。', 'shuitingmen_lanterns'))])
    return dict(engine='cloud_film', platform='douyin', draft=draft,
                cloud={'minimax_key': 'fixture-speech', 'confirmed': True, **cloud})


@pytest.mark.parametrize('settings', [dict(confirmed=False), dict(minimax_key=''), dict(scenes=['absent']),
    dict(scenes=['shuitingmen_gate']*2), dict(sync_key='a b'), dict(speed=2)])
def test_reject_invalid_paid_requests(settings):
    with pytest.raises((ValidationError, ServiceError)):
        RenderRequest.model_validate(request(**settings))


@pytest.mark.parametrize('segment', [dict(text='改写的地点', time_begin=0, time_end=900),
    dict(text='水亭门', time_begin=0, time_end=3000), dict(text='水亭门', time_begin=None, time_end=900)])
def test_cloud_captions_stay_with_reviewed_shot(segment):
    srt = build_srt_from_minimax_segments([segment], '水亭门', 2, reviewed_shot=True)
    assert srt == build_proportional_srt('水亭门', 2)


@pytest.mark.parametrize('status', ['COMPLETED', 'FAILED'])
def test_sync_submits_once_and_downloads_without_key(tmp_path, monkeypatch, status):
    import httpx
    from quzhou_ip.engines import cloud_lipsync

    calls = []
    def respond(req):
        calls.append(req.method)
        if req.url.host == 'media.example':
            assert 'x-api-key' not in req.headers
            return httpx.Response(200, content=b'0000ftypisom')
        assert req.url.host == 'api.sync.so' and req.headers['x-api-key'] == 'fixture-sync'
        if req.method == 'POST':
            assert b'lipsync-2-pro' in req.content and b'name="audio"' in req.content and b'name="video"' in req.content
            return httpx.Response(200, json={'id': 'job123'})
        assert req.url.path.endswith('/job123')
        return httpx.Response(200, json={'status': status, 'outputUrl': 'https://media.example/movie'})

    client = httpx.Client(transport=httpx.MockTransport(respond))
    monkeypatch.setattr(httpx, 'Client', lambda **kwargs: client)
    monkeypatch.setattr(cloud_lipsync, '_ffprobe_duration', lambda _: 2)
    video, audio, output = [tmp_path / name for name in ('actions.mp4', 'voice.wav', 'out.mp4')]
    video.write_bytes(b'video')
    audio.write_bytes(b'audio')
    key = RenderRequest.model_validate(request(sync_key='fixture-sync', sync_model='lipsync-2-pro')).cloud.sync_key
    if status == 'FAILED':
        with pytest.raises(ServiceError, match='Sync 未生成'):
            cloud_lipsync.synchronize(video, audio, output, key, 2)
        assert calls == ['POST', 'GET'] and not output.exists()
    else:
        cloud_lipsync.synchronize(video, audio, output, key, 2)
        assert calls == ['POST', 'GET', 'GET'] and output.read_bytes() == b'0000ftypisom'


def test_cloud_render_reuses_scene_and_persists_no_secrets(tmp_path, monkeypatch):
    req = RenderRequest.model_validate(request(scenes=['shuitingmen_gate'], sync_key='fixture-sync',
        sync_model='lipsync-2', speech_model='speech-2.8-turbo', video_model='MiniMax-Hailuo-2.3-Fast'))
    assert 'fixture-' not in req.model_dump_json() + repr(req)
    speech, clips, lip = [], [], []

    def synth(text, folder, stem, cfg, provider, voice):
        speech.append(text)
        assert provider == 'minimax_speech' and cfg[provider]['pcm_rate'] == 44100
        assert cfg[provider]['model'] == 'speech-2.8-turbo'
        wav, srt = folder / 'line.wav', folder / 'line.srt'
        with wave.open(str(wav), 'wb') as f:
            f.setparams((1, 2, 44100, 0, 'NONE', 'not compressed'))
            f.writeframes(b'\x00\x00' * 88200)
        srt.write_text(build_proportional_srt(text, 2))
        return VoiceSynthesisResult(provider=provider, audio_path=wav, wav_path=wav, subtitle_srt_path=srt, duration_sec=2)

    def generate(provider, cfg, source, title, output, *, landscape):
        assert landscape and provider == 'minimax' and source.name == 'shuitingmen_gate.jpg'
        assert cfg.video_model == 'MiniMax-Hailuo-2.3-Fast'
        clips.append(output)

    def sync(raw, audio, output, key, duration, *, model):
        assert duration == 6 and key.get_secret_value() == 'fixture-sync'
        assert model == 'lipsync-2'
        lip.append(output)

    def compose(*, raw_video, director_plan, srt_path, **kwargs):
        assert raw_video == lip[0]
        assert [p.media_path for p in director_plan.broll_inserts][:2] == clips * 2
        cues = chat_render.parse_srt(srt_path)
        assert [c.start_sec for c in cues] == [0, 2, 4]

    monkeypatch.setattr(chat_render, 'synthesize_voice', synth)
    monkeypatch.setattr(chat_render.cloud_video, 'generate_clip', generate)
    monkeypatch.setattr(chat_render.cloud_lipsync, 'synchronize', sync)
    monkeypatch.setattr(chat_render, 'compose_platform_video', compose)
    for symbol in ('render_platform_cover', 'render_video_hud_overlay', '_assemble',
                   'export_publish_bundles', '_render_dashboard_html'):
        monkeypatch.setattr(chat_render, symbol, lambda *a, **k: None)
    chat_render._render_into(req, PROJECT_ROOT, tmp_path, datetime.now(), lambda _: None)
    assert len(speech) == 3 and len(clips) == len(lip) == 1
    assert 'fixture-' not in (tmp_path / 'campaign_pack.json').read_text()
