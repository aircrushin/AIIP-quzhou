"""Mac local defaults and the Wav2Lip worker boundary (no weights required)."""
from pathlib import Path
import runpy
from types import SimpleNamespace

import pytest

from quzhou_ip.config_loader import PROJECT_ROOT, default_avatar_provider, load_runtime
from quzhou_ip.engines import avatar_engines
from quzhou_ip.studio_ai import ServiceError, StudioAI


def test_mac_default_and_manual_preview(monkeypatch):
    cfg = load_runtime()['avatar']
    monkeypatch.setattr('sys.platform', 'darwin')
    assert default_avatar_provider(cfg) == 'wav2lip'
    assert default_avatar_provider({**cfg, 'macos_provider': 'local_preview'}) == 'local_preview'
    assert cfg['wav2lip']['delay_frames'] == 2
    for provider in ('wav2lip', 'local_preview'):
        for speech in ('macos_say', 'edge_tts'):
            job = StudioAI.parse_job({'copy_provider': 'template', 'speech_provider': speech}, provider, False)
            assert job.speech_provider == speech
    monkeypatch.setattr('sys.platform', 'linux')
    assert default_avatar_provider(cfg) == cfg['provider']
    with pytest.raises(ServiceError, match='Mac'):
        StudioAI.parse_job({'copy_provider': 'template', 'speech_provider': 'edge_tts'}, 'wav2lip', False)


def test_worker_uses_full_voice_and_delay(monkeypatch, tmp_path: Path):
    calls = []
    monkeypatch.setattr('sys.platform', 'darwin')
    monkeypatch.setattr(avatar_engines, '_prepare_choreographed_base_video', lambda **kw: (None, None))
    monkeypatch.setattr(avatar_engines, 'compose_platform_video', lambda **kw: (None, None))
    monkeypatch.setattr(avatar_engines.subprocess, 'run', lambda args, check: calls.append(args))
    base = tmp_path / 'base.mp4'
    base.touch()
    script = SimpleNamespace(platform='douyin', title='test', cover_headline='', spoken_script='', resolution='1080x1920')
    voice = SimpleNamespace(duration_sec=6.01, wav_path=tmp_path/'voice.wav', audio_path=tmp_path/'voice.mp3',
                            subtitle_srt_path=tmp_path/'voice.srt')
    cfg = load_runtime()['avatar']
    result = avatar_engines.get_avatar_engine(default_avatar_provider(cfg)).render(
        script, voice, tmp_path/'cover.png', tmp_path/'douyin_final.mp4', cfg,
        {'cinematic_edit': {'enabled': False}}, base_video_path=base,
    )
    assert result.provider == 'wav2lip'
    assert len(calls) == 1
    assert calls[0][1] == '-IB'
    assert calls[0][-5:] == [str(base), str(voice.wav_path), str(tmp_path/'douyin_lipsync_raw.mp4'), '151', '2']


def test_vision_extra_candidate_is_not_selected_by_order():
    pytest.importorskip('cv2')
    pytest.importorskip('numpy')
    select = runpy.run_path(str(PROJECT_ROOT/'quyouli-film/lipsync-test/lip_frames.py'))['single_face_track']
    face = {'outer': [[335, 385], [405, 389]]}
    next_face = {'outer': [[334, 385], [404, 389]]}
    extra = {'outer': [[502, 955], [530, 967]]}
    for candidates in ([extra, next_face], [next_face, extra]):
        assert select([[face], candidates, [face]]) == [face, next_face, face]
    with pytest.raises(ValueError, match='Ambiguous'):
        select([[face], [face, next_face], [face]])
    with pytest.raises(ValueError, match='Missing'):
        select([[face], [], [face]])
