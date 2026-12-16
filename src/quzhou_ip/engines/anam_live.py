"""Anam real-time interactive digital human integration (session tokens, catalog, one-shot avatars)."""
from __future__ import annotations

import sys
import tempfile
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

import httpx
from PIL import Image
from pydantic import SecretStr
import yaml

from quzhou_ip.config_loader import PROJECT_ROOT, load_persona
from quzhou_ip.errors import ServiceError

ANAM_API_BASE = 'https://api.anam.ai'
DEFAULT_VOICE_ID = '2ce35b4d-74b2-4419-9082-85ba7953e56a'  # Amy, Mandarin female
DEFAULT_LLM_ID = '9d8900ee-257d-4401-8817-ba9c835e9d36'    # Gemini Flash
FALLBACK_LLM_ID = '0934d97d-0c3a-4f33-91b0-5e136a0ef466'   # GPT 4.1 Mini
# Anam rejects avatar uploads at 5 MB. Stay under that, and keep the original asset untouched.
_MAX_AVATAR_UPLOAD_BYTES = 4_500_000

PORTRAIT_PRESETS: dict[str, dict[str, str]] = {
    'realistic': {
        'id': 'realistic',
        'label': '衢有礼 · 写实推荐官',
        'display_name': 'QuYouli Realistic',
        'rel_path': 'assets/avatar/quyouli_real.png',
    },
    'virtual_3d': {
        'id': 'virtual_3d',
        'label': '衢有礼 · 3D 国风形象',
        'display_name': 'QuYouli 3D',
        'rel_path': 'assets/avatar/quyouli_virtual_3d.png',
    },
}


def _headers(api_key: SecretStr) -> dict[str, str]:
    return {
        'Authorization': f'Bearer {api_key.get_secret_value()}',
        'Accept': 'application/json',
        'User-Agent': 'quyouli-studio/1.0',
    }


def _host_matches_no_proxy(host: str, no_proxy_entries: list[str]) -> bool:
    target = host.lower().strip('.')
    if not target:
        return False
    for raw in no_proxy_entries:
        entry = raw.strip().lower()
        if not entry:
            continue
        if entry == '*':
            return True
        if '://' in entry:
            entry = urllib.parse.urlparse(entry).hostname or ''
        elif ':' in entry and not entry.startswith('['):
            entry = entry.split(':', 1)[0]
        entry = entry.strip('[]').lstrip('.')
        if entry and (target == entry or target.endswith(f'.{entry}')):
            return True
    return False


def _read_system_proxies(host: str) -> dict[str, str]:
    if sys.platform == 'darwin' and hasattr(urllib.request, 'getproxies_macosx_sysconf'):
        try:
            if hasattr(urllib.request, 'proxy_bypass_macosx_sysconf') and urllib.request.proxy_bypass_macosx_sysconf(host):
                return {}
            return urllib.request.getproxies_macosx_sysconf()
        except Exception:
            return {}
    if sys.platform == 'win32' and hasattr(urllib.request, 'getproxies_registry'):
        try:
            if hasattr(urllib.request, 'proxy_bypass_registry') and urllib.request.proxy_bypass_registry(host):
                return {}
            return urllib.request.getproxies_registry()
        except Exception:
            return {}
    return {}


def _resolve_anam_proxy() -> str | None:
    """Resolve OS proxy when NO_PROXY is set without HTTP(S)_PROXY.

    Python's urllib.request.getproxies() short-circuits on a non-empty
    getproxies_environment() (e.g. {'no': '127.0.0.1,localhost'}) and skips
    macOS/Windows system proxies, causing httpx to bypass the user's proxy.
    """
    env_proxies = urllib.request.getproxies_environment()
    host = urllib.parse.urlparse(ANAM_API_BASE).hostname or ''
    no_proxy_entries = [part.strip() for part in (env_proxies.get('no') or '').split(',') if part.strip()]
    if _host_matches_no_proxy(host, no_proxy_entries):
        return None
    if env_proxies.get('https') or env_proxies.get('all'):
        return None
    sys_proxies = _read_system_proxies(host)
    candidate = (sys_proxies.get('https') or sys_proxies.get('http') or sys_proxies.get('all') or '').strip()
    if not candidate:
        return None
    if '://' not in candidate:
        candidate = f'http://{candidate}'
    scheme = urllib.parse.urlparse(candidate).scheme.lower()
    if scheme not in ('http', 'https'):
        return None
    return candidate


def _anam_client(timeout: float) -> httpx.Client:
    proxy = _resolve_anam_proxy()
    if proxy:
        return httpx.Client(timeout=timeout, proxy=proxy)
    return httpx.Client(timeout=timeout)


def _is_custom_avatar(item: dict[str, Any]) -> bool:
    name = str(item.get('displayName') or '')
    return 'quyouli' in name.lower() or '衢有礼' in name


def _avatar_sort_key(item: dict[str, Any]) -> tuple[int, int, int, str]:
    name = item['display_name'].lower()
    is_quyouli = 'quyouli' in name or '衢有礼' in item['display_name']
    realistic = 'realistic' in name or '写实' in item['display_name']
    return (
        0 if is_quyouli else 1,
        0 if item['is_custom'] else 1,
        0 if is_quyouli and realistic else 1,
        name,
    )


def _prepare_avatar_upload(image_path: Path) -> tuple[Path, str]:
    """Return a file small enough for Anam. Oversized portraits become a temp JPEG."""
    if image_path.stat().st_size <= _MAX_AVATAR_UPLOAD_BYTES:
        return image_path, 'image/png'
    with Image.open(image_path) as source:
        rgb = source.convert('RGB')
    handle = tempfile.NamedTemporaryFile(prefix='quyouli-avatar-', suffix='.jpg', delete=False)
    tmp_path = Path(handle.name)
    handle.close()
    side = min(1600, max(rgb.size))
    quality = 85
    while True:
        working = rgb
        longest = max(working.size)
        if longest > side:
            scale = side / longest
            working = working.resize(
                (max(1, int(working.width * scale)), max(1, int(working.height * scale))),
                Image.Resampling.LANCZOS,
            )
        working.save(tmp_path, format='JPEG', quality=quality, optimize=True)
        if tmp_path.stat().st_size <= _MAX_AVATAR_UPLOAD_BYTES:
            return tmp_path, 'image/jpeg'
        if quality > 60:
            quality -= 10
            continue
        next_side = int(side * 0.75)
        if next_side < 720:
            return tmp_path, 'image/jpeg'
        side = next_side
        quality = 80


def _is_chinese_voice(item: dict[str, Any]) -> bool:
    languages = item.get('languages') or []
    if isinstance(languages, list) and any(str(lang).lower().startswith('zh') for lang in languages):
        return True
    country = str(item.get('country') or '').lower()
    desc = str(item.get('description') or '').lower()
    return country in ('china', 'cn') or 'chinese' in desc or 'mandarin' in desc


def _normalize_avatar(item: dict[str, Any]) -> dict[str, Any]:
    return {
        'id': str(item.get('id') or ''),
        'display_name': str(item.get('displayName') or item.get('id') or ''),
        'variant_name': str(item.get('variantName') or ''),
        'image_url': str(item.get('imageUrl') or ''),
        'is_custom': _is_custom_avatar(item),
    }


def _normalize_voice(item: dict[str, Any]) -> dict[str, Any]:
    return {
        'id': str(item.get('id') or ''),
        'display_name': str(item.get('displayName') or item.get('id') or ''),
        'gender': str(item.get('gender') or ''),
        'country': str(item.get('country') or ''),
        'provider': str(item.get('provider') or ''),
        'description': str(item.get('description') or ''),
        'is_chinese': _is_chinese_voice(item),
    }


def _normalize_llm(item: dict[str, Any]) -> dict[str, Any]:
    return {
        'id': str(item.get('id') or ''),
        'display_name': str(item.get('displayName') or item.get('id') or ''),
        'model_name': str(item.get('modelName') or ''),
        'format': str(item.get('llmFormat') or ''),
    }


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
            items.append({
                'id': preset['id'],
                'label': preset['label'],
                'display_name': preset['display_name'],
                'path': preset['rel_path'],
            })
    return items


def _fetch_all_avatars(client: httpx.Client, headers: dict[str, str]) -> list[dict[str, Any]]:
    avatars: list[dict[str, Any]] = []
    for page in range(1, 5):
        resp = client.get(f'{ANAM_API_BASE}/v1/avatars', params={'perPage': 100, 'page': page}, headers=headers)
        resp.raise_for_status()
        body = resp.json()
        batch = body.get('data', []) if isinstance(body, dict) else []
        if not isinstance(batch, list):
            break
        avatars.extend(batch)
        meta = body.get('meta', {}) if isinstance(body, dict) else {}
        if not meta.get('next') or page >= int(meta.get('lastPage') or 1):
            break
    return avatars


def fetch_catalog(api_key: SecretStr) -> dict[str, Any]:
    headers = _headers(api_key)
    try:
        with _anam_client(20.0) as client:
            raw_avatars = _fetch_all_avatars(client, headers)
            voices_resp = client.get(
                f'{ANAM_API_BASE}/v1/voices', params={'perPage': 100, 'language': 'zh'}, headers=headers,
            )
            voices_resp.raise_for_status()
            llms_resp = client.get(f'{ANAM_API_BASE}/v1/llms', params={'perPage': 50}, headers=headers)
            llms_resp.raise_for_status()
    except httpx.HTTPStatusError as exc:
        if exc.response.status_code in (401, 403):
            raise ServiceError('Anam API Key 无效或权限不足，请在设置中核对密钥。') from None
        raise ServiceError(f'Anam 目录拉取失败（HTTP {exc.response.status_code}）。') from None
    except httpx.ProxyError as exc:
        print(f'[anam_live] fetch_catalog proxy error: {exc}', file=sys.stderr, flush=True)
        raise ServiceError('无法通过代理连接 Anam 服务，请检查本机代理或网络连接。') from None
    except httpx.HTTPError as exc:
        print(f'[anam_live] fetch_catalog error: {exc.__class__.__name__}: {exc}', file=sys.stderr, flush=True)
        raise ServiceError('无法连接 Anam 服务，请检查网络连接。') from None
    except ValueError:
        raise ServiceError('Anam 返回数据格式异常。') from None

    avatars = [_normalize_avatar(item) for item in raw_avatars if isinstance(item, dict) and item.get('id')]
    avatars.sort(key=_avatar_sort_key)

    raw_voices = voices_resp.json().get('data', [])
    voices = [_normalize_voice(item) for item in raw_voices if isinstance(item, dict) and item.get('id')]
    voices.sort(key=lambda item: (
        0 if item['id'] == DEFAULT_VOICE_ID else 1,
        0 if item['is_chinese'] else 1,
        0 if item['gender'].lower() == 'female' else 1,
        item['display_name'].lower(),
    ))

    raw_llms = llms_resp.json().get('data', [])
    llms = [_normalize_llm(item) for item in raw_llms if isinstance(item, dict) and item.get('id')]
    llms.sort(key=lambda item: (
        0 if item['id'] == DEFAULT_LLM_ID else (1 if item['id'] == FALLBACK_LLM_ID else 2),
        item['display_name'].lower(),
    ))

    default_avatar_id = avatars[0]['id'] if avatars else ''
    default_voice_id = next((v['id'] for v in voices if v['id'] == DEFAULT_VOICE_ID), voices[0]['id'] if voices else '')
    default_llm_id = next(
        (m['id'] for m in llms if m['id'] in (DEFAULT_LLM_ID, FALLBACK_LLM_ID)),
        llms[0]['id'] if llms else '',
    )
    return {
        'avatars': avatars,
        'voices': voices,
        'llms': llms,
        'defaults': {
            'avatar_id': default_avatar_id,
            'voice_id': default_voice_id,
            'llm_id': default_llm_id,
        },
    }


def create_oneshot_avatar(api_key: SecretStr, root: Path, style: str = 'realistic') -> dict[str, Any]:
    preset = PORTRAIT_PRESETS.get(style)
    if not preset:
        raise ServiceError('不支持的形象风格，请选择写实版或 3D 国风版。')
    image_path = (root / preset['rel_path']).resolve()
    if not image_path.exists():
        raise ServiceError('本机缺少对应的衢有礼立绘素材文件。')

    headers = _headers(api_key)
    upload_path, content_type = _prepare_avatar_upload(image_path)
    try:
        try:
            with _anam_client(60.0) as client, upload_path.open('rb') as fh:
                resp = client.post(
                    f'{ANAM_API_BASE}/v1/avatars',
                    headers=headers,
                    data={'displayName': preset['display_name']},
                    files={'imageFile': (upload_path.name, fh, content_type)},
                )
                resp.raise_for_status()
                data = resp.json()
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code in (401, 403):
                raise ServiceError('Anam API Key 无效或当前套餐不支持创建自定义形象。') from None
            if exc.response.status_code == 413:
                raise ServiceError('立绘仍然超过 Anam 的上传大小限制，请换一张更小的图片。') from None
            detail = ''
            try:
                detail = str(exc.response.json().get('message') or '')
            except ValueError:
                detail = ''
            suffix = f'：{detail[:120]}' if detail else ''
            raise ServiceError(f'创建 Anam 专属形象失败（HTTP {exc.response.status_code}）{suffix}') from None
        except httpx.ProxyError as exc:
            print(f'[anam_live] create_oneshot_avatar proxy error: {exc}', file=sys.stderr, flush=True)
            raise ServiceError('无法通过代理上传形象到 Anam，请检查本机代理或网络连接。') from None
        except httpx.HTTPError as exc:
            print(f'[anam_live] create_oneshot_avatar error: {exc.__class__.__name__}: {exc}', file=sys.stderr, flush=True)
            raise ServiceError('上传形象到 Anam 时网络异常，请重试。') from None
        except ValueError:
            raise ServiceError('Anam 创建形象返回数据格式异常。') from None
    finally:
        if upload_path != image_path:
            upload_path.unlink(missing_ok=True)

    avatar_obj = data.get('data') if isinstance(data, dict) and isinstance(data.get('data'), dict) else data
    if not isinstance(avatar_obj, dict) or not avatar_obj.get('id'):
        raise ServiceError('Anam 未返回有效的形象 ID。')
    normalized = _normalize_avatar(avatar_obj)
    normalized['is_custom'] = True
    return normalized


def create_session_token(
    api_key: SecretStr,
    *,
    avatar_id: str,
    voice_id: str,
    llm_id: str,
    system_prompt: str,
    name: str = '衢有礼',
    language_code: str = 'zh',
    max_session_length_seconds: int = 180,
) -> dict[str, Any]:
    avatar_id = avatar_id.strip()
    voice_id = voice_id.strip()
    llm_id = llm_id.strip()
    system_prompt = system_prompt.strip()
    if not avatar_id or not voice_id or not llm_id:
        raise ServiceError('请先选择有效的 Anam 形象、音色与对话模型。')
    if not system_prompt:
        raise ServiceError('请填写角色设定提示词。')
    max_seconds = max(30, min(int(max_session_length_seconds), 600))

    payload = {
        'personaConfig': {
            'name': name.strip() or '衢有礼',
            'avatarId': avatar_id,
            'voiceId': voice_id,
            'llmId': llm_id,
            'systemPrompt': system_prompt[:6000],
            'languageCode': language_code or 'zh',
            'maxSessionLengthSeconds': max_seconds,
        }
    }
    headers = {**_headers(api_key), 'Content-Type': 'application/json'}
    try:
        with _anam_client(20.0) as client:
            resp = client.post(f'{ANAM_API_BASE}/v1/auth/session-token', headers=headers, json=payload)
            resp.raise_for_status()
            data = resp.json()
    except httpx.HTTPStatusError as exc:
        if exc.response.status_code in (401, 403):
            raise ServiceError('Anam API Key 无效或额度已用尽，请检查账户状态。') from None
        raise ServiceError(f'创建 Anam 会话令牌失败（HTTP {exc.response.status_code}）。') from None
    except httpx.ProxyError as exc:
        print(f'[anam_live] create_session_token proxy error: {exc}', file=sys.stderr, flush=True)
        raise ServiceError('无法通过代理连接 Anam 创建会话，请检查本机代理或网络连接。') from None
    except httpx.HTTPError as exc:
        print(f'[anam_live] create_session_token error: {exc.__class__.__name__}: {exc}', file=sys.stderr, flush=True)
        raise ServiceError('连接 Anam 创建会话失败，请检查网络连接。') from None
    except ValueError:
        raise ServiceError('Anam 会话响应格式异常。') from None

    token = data.get('sessionToken') if isinstance(data, dict) else None
    if not isinstance(token, str) or not token:
        raise ServiceError('Anam 未返回有效的 sessionToken。')
    return {
        'session_token': token,
        'avatar_id': avatar_id,
        'voice_id': voice_id,
        'llm_id': llm_id,
        'max_session_length_seconds': max_seconds,
    }
