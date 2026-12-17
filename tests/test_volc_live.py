"""Tests for the Volcengine FlowAct-R1 live integration (presign, RTC token, session protocol)."""
from __future__ import annotations

import datetime as dt
import json
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import pytest
import websocket
from PIL import Image

from quzhou_ip.engines import volc_live
from quzhou_ip.errors import ServiceError

FULL_CREDS = volc_live.VolcLiveCredentials(
    access_key_id='AKIDTEST',
    secret_access_key='sk-test-secret',
    volc_app_id='2100000001',
    rtc_app_id='a' * 24,
    rtc_app_key='rtc-app-key-test',
    role_url='https://cdn.example.invalid/quyouli_real_3x4.jpg',
)

FIXED_TIME = dt.datetime(2026, 1, 2, 3, 4, 5, tzinfo=dt.timezone.utc)


class FakeWS:
    def __init__(self, ack: str) -> None:
        self.ack = ack
        self.sent: list[tuple[object, object]] = []
        self.closed = False
        self._recv_count = 0

    def send(self, data, opcode=None):
        self.sent.append((data, opcode))

    def recv(self):
        self._recv_count += 1
        if self._recv_count == 1:
            return self.ack
        raise RuntimeError('fake socket closed')

    def settimeout(self, value):
        pass

    def ping(self, *args, **kwargs):
        pass

    def close(self):
        self.closed = True


def test_presigned_url_shape_and_determinism():
    url = volc_live.generate_presigned_url(
        'AKIDTEST', 'sk-test-secret', expires=3600, request_time=FIXED_TIME,
    )
    parsed = urlparse(url)
    assert parsed.scheme == 'https'
    assert parsed.netloc == 'billing.volcengineapi.com'
    query = parse_qs(parsed.query)
    assert query['X-Algorithm'] == ['HMAC-SHA256']
    assert query['X-Credential'] == ['AKIDTEST/20260102/cn-beijing/avatar_streaming_auth/request']
    assert query['X-Date'] == ['20260102T030405Z']
    assert query['X-Expires'] == ['3600']
    signature = query['X-Signature'][0]
    assert len(signature) == 64 and all(c in '0123456789abcdef' for c in signature)

    again = volc_live.generate_presigned_url(
        'AKIDTEST', 'sk-test-secret', expires=3600, request_time=FIXED_TIME,
    )
    assert again == url
    other_key = volc_live.generate_presigned_url(
        'AKIDTEST', 'sk-other-secret', expires=3600, request_time=FIXED_TIME,
    )
    assert parse_qs(urlparse(other_key).query)['X-Signature'][0] != signature


def test_wss_token_matches_avatar_sdk_payload():
    token = volc_live.generate_wss_token('AKIDTEST', 'sk-test-secret')
    payload = json.loads(__import__('base64').b64decode(token))
    assert payload['url'] == 'https://visual.volcengineapi.com?Action=ConnectWebsocket&Version=2022-08-31'
    assert set(payload['header']) == {'Host', 'X-Date', 'Authorization'}
    assert payload['header']['Host'] == 'visual.volcengineapi.com'

    temp_token = volc_live.generate_wss_token('AKIDTEST', 'sk-test-secret', sts_token='sts-fixture')
    temp_payload = json.loads(__import__('base64').b64decode(temp_token))
    assert temp_payload['header']['X-Security-Token'] == 'sts-fixture'
    assert payload['header']['Authorization'].startswith('HMAC-SHA256 Credential=AKIDTEST/')
    assert 'SignedHeaders=host;x-date' in payload['header']['Authorization']
    assert len(token) > 100


def test_wss_token_signature_matches_avatar_sdk_signer(monkeypatch: pytest.MonkeyPatch):
    """Regression: canonical headers must not carry a trailing newline.

    The Avatar SDK signer joins ['GET', '/', query, headers, '', signed, hash'],
    where headers has no trailing newline; an extra newline here caused the
    gateway to reject every token with 401 invalid token.
    """
    class FixedDateTime(dt.datetime):
        @classmethod
        def now(cls, tz=None):
            return dt.datetime(2026, 1, 2, 3, 4, 5, tzinfo=dt.timezone.utc)

    monkeypatch.setattr(volc_live.dt, 'datetime', FixedDateTime)
    token = volc_live.generate_wss_token('AKIDTEST', 'sk-test-secret')
    canonical_request = '\n'.join([
        'GET', '/', 'Action=ConnectWebsocket&Version=2022-08-31',
        'host:visual.volcengineapi.com\nx-date:20260102T030405Z', '',
        'host;x-date', volc_live._EMPTY_SHA256,
    ])
    payload = json.loads(__import__('base64').b64decode(token))
    expected = 'Signature=' + _expected_sdk_signature(volc_live._sha256_hex(canonical_request))
    assert payload['header']['Authorization'].endswith(expected)


def _expected_sdk_signature(request_hash: str) -> str:
    import hashlib
    import hmac
    scope = '20260102/cn-beijing/cv/request'
    string_to_sign = '\n'.join(['HMAC-SHA256', '20260102T030405Z', scope, request_hash])
    key = b'sk-test-secret'
    for part in ('20260102', 'cn-beijing', 'cv', 'request'):
        key = hmac.HMAC(key, part.encode(), hashlib.sha256).digest()
    return hmac.HMAC(key, string_to_sign.encode(), hashlib.sha256).hexdigest()


def test_rtc_token_round_trip_privileges():
    now = 1_767_000_000
    publisher = volc_live.build_rtc_token(
        'a' * 24, 'appkey-1', 'room-1', 'avatar_quyouli', publish=True, subscribe=True, now=now,
    )
    parsed = volc_live.parse_rtc_token(publisher)
    assert publisher[:3] == '001'
    assert parsed['app_id'] == 'a' * 24
    assert parsed['room_id'] == 'room-1'
    assert parsed['user_id'] == 'avatar_quyouli'
    assert parsed['issued_at'] == now
    assert parsed['expire_at'] == now + 7200
    assert set(parsed['privileges']) == {0, 1, 2, 3, 4}

    viewer = volc_live.build_rtc_token('a' * 24, 'appkey-1', 'room-1', 'viewer-1', now=now)
    parsed_viewer = volc_live.parse_rtc_token(viewer)
    assert set(parsed_viewer['privileges']) == {4}
    assert parsed_viewer['user_id'] == 'viewer-1'


# Generated by the official volcengine RTC_Token python sample (AccessToken.py)
# with app_id='a'*24, app_key='appkey-1', expire=1767007200,
# PrivSubscribeStream=0, PrivPublishStream=1767007200.
OFFICIAL_TOKEN_VECTOR = (
    '001aaaaaaaaaaaaaaaaaaaaaaaaTAB4tmkBgWAja+BjUmkOAHF1eW91bGlfYWJjMTIzDgBhdmF0YXJfcXV5b3VsaQUAAADgY1Jp'
    'AQDgY1JpAgDgY1JpAwDgY1JpBAAAAAAAIACm/8jmwH+OpmesOQAdPavt/ecA7uGm/c9KDjIQK6rL/g=='
)


def test_parse_official_rtc_token_vector():
    """Regression: privilege keys are uint16 on the wire (official format), not uint32."""
    parsed = volc_live.parse_rtc_token(OFFICIAL_TOKEN_VECTOR)
    assert parsed['app_id'] == 'a' * 24
    assert parsed['room_id'] == 'quyouli_abc123'
    assert parsed['user_id'] == 'avatar_quyouli'
    assert parsed['expire_at'] == 1_767_007_200
    assert parsed['privileges'] == {
        0: 1_767_007_200, 1: 1_767_007_200, 2: 1_767_007_200, 3: 1_767_007_200, 4: 0,
    }


def test_missing_credentials_labels():
    empty = volc_live.VolcLiveCredentials('', '', '', '', '', '')
    assert not empty.configured
    assert len(empty.missing_labels()) == 6
    assert FULL_CREDS.configured


def test_manager_create_sends_start_live_and_returns_viewer_rtc(monkeypatch: pytest.MonkeyPatch):
    fake = FakeWS('|MSG|00|{"code":1000,"message":"success"}')
    seen_urls: list[str] = []

    def fake_connect(url, timeout=None):
        seen_urls.append(url)
        return fake

    monkeypatch.setattr(volc_live.websocket, 'create_connection', fake_connect)
    manager = volc_live.VolcLiveManager()
    result = manager.create(FULL_CREDS)
    try:
        assert seen_urls == [volc_live.VOLC_WS_URL]
        first_send = fake.sent[0][0]
        assert isinstance(first_send, str) and first_send.startswith('|CTL|00|')
        start_live = json.loads(first_send[8:])
        assert start_live['auth'] == {
            'type': 1, 'appid': '2100000001', 'token': start_live['auth']['token'],
        }
        assert start_live['auth']['token'].startswith('https://billing.volcengineapi.com/?')
        assert start_live['avatar'] == {
            'avatar_type': 'flowact-r1', 'input_mode': 'audio', 'role': FULL_CREDS.role_url,
        }
        streaming = start_live['streaming']
        assert streaming['type'] == 'bytertc'
        assert streaming['rtc_app_id'] == 'a' * 24
        assert streaming['rtc_room_id'] == result['rtc']['room_id']
        assert streaming['rtc_uid'] == result['rtc']['publisher_uid'] == 'avatar_quyouli'
        publisher = volc_live.parse_rtc_token(streaming['rtc_token'])
        assert publisher['room_id'] == result['rtc']['room_id']
        assert set(publisher['privileges']) == {0, 1, 2, 3, 4}
        viewer = volc_live.parse_rtc_token(result['rtc']['token'])
        assert viewer['user_id'] == result['rtc']['uid']
        assert set(viewer['privileges']) == {4}
    finally:
        manager.close(result['session_id'])


def test_manager_create_maps_error_codes(monkeypatch: pytest.MonkeyPatch):
    fake = FakeWS('|MSG|00|{"code":4002,"message":"concurrency has no quota"}')
    monkeypatch.setattr(volc_live.websocket, 'create_connection', lambda url, timeout=None: fake)
    manager = volc_live.VolcLiveManager()
    with pytest.raises(ServiceError, match='并发超限'):
        manager.create(FULL_CREDS)
    assert fake.closed is True


def test_manager_create_rejects_incomplete_or_non_https_role(monkeypatch: pytest.MonkeyPatch):
    manager = volc_live.VolcLiveManager()
    with pytest.raises(ServiceError, match='配置不完整'):
        manager.create(volc_live.VolcLiveCredentials('', '', '', '', '', ''))
    bad_role = volc_live.VolcLiveCredentials(
        FULL_CREDS.access_key_id, FULL_CREDS.secret_access_key, FULL_CREDS.volc_app_id,
        FULL_CREDS.rtc_app_id, FULL_CREDS.rtc_app_key, 'http://example.invalid/q.jpg',
    )
    with pytest.raises(ServiceError, match='https'):
        manager.create(bad_role)


def test_manager_create_rejects_signed_temp_role_url(monkeypatch: pytest.MonkeyPatch):
    called: list[str] = []
    monkeypatch.setattr(
        volc_live.websocket, 'create_connection',
        lambda url, timeout=None: called.append(url),
    )
    signed = volc_live.VolcLiveCredentials(
        FULL_CREDS.access_key_id, FULL_CREDS.secret_access_key, FULL_CREDS.volc_app_id,
        FULL_CREDS.rtc_app_id, FULL_CREDS.rtc_app_key,
        'https://qzip.tos-cn-beijing.volces.com/quyouli_real_3x4.jpg'
        '?X-Tos-Expires=3600&X-Tos-Signature=abc123',
    )
    with pytest.raises(ServiceError, match='临时链接'):
        volc_live.VolcLiveManager().create(signed)
    assert called == []


def test_session_speak_pcm_chunks_and_end_command():
    fake = FakeWS('')
    session = volc_live.VolcLiveSession('sess-1', 'live-1', fake, 'avatar_quyouli')
    session._speak_pcm(b'\x01' * 2560)
    binary_sends = [(data, opcode) for data, opcode in fake.sent if isinstance(data, (bytes, bytearray))]
    assert len(binary_sends) == 2
    for data, opcode in binary_sends:
        assert data[:8] == b'|DAT|02|'
        assert len(data) == 8 + 1280
        assert opcode == websocket.ABNF.OPCODE_BINARY
    assert fake.sent[-1][0] == '|CTL|12|'
    assert session.speaking is False


def test_prepare_role_image_crops_to_3x4(tmp_path: Path):
    source_dir = tmp_path / 'assets' / 'avatar'
    source_dir.mkdir(parents=True)
    Image.new('RGB', (120, 200), (10, 20, 30)).save(source_dir / 'quyouli_real.png')
    prepared = volc_live.prepare_role_image(tmp_path, 'realistic')
    assert prepared.exists()
    with Image.open(prepared) as image:
        assert image.size == (1440, 1920)
        assert image.format == 'JPEG'


def test_reply_from_completion_cleans_markdown():
    def fake_complete(prompt: str) -> str:
        assert '你是衢有礼。' in prompt and '游客：你好' in prompt
        return '**欢迎来到衢州**，我是衢有礼。  今天先逛哪一站？'

    reply = volc_live.reply_from_completion(fake_complete, '你是衢有礼。', [], '你好')
    assert reply == '欢迎来到衢州，我是衢有礼。 今天先逛哪一站？'
