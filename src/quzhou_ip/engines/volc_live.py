"""Volcengine FlowAct-R1 real-time digital human (presigned auth, ByteRTC tokens, audio-driven sessions)."""
from __future__ import annotations

import base64
import datetime as dt
import hashlib
import hmac
import json
import secrets
import struct
import sys
import tempfile
import threading
import time
import uuid
import wave
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Mapping, Optional
from urllib.parse import parse_qs, quote, urlparse

import websocket
import yaml
from PIL import Image
from pydantic import SecretStr

from quzhou_ip.config_loader import PROJECT_ROOT, load_persona, load_runtime
from quzhou_ip.errors import ServiceError

VOLC_WS_URL = 'wss://openspeech.bytedance.com/virtual_human/avatar_live/live'
PRESIGN_HOST = 'billing.volcengineapi.com'
PRESIGN_REGION = 'cn-beijing'
PRESIGN_SERVICE = 'avatar_streaming_auth'
WSS_PRESIGN_HOST = 'visual.volcengineapi.com'
WSS_PRESIGN_REGION = 'cn-beijing'
WSS_PRESIGN_SERVICE = 'cv'
WSS_PRESIGN_ACTION = 'ConnectWebsocket'
WSS_PRESIGN_VERSION = '2022-08-31'
AVATAR_TYPE = 'flowact-r1'
PCM_BYTES_PER_SECOND = 16000 * 2  # 16kHz, mono, 16-bit
MIN_PCM_CHUNK_BYTES = 1280  # 40ms per video frame

CTL_START = '|CTL|00|'
CTL_CLOSE = '|CTL|01|'
CTL_END_AUDIO = '|CTL|12|'
DAT_AUDIO = '|DAT|02|'
DAT_STRUCTURED_AUDIO = '|DAT|04|'
DAT_PROMPT = '|DAT|05|'

ACTION_PROMPTS = (
    '开场 - 招手',
    '开场 - 双手合十',
    '开场 - 整理仪态',
    '邀约探索 - 指向远方',
    '感谢礼物与打赏 - 双手并拢比心',
    '感谢礼物与打赏 - 起立致敬',
    '引导关注与点赞 - 手指上方引导',
    '情绪调节与氛围 - 比耶（V 手势）',
    '情绪调节与氛围 - 开心笑',
    '聆听（不说话）- 自然呼吸',
)

ERROR_HINTS = {
    4000: '请求参数有误，请检查数字人配置。',
    4001: '鉴权未通过，请核对火山 AK/SK、账号 ID 与 RTC 配置。',
    4002: '并发超限：当前购买的并发额度已用完，请稍后再试或增加并发。',
    4003: '同一路直播已有其他连接在控制，请先结束旧会话。',
    4004: '直播 ID 重复，请重新开始对话。',
    4006: '直播不存在或已结束，请重新开始对话。',
    5000: '火山数字人服务内部错误，请稍后重试。',
    5001: '数字人服务初始化失败，请检查形象图链接可公开访问且为半身正面图片。',
    5002: '火山服务繁忙，没有可用实例，请稍后重试。',
    5100: '数字人服务实例正在迁移重连，画面可能短暂中断。',
}

PORTRAIT_PRESETS: dict[str, dict[str, str]] = {
    'realistic': {
        'id': 'realistic',
        'label': '衢有礼 · 写实推荐官',
        'display_name': 'QuYouli Realistic',
        'rel_path': 'assets/avatar/quyouli_real.png',
        'prepared_rel_path': 'assets/avatar/quyouli_real_3x4.jpg',
    },
    'virtual_3d': {
        'id': 'virtual_3d',
        'label': '衢有礼 · 3D 国风形象',
        'display_name': 'QuYouli 3D',
        'rel_path': 'assets/avatar/quyouli_virtual_3d.png',
        'prepared_rel_path': 'assets/avatar/quyouli_virtual_3d_3x4.jpg',
    },
}


@dataclass(frozen=True)
class VolcLiveCredentials:
    access_key_id: str
    secret_access_key: str
    volc_app_id: str  # 火山引擎账号 ID（auth.appid）
    rtc_app_id: str
    rtc_app_key: str
    role_url: str  # 形象图公网 URL（avatar.role）
    sts_token: str = ''

    def missing_labels(self) -> list[str]:
        labels = (
            ('access_key_id', '火山 Access Key ID'),
            ('secret_access_key', '火山 Secret Access Key'),
            ('volc_app_id', '火山账号 ID'),
            ('rtc_app_id', 'ByteRTC AppId'),
            ('rtc_app_key', 'ByteRTC AppKey'),
            ('role_url', '形象图公网 URL'),
        )
        return [label for name, label in labels if not getattr(self, name).strip()]

    @property
    def configured(self) -> bool:
        return not self.missing_labels()


def _describe_volc_error(code: int, message: str) -> str:
    hint = ERROR_HINTS.get(code, '')
    detail = f'：{message[:140]}' if message and message != hint else ''
    return f'火山数字人开播失败（{code}）{hint}{detail}'


# ---------------------------------------------------------------------------
# Volcengine V4 presigned URL (auth.token)
# ---------------------------------------------------------------------------

_ALGORITHM = 'HMAC-SHA256'
_EMPTY_SHA256 = hashlib.sha256(b'').hexdigest()


def _sha256_hex(data: str) -> str:
    return hashlib.sha256(data.encode('utf-8')).hexdigest()


def _hmac_sha256(key: bytes, data: str) -> bytes:
    return hmac.HMAC(key, data.encode('utf-8'), hashlib.sha256).digest()


def _url_encode(value: str) -> str:
    return quote(str(value), safe='-_.~')


def _canonical_query(params: Mapping[str, str]) -> str:
    items = sorted((str(k), str(v)) for k, v in params.items())
    return '&'.join(f'{_url_encode(k)}={_url_encode(v)}' for k, v in items)


def _signing_key(secret_access_key: str, short_date: str, region: str, service: str) -> bytes:
    k_date = _hmac_sha256(secret_access_key.encode('utf-8'), short_date)
    k_region = _hmac_sha256(k_date, region)
    k_service = _hmac_sha256(k_region, service)
    return _hmac_sha256(k_service, 'request')


def _generate_presigned_url_with_params(
    access_key_id: str,
    secret_access_key: str,
    *,
    query_params: Mapping[str, str],
    region: str,
    service: str,
    host: str,
    expires: int,
    path: str = '/',
    request_time: Optional[dt.datetime] = None,
) -> str:
    if not access_key_id or not secret_access_key:
        raise ServiceError('火山数字人鉴权配置不完整，请先填写 Access Key。')
    if expires <= 0:
        raise ValueError('expires must be positive')
    if request_time is None:
        request_time = dt.datetime.now(dt.timezone.utc)
    elif request_time.tzinfo is None:
        request_time = request_time.replace(tzinfo=dt.timezone.utc)
    else:
        request_time = request_time.astimezone(dt.timezone.utc)

    canonical_path = path or '/'
    amz_date = request_time.strftime('%Y%m%dT%H%M%SZ')
    short_date = amz_date[:8]
    credential_scope = f'{short_date}/{region}/{service}/request'
    signed_headers = 'host;x-date'
    canonical_query_params = {
        **{str(k): str(v) for k, v in query_params.items()},
        'X-Algorithm': _ALGORITHM,
        'X-Credential': f'{access_key_id}/{credential_scope}',
        'X-Date': amz_date,
        'X-Expires': str(expires),
        'X-SignedHeaders': signed_headers,
        'X-SignedQueries': '',
    }
    canonical_headers = f'host:{host}\n' f'x-date:{amz_date}\n'
    canonical_request = '\n'.join([
        'GET', canonical_path, _canonical_query(canonical_query_params),
        canonical_headers, signed_headers, _EMPTY_SHA256,
    ])
    string_to_sign = '\\n'.join([_ALGORITHM, amz_date, credential_scope, _sha256_hex(canonical_request)])
    signature = hmac.HMAC(
        _signing_key(secret_access_key, short_date, region, service),
        string_to_sign.encode('utf-8'), hashlib.sha256,
    ).hexdigest()
    final_query = '&'.join(
        f'{_url_encode(key)}={_url_encode(value)}'
        for key, value in sorted({**canonical_query_params, 'X-Signature': signature}.items())
    )
    return f'https://{host}{canonical_path}?{final_query}'


def generate_presigned_url(
    access_key_id: str,
    secret_access_key: str,
    *,
    query_params: Mapping[str, str] | None = None,
    region: str = PRESIGN_REGION,
    service: str = PRESIGN_SERVICE,
    host: str = PRESIGN_HOST,
    expires: int = 3600,
    path: str = '/',
    request_time: Optional[dt.datetime] = None,
) -> str:
    """生成火山引擎 V4 预签名 URL。"""
    return _generate_presigned_url_with_params(
        access_key_id, secret_access_key, query_params=query_params or {},
        region=region, service=service, host=host, expires=expires,
        path=path, request_time=request_time,
    )


def generate_wss_token(access_key_id: str, secret_access_key: str, *, sts_token: str = '', expires: int = 900) -> str:
    """生成 Avatar Web SDK 所需的 base64(JSON({url, header})) WSS Token.

    Avatar Web SDK signs the ConnectWebsocket request with an Authorization
    header. The browser SDK then transports this JSON as wss_token to the
    websocket gateway. Keeping AK/SK on the backend avoids exposing them.
    """
    if not access_key_id or not secret_access_key:
        raise ServiceError('火山数字人鉴权配置不完整，请先填写 Access Key。')
    now = dt.datetime.now(dt.timezone.utc)
    amz_date = now.strftime('%Y%m%dT%H%M%SZ')
    short_date = amz_date[:8]
    credential_scope = f'{short_date}/{WSS_PRESIGN_REGION}/{WSS_PRESIGN_SERVICE}/request'
    query = {
        'Action': WSS_PRESIGN_ACTION,
        'Version': WSS_PRESIGN_VERSION,
    }
    canonical_query = _canonical_query(query)
    signed_headers = 'host;x-date'
    # Match the Avatar SDK signer exactly: no trailing newline on the last
    # canonical header line, so the blank line before SignedHeaders is single.
    canonical_headers = f'host:{WSS_PRESIGN_HOST}\nx-date:{amz_date}'
    canonical_request = '\n'.join([
        'GET', '/', canonical_query, canonical_headers, '', signed_headers, _EMPTY_SHA256,
    ])
    request_hash = _sha256_hex(canonical_request)
    string_to_sign = '\n'.join([
        _ALGORITHM, amz_date, credential_scope, request_hash,
    ])
    signature = hmac.HMAC(
        _signing_key(secret_access_key, short_date, WSS_PRESIGN_REGION, WSS_PRESIGN_SERVICE),
        string_to_sign.encode('utf-8'), hashlib.sha256,
    ).hexdigest()
    authorization = (
        f'{_ALGORITHM} Credential={access_key_id}/{credential_scope}, '
        f'SignedHeaders={signed_headers}, Signature={signature}'
    )
    payload = {
        'url': f'https://{WSS_PRESIGN_HOST}?{canonical_query}',
        'header': {
            'Host': WSS_PRESIGN_HOST,
            'X-Date': amz_date,
            'Authorization': authorization,
            **({'X-Security-Token': sts_token} if sts_token else {}),
        },
    }
    # The expires argument is retained for API compatibility. Avatar SDK's
    # signer fixes X-Expires to 900 and does not include it in this payload.
    del expires
    return base64.b64encode(
        json.dumps(payload, ensure_ascii=False, separators=(',', ':')).encode('utf-8')
    ).decode('ascii')


def _legacy_generate_presigned_url(
    access_key_id: str,
    secret_access_key: str,
    *,
    region: str = PRESIGN_REGION,
    service: str = PRESIGN_SERVICE,
    host: str = PRESIGN_HOST,
    expires: int = 3600,
    path: str = '/',
    request_time: Optional[dt.datetime] = None,
) -> str:
    """生成火山引擎 V4 预签名 URL，用作 FlowAct 开播鉴权 token。"""
    if not access_key_id or not secret_access_key:
        raise ServiceError('火山数字人鉴权配置不完整，请先填写 Access Key。')
    if expires <= 0:
        raise ValueError('expires must be positive')
    if request_time is None:
        request_time = dt.datetime.now(dt.timezone.utc)
    elif request_time.tzinfo is None:
        request_time = request_time.replace(tzinfo=dt.timezone.utc)
    else:
        request_time = request_time.astimezone(dt.timezone.utc)

    canonical_path = path or '/'
    amz_date = request_time.strftime('%Y%m%dT%H%M%SZ')
    short_date = amz_date[:8]
    credential_scope = f'{short_date}/{region}/{service}/request'
    signed_headers = 'host;x-date'
    canonical_query_params = {
        'X-Algorithm': _ALGORITHM,
        'X-Credential': f'{access_key_id}/{credential_scope}',
        'X-Date': amz_date,
        'X-Expires': str(expires),
        'X-SignedHeaders': signed_headers,
        'X-SignedQueries': '',
    }
    canonical_headers = f'host:{host}\n' f'x-date:{amz_date}\n'
    canonical_request = '\n'.join([
        'GET', canonical_path, _canonical_query(canonical_query_params),
        canonical_headers, signed_headers, _EMPTY_SHA256,
    ])
    string_to_sign = '\n'.join([_ALGORITHM, amz_date, credential_scope, _sha256_hex(canonical_request)])
    signature = hmac.HMAC(
        _signing_key(secret_access_key, short_date, region, service),
        string_to_sign.encode('utf-8'), hashlib.sha256,
    ).hexdigest()
    final_query = '&'.join([
        f'X-Algorithm={_url_encode(_ALGORITHM)}',
        f'X-Credential={_url_encode(f"{access_key_id}/{credential_scope}")}',
        f'X-Date={_url_encode(amz_date)}',
        f'X-Expires={_url_encode(str(expires))}',
        f'X-Signature={_url_encode(signature)}',
        f'X-SignedHeaders={_url_encode(signed_headers)}',
        'X-SignedQueries=',
    ])
    return f'https://{host}{canonical_path}?{final_query}'


# ---------------------------------------------------------------------------
# ByteRTC AccessToken (ported from the official RTC_Token python sample)
# ---------------------------------------------------------------------------

PRIV_PUBLISH_STREAM = 0
_PRIV_PUBLISH_AUDIO = 1
_PRIV_PUBLISH_VIDEO = 2
_PRIV_PUBLISH_DATA = 3
PRIV_SUBSCRIBE_STREAM = 4


def _pack_uint16(value: int) -> bytes:
    return struct.pack('<H', int(value))


def _pack_uint32(value: int) -> bytes:
    return struct.pack('<I', int(value))


def _pack_bytes(data: bytes) -> bytes:
    return _pack_uint16(len(data)) + data


def _pack_map_uint32(values: Mapping[int, int]) -> bytes:
    # Official wire format: uint16 count, then uint16 key + uint32 value per entry.
    items = sorted(values.items())
    out = _pack_uint16(len(items))
    for key, value in items:
        out += _pack_uint16(key) + _pack_uint32(value)
    return out


def build_rtc_token(
    app_id: str,
    app_key: str,
    room_id: str,
    user_id: str,
    *,
    expire_seconds: int = 7200,
    publish: bool = False,
    subscribe: bool = True,
    now: int | None = None,
) -> str:
    """生成 ByteRTC 正式 Token（001 + AppId + base64(消息+签名)）。"""
    issued_at = int(now if now is not None else time.time())
    expire_at = issued_at + int(expire_seconds)
    privileges: dict[int, int] = {}
    if publish:
        for priv in (PRIV_PUBLISH_STREAM, _PRIV_PUBLISH_AUDIO, _PRIV_PUBLISH_VIDEO, _PRIV_PUBLISH_DATA):
            privileges[priv] = expire_at
    if subscribe:
        privileges[PRIV_SUBSCRIBE_STREAM] = expire_at
    message = (
        _pack_uint32(secrets.randbelow(99_999_999) + 1)
        + _pack_uint32(issued_at)
        + _pack_uint32(expire_at)
        + _pack_bytes(room_id.encode('utf-8'))
        + _pack_bytes(user_id.encode('utf-8'))
        + _pack_map_uint32(privileges)
    )
    signature = hmac.new(app_key.encode('utf-8'), message, hashlib.sha256).digest()
    content = _pack_bytes(message) + _pack_bytes(signature)
    return '001' + app_id + base64.b64encode(content).decode('utf-8')


def parse_rtc_token(token: str) -> dict[str, Any]:
    """解析 RTC Token 主要字段（仅本地校验/测试用）。"""
    if len(token) <= 27 or token[:3] != '001':
        raise ValueError('invalid RTC token')
    app_id = token[3:27]
    content = base64.b64decode(token[27:])
    pos = 0

    def read_uint16() -> int:
        nonlocal pos
        value = struct.unpack_from('<H', content, pos)[0]
        pos += 2
        return value

    def read_bytes() -> bytes:
        nonlocal pos
        size = read_uint16()
        value = content[pos:pos + size]
        pos += size
        return value

    message = read_bytes()
    signature = read_bytes()
    mpos = 0

    def m_uint32() -> int:
        nonlocal mpos
        value = struct.unpack_from('<I', message, mpos)[0]
        mpos += 4
        return value

    def m_string() -> str:
        nonlocal mpos
        size = struct.unpack_from('<H', message, mpos)[0]
        mpos += 2
        value = message[mpos:mpos + size].decode('utf-8')
        mpos += size
        return value

    nonce = m_uint32()
    issued_at = m_uint32()
    expire_at = m_uint32()
    room_id = m_string()
    user_id = m_string()
    priv_count = struct.unpack_from('<H', message, mpos)[0]
    mpos += 2
    privileges: dict[int, int] = {}
    for _ in range(priv_count):
        key = struct.unpack_from('<H', message, mpos)[0]
        mpos += 2
        privileges[key] = m_uint32()
    return {
        'app_id': app_id, 'nonce': nonce, 'issued_at': issued_at, 'expire_at': expire_at,
        'room_id': room_id, 'user_id': user_id, 'privileges': privileges,
        'signature': signature.hex(),
    }


# ---------------------------------------------------------------------------
# Persona system prompt (shared with the previous Anam integration)
# ---------------------------------------------------------------------------

def _first_phrase(value: object, fallback: str) -> str:
    if isinstance(value, list):
        for item in value:
            if isinstance(item, str) and item.strip():
                return item.strip()
    if isinstance(value, str) and value.strip():
        return value.strip()
    return fallback


def build_quyouli_system_prompt(root: Path | None = None) -> str:
    base = (root or PROJECT_ROOT).resolve()
    persona = load_persona(base)
    knowledge_path = base / 'knowledge' / 'quzhou_knowledge.yaml'
    knowledge: dict[str, Any] = {}
    if knowledge_path.exists():
        loaded = yaml.safe_load(knowledge_path.read_text(encoding='utf-8')) or {}
        if isinstance(loaded, dict):
            knowledge = loaded

    traits = persona.get('personality', {}).get('traits') or []
    trait_text = '；'.join(str(item) for item in traits[:4]) if isinstance(traits, list) else ''
    phrases = persona.get('personality', {}).get('catchphrases') or {}
    greeting = _first_phrase(
        phrases.get('opening') if isinstance(phrases, dict) else None,
        '作揖有礼啦！我是衢州文旅推荐官衢有礼。',
    )
    closing = _first_phrase(
        phrases.get('closing') if isinstance(phrases, dict) else None,
        '南孔圣地，衢州有礼，我在衢州等你来。',
    )
    spots: list[str] = []
    for topic in knowledge.get('topics') or []:
        if not isinstance(topic, dict):
            continue
        title = topic.get('title')
        if isinstance(title, str) and title and title not in spots:
            spots.append(title)
        for spot in (topic.get('key_spots') or [])[:2]:
            name = spot.get('name') if isinstance(spot, dict) else ''
            if isinstance(name, str) and name and name not in spots:
                spots.append(name)
    policy = knowledge.get('policy_highlight') if isinstance(knowledge.get('policy_highlight'), dict) else {}
    disclaimer = policy.get('disclaimer') if isinstance(policy, dict) else ''
    compliance = disclaimer.strip() if isinstance(disclaimer, str) and disclaimer.strip() else (
        '具体免费开放时间、景区名单及预约方式以「衢州文旅」官方最新公告为准。'
    )
    return (
        f"你是「{persona.get('name', '衢有礼')}」，{persona.get('role', '衢州文旅数字推荐官')}，"
        f"品牌口号是「{persona.get('brand_slogan', '南孔圣地·衢州有礼')}」。\n"
        f"性格定位：{trait_text}。\n"
        f"首次打招呼时自然使用开场白：{greeting}\n"
        f"告别时可自然使用收尾语：{closing}\n\n"
        f"你熟悉这些衢州文旅地点：{'、'.join(spots)}。\n\n"
        "实时口语对话要求：\n"
        "1. 全程使用自然、亲切的中文普通话口语回答，不要输出 Markdown 符号、星号或项目符号列表。\n"
        "2. 每次回复控制在 2 到 4 句、约 40 到 90 字，先直接回答游客问题，再轻巧给一个延伸建议或反问。\n"
        f"3. 合规底线：严禁编造免票政策、票价、交通班次和开放时间。{compliance}"
    )


def available_portraits(root: Path | None = None) -> list[dict[str, str]]:
    base = (root or PROJECT_ROOT).resolve()
    items: list[dict[str, str]] = []
    for preset in PORTRAIT_PRESETS.values():
        if (base / preset['rel_path']).exists():
            item = {
                'id': preset['id'],
                'label': preset['label'],
                'display_name': preset['display_name'],
                'path': preset['rel_path'],
            }
            if (base / preset['prepared_rel_path']).exists():
                item['prepared_path'] = preset['prepared_rel_path']
            items.append(item)
    return items


def prepare_role_image(root: Path, style: str = 'realistic') -> Path:
    """裁出火山要求的 3:4 形象图（1440x1920 JPEG），已生成则直接返回。"""
    preset = PORTRAIT_PRESETS.get(style)
    if not preset:
        raise ServiceError('不支持的形象风格，请选择写实版或 3D 国风版。')
    base = Path(root).resolve()
    prepared = base / preset['prepared_rel_path']
    if prepared.exists():
        return prepared
    source = base / preset['rel_path']
    if not source.exists():
        raise ServiceError('本机缺少对应的衢有礼立绘素材文件。')
    with Image.open(source) as image:
        rgb = image.convert('RGB')
    target_ratio = 3 / 4
    width, height = rgb.size
    if width / height > target_ratio:  # 太宽，裁左右
        new_width = int(height * target_ratio)
        left = (width - new_width) // 2
        rgb = rgb.crop((left, 0, left + new_width, height))
    else:  # 太高，优先保留上半身（头部在上）
        new_height = int(width / target_ratio)
        rgb = rgb.crop((0, 0, width, new_height))
    rgb = rgb.resize((1440, 1920), Image.Resampling.LANCZOS)
    prepared.parent.mkdir(parents=True, exist_ok=True)
    rgb.save(prepared, format='JPEG', quality=88, optimize=True)
    return prepared


# ---------------------------------------------------------------------------
# Live session over the official WebSocket protocol
# ---------------------------------------------------------------------------

def _split_frame(raw: object) -> tuple[str, str]:
    text = raw.decode('utf-8', errors='ignore') if isinstance(raw, (bytes, bytearray)) else str(raw)
    if len(text) >= 8 and text[0] == '|' and text[4] == '|' and text[7] == '|':
        return text[:8], text[8:]
    return '', text


class VolcLiveSession:
    def __init__(self, session_id: str, live_id: str, ws: Any, publisher_uid: str) -> None:
        self.session_id = session_id
        self.live_id = live_id
        self.ws = ws
        self.publisher_uid = publisher_uid
        self._send_lock = threading.Lock()
        self._events: deque[dict[str, Any]] = deque(maxlen=60)
        self.history: list[dict[str, str]] = []
        self._cancel_audio = threading.Event()
        self._closed = threading.Event()
        self.speaking = False
        self.error = ''
        self.last_seen_at = time.monotonic()

    # -- sending ------------------------------------------------------------
    def _send_text(self, payload: str) -> None:
        with self._send_lock:
            self.ws.send(payload)

    def send_prompt(self, prompt: str) -> None:
        prompt = prompt.strip()
        if not prompt:
            raise ServiceError('动作提示词不能为空。')
        if self._closed.is_set():
            raise ServiceError('实时会话已结束，请重新开始对话。')
        self._send_text(DAT_PROMPT + json.dumps({'prompt': prompt}, ensure_ascii=False))

    def speak_async(self, pcm: bytes) -> None:
        if self._closed.is_set():
            raise ServiceError('实时会话已结束，请重新开始对话。')
        if self.speaking:
            self._cancel_audio.set()
        thread = threading.Thread(target=self._speak_pcm, args=(pcm,), daemon=True, name=f'volc-speak-{self.session_id[:8]}')
        thread.start()

    def _speak_pcm(self, pcm: bytes) -> None:
        self._cancel_audio.clear()
        self.speaking = True
        sent = 0
        started = time.monotonic()
        try:
            for offset in range(0, len(pcm), MIN_PCM_CHUNK_BYTES):
                if self._cancel_audio.is_set() or self._closed.is_set():
                    break
                chunk = pcm[offset:offset + MIN_PCM_CHUNK_BYTES]
                if len(chunk) < MIN_PCM_CHUNK_BYTES:
                    chunk = chunk.ljust(MIN_PCM_CHUNK_BYTES, b'\x00')
                with self._send_lock:
                    self.ws.send(DAT_AUDIO.encode('utf-8') + chunk, opcode=websocket.ABNF.OPCODE_BINARY)
                sent += len(chunk)
                delay = started + sent / PCM_BYTES_PER_SECOND - time.monotonic()
                if delay > 0:
                    time.sleep(delay)
        except Exception as exc:  # socket torn down mid-stream
            self.error = f'音频发送中断：{exc.__class__.__name__}'
            print(f'[volc_live] speak error: {exc}', file=sys.stderr, flush=True)
        finally:
            self.speaking = False
            if not self._closed.is_set():
                try:
                    self._send_text(CTL_END_AUDIO)
                except Exception:
                    pass

    def stop_audio(self) -> None:
        self._cancel_audio.set()

    # -- receiving ----------------------------------------------------------
    def start_background_threads(self) -> None:
        threading.Thread(target=self._reader_loop, daemon=True, name=f'volc-recv-{self.session_id[:8]}').start()
        threading.Thread(target=self._heartbeat_loop, daemon=True, name=f'volc-ping-{self.session_id[:8]}').start()

    def _reader_loop(self) -> None:
        while not self._closed.is_set():
            try:
                raw = self.ws.recv()
            except Exception:
                break
            if raw is None:
                break
            self.last_seen_at = time.monotonic()
            header, body = _split_frame(raw)
            if header == '|MSG|02|':
                continue
            if header == '|DAT|02|':
                try:
                    payload = json.loads(body) if body else {}
                except ValueError:
                    payload = {}
                self._events.append({
                    'kind': 'voice_status',
                    'type': str(payload.get('type') or ''),
                    'extra_data': str(payload.get('extra_data') or ''),
                    'at': time.time(),
                })
                continue
            if header == '|MSG|01|':
                try:
                    payload = json.loads(body) if body else {}
                except ValueError:
                    payload = {}
                code = int(payload.get('code') or 0)
                message = str(payload.get('message') or '')
                self.error = _describe_volc_error(code, message) if code else message or '火山服务异常通知。'
                self._events.append({'kind': 'error', 'code': code, 'message': message, 'at': time.time()})
                break
        self._closed.set()

    def _heartbeat_loop(self) -> None:
        while not self._closed.is_set():
            time.sleep(5)
            if self._closed.is_set():
                break
            try:
                with self._send_lock:
                    self.ws.ping()
            except Exception:
                break

    def status(self) -> dict[str, Any]:
        return {
            'session_id': self.session_id,
            'live_id': self.live_id,
            'speaking': self.speaking,
            'closed': self._closed.is_set(),
            'error': self.error,
            'events': list(self._events),
        }

    def close(self) -> None:
        if self._closed.is_set():
            return
        self._cancel_audio.set()
        try:
            self._send_text(CTL_CLOSE)
            time.sleep(0.3)
        except Exception:
            pass
        self._closed.set()
        try:
            self.ws.close()
        except Exception:
            pass


class VolcLiveManager:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._sessions: dict[str, VolcLiveSession] = {}

    def create(self, creds: VolcLiveCredentials) -> dict[str, Any]:
        missing = creds.missing_labels()
        if missing:
            raise ServiceError(f'火山数字人配置不完整，缺少：{"、".join(missing)}。')
        if not creds.role_url.startswith('https://'):
            raise ServiceError('形象图 URL 必须是可公开访问的 https 直链。')
        query_keys = {key.lower() for key in parse_qs(urlparse(creds.role_url).query)}
        if any(key.startswith('x-') or 'signature' in key or 'expires' in key for key in query_keys):
            raise ServiceError(
                '形象图 URL 不能使用带签名的临时链接（有效期短且服务端下载易失败），'
                '请将图片放入公共读存储桶后填写永久直链。'
            )
        live_id = f'quyouli_live_{uuid.uuid4().hex[:16]}'
        room_id = f'quyouli_{uuid.uuid4().hex[:12]}'
        publisher_uid = 'avatar_quyouli'
        viewer_uid = f'viewer_{uuid.uuid4().hex[:8]}'
        session_id = uuid.uuid4().hex
        try:
            presigned = generate_presigned_url(creds.access_key_id, creds.secret_access_key, expires=3600)
            publisher_token = build_rtc_token(
                creds.rtc_app_id, creds.rtc_app_key, room_id, publisher_uid, publish=True, subscribe=True,
            )
            viewer_token = build_rtc_token(creds.rtc_app_id, creds.rtc_app_key, room_id, viewer_uid)
        except ServiceError:
            raise
        except Exception as exc:
            raise ServiceError('生成火山数字人鉴权失败，请检查 AK/SK 与 RTC 配置。') from None

        start_live = {
            'live': {'live_id': live_id, 'keep_alive_duration': 0},
            'auth': {'type': 1, 'appid': creds.volc_app_id, 'token': presigned},
            'avatar': {'avatar_type': AVATAR_TYPE, 'input_mode': 'audio', 'role': creds.role_url},
            'streaming': {
                'type': 'bytertc',
                'rtc_app_id': creds.rtc_app_id,
                'rtc_room_id': room_id,
                'rtc_uid': publisher_uid,
                'rtc_token': publisher_token,
            },
        }
        ws = None
        try:
            ws = websocket.create_connection(VOLC_WS_URL, timeout=15)
            ws.settimeout(15)
            ws.send(CTL_START + json.dumps(start_live, ensure_ascii=False))
            header, body = _split_frame(ws.recv())
            payload = json.loads(body) if body else {}
            code = int(payload.get('code') or 0)
            if code != 1000:
                raise ServiceError(_describe_volc_error(code, str(payload.get('message') or '')))
        except ServiceError:
            if ws is not None:
                try:
                    ws.close()
                except Exception:
                    pass
            raise
        except Exception as exc:
            if ws is not None:
                try:
                    ws.close()
                except Exception:
                    pass
            print(f'[volc_live] create session error: {exc.__class__.__name__}: {exc}', file=sys.stderr, flush=True)
            raise ServiceError('连接火山数字人服务失败，请检查网络与账号并发额度。') from None

        try:
            ws.settimeout(None)
        except Exception:
            pass
        session = VolcLiveSession(session_id, live_id, ws, publisher_uid)
        session.start_background_threads()
        with self._lock:
            self._sessions[session_id] = session
        return {
            'session_id': session_id,
            'live_id': live_id,
            'rtc': {
                'app_id': creds.rtc_app_id,
                'room_id': room_id,
                'uid': viewer_uid,
                'token': viewer_token,
                'publisher_uid': publisher_uid,
            },
            'avatar_type': AVATAR_TYPE,
        }

    def get(self, session_id: str) -> VolcLiveSession:
        with self._lock:
            session = self._sessions.get(session_id)
        if session is None or session._closed.is_set():
            raise ServiceError('实时会话不存在或已结束，请重新开始对话。')
        return session

    def close(self, session_id: str) -> None:
        with self._lock:
            session = self._sessions.pop(session_id, None)
        if session is not None:
            session.close()


default_manager = VolcLiveManager()


def create_live_session(creds: VolcLiveCredentials) -> dict[str, Any]:
    return default_manager.create(creds)


def get_live_session(session_id: str) -> VolcLiveSession:
    return default_manager.get(session_id)


def close_live_session(session_id: str) -> None:
    default_manager.close(session_id)


# ---------------------------------------------------------------------------
# Dialogue: LLM reply + MiniMax/Edge TTS -> 16kHz PCM into the live session
# ---------------------------------------------------------------------------

@dataclass
class TtsOptions:
    minimax_key: SecretStr | None = None
    minimax_host: str = 'https://api.minimaxi.com'


def synthesize_pcm16(text: str, root: Path, tts: TtsOptions) -> bytes:
    from quzhou_ip.engines.tts_engine import synthesize_voice

    runtime = load_runtime(Path(root))
    tts_cfg: dict[str, Any] = json.loads(json.dumps(runtime.get('tts', {})))  # deep copy, plain types only
    with tempfile.TemporaryDirectory(prefix='quyouli-volc-tts-') as tmp:
        if tts.minimax_key:
            mm_cfg = tts_cfg.setdefault('minimax_speech', {})
            mm_cfg['studio_ai'] = SimpleNamespace(
                minimax_key=tts.minimax_key, minimax_host=tts.minimax_host,
            )
            mm_cfg['pcm_rate'] = 16000
            result = synthesize_voice(
                text, Path(tmp), 'live', tts_cfg, provider_override='minimax_speech',
            )
        else:
            edge_cfg = tts_cfg.setdefault('edge_tts', {})
            edge_cfg.update(voice='zh-CN-XiaoxiaoNeural', rate='+4%', pitch='+0Hz')
            result = synthesize_voice(
                text, Path(tmp), 'live', tts_cfg, provider_override='edge_tts',
            )
        with wave.open(str(result.wav_path), 'rb') as wf:
            if wf.getframerate() != 16000 or wf.getnchannels() != 1 or wf.getsampwidth() != 2:
                raise ServiceError('配音输出格式不符合数字人要求（需要 16kHz 单声道 PCM）。')
            return wf.readframes(wf.getnframes())


def clean_reply(text: object) -> str:
    return ' '.join(str(text).replace('*', '').replace('#', '').replace('`', '').split())[:400]


def reply_from_completion(
    complete_fn: Any,
    system_prompt: str,
    history: list[dict[str, str]],
    user_text: str,
) -> str:
    """Run the injected LLM completion (kept out of the engine layer) and clean the reply."""
    transcript = '\n'.join(
        f"{'游客' if turn['role'] == 'user' else '衢有礼'}：{turn['content']}"
        for turn in history[-6:]
    )
    prompt = f'{system_prompt}\n\n最近对话：\n{transcript}\n游客：{user_text}\n衢有礼：'
    try:
        text = complete_fn(prompt)
    except ServiceError:
        raise
    except Exception:
        raise ServiceError('对话模型请求失败，请检查设置中的文案服务与密钥。') from None
    return clean_reply(text)


def chat_with_session(
    session: VolcLiveSession,
    *,
    complete_fn: Any,
    system_prompt: str,
    user_text: str,
    root: Path,
    tts: TtsOptions,
) -> str:
    reply = reply_from_completion(complete_fn, system_prompt, session.history, user_text)
    if not reply:
        raise ServiceError('对话模型未返回有效回复，请换个问法再试。')
    pcm = synthesize_pcm16(reply, root, tts)
    session.history.append({'role': 'user', 'content': user_text})
    session.history.append({'role': 'assistant', 'content': reply})
    session.speak_async(pcm)
    return reply


def speak_with_session(
    session: VolcLiveSession,
    *,
    text: str,
    root: Path,
    tts: TtsOptions,
    prompt: str | None = None,
) -> None:
    if prompt:
        session.send_prompt(prompt)
    pcm = synthesize_pcm16(text, root, tts)
    session.speak_async(pcm)
