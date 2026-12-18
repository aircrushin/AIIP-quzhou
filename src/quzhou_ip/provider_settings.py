"""Per-user provider settings, outside the repository and all Studio file routes."""
from __future__ import annotations

import json
import os
import re
from pathlib import Path
import stat
from tempfile import NamedTemporaryFile
from threading import Lock
from typing import Literal

from pydantic import BaseModel, ConfigDict, SecretStr, ValidationError, field_validator

from quzhou_ip.errors import ServiceError


class ProviderSettings(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True, hide_input_in_errors=True)
    region: Literal['cn', 'global'] = 'cn'
    minimax_key: SecretStr | None = None
    sync_key: SecretStr | None = None
    # OpenRouter copy model, used by Studio copy and the live slicer's AI rerank
    openrouter_key: SecretStr | None = None
    openrouter_model: str = ''
    # Volcengine FlowAct-R1 realtime digital human + ByteRTC
    volc_access_key: SecretStr | None = None
    volc_secret_key: SecretStr | None = None
    volc_sts_token: SecretStr | None = None
    volc_app_id: SecretStr | None = None
    rtc_app_id: SecretStr | None = None
    rtc_app_key: SecretStr | None = None
    volc_role_url: SecretStr | None = None

    @field_validator('minimax_key', 'sync_key', 'openrouter_key', 'volc_access_key', 'volc_secret_key', 'volc_sts_token',
                     'volc_app_id', 'rtc_app_id', 'rtc_app_key', 'volc_role_url')
    @classmethod
    def validate_key(cls, key: SecretStr | None) -> SecretStr | None:
        if key is not None:
            value = key.get_secret_value()
            if len(value) > 2048 or (value and (not value.isascii() or any(not 33 <= ord(c) <= 126 for c in value))):
                raise ValueError('API Key 格式无效。')
        return key

    @field_validator('openrouter_model')
    @classmethod
    def validate_openrouter_model(cls, model: str) -> str:
        # OpenRouter model IDs look like "vendor/model" (optionally with :variant); blank means default.
        if model and (len(model) > 128 or not re.fullmatch(r'[\w.~-]+/[\w.~:-]+', model, re.ASCII)):
            raise ValueError('模型 ID 格式无效。')
        return model

    def status(self) -> dict:
        volc_fields = ('volc_access_key', 'volc_secret_key', 'volc_sts_token', 'volc_app_id',
                       'rtc_app_id', 'rtc_app_key', 'volc_role_url')
        required_volc_fields = tuple(name for name in volc_fields if name != 'volc_sts_token')
        return {'region': self.region, 'minimax': bool(self.minimax_key), 'sync': bool(self.sync_key),
                'openrouter': bool(self.openrouter_key), 'openrouter_model': self.openrouter_model,
                'volc': all(getattr(self, name) for name in required_volc_fields),
                **{name: bool(getattr(self, name)) for name in volc_fields}}


class ProviderSettingsStore:
    def __init__(self, path: Path | None = None):
        self.path = path if path is not None else Path.home() / '.quzhou-studio' / 'provider-settings.json'
        self._lock = Lock()

    def load(self) -> ProviderSettings:
        try:
            fd = os.open(self.path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
            with os.fdopen(fd, 'rb') as file:
                mode = os.fstat(file.fileno())
                if not stat.S_ISREG(mode.st_mode) or mode.st_uid != os.getuid() or mode.st_mode & 0o077:
                    raise OSError('Unexpected permissions')
                parsed = json.loads(file.read(16384).decode('utf-8'))
                if isinstance(parsed, dict):
                    parsed.pop('anam_key', None)  # legacy Anam setting, replaced by Volcengine
                return ProviderSettings.model_validate(parsed)
        except FileNotFoundError:
            return ProviderSettings()
        except (OSError, ValidationError, ValueError, UnicodeDecodeError):
            raise ServiceError('无法读取本机 API 设置，请检查设置文件和权限。') from None

    def save(self, payload: object) -> ProviderSettings:
        update = ProviderSettings.model_validate(payload)
        with self._lock:
            previous = self.load()
            if ('region' in update.model_fields_set and update.region != previous.region
                    and previous.minimax_key and 'minimax_key' not in update.model_fields_set):
                raise ServiceError('更换 MiniMax 服务区时，请同时填写新密钥或清除旧密钥。')
            values = previous.model_dump() | update.model_dump(exclude_unset=True)
            current = ProviderSettings.model_validate(values)
            # Write only from this explicit settings operation, never from job requests.
            tmp = None
            try:
                self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
                with NamedTemporaryFile(mode='w', encoding='utf-8', dir=self.path.parent, delete=False) as file:
                    tmp = Path(file.name)
                    json.dump({'region': current.region, 'openrouter_model': current.openrouter_model, **{
                        field: key.get_secret_value() if key else None
                        for field, key in [('minimax_key', current.minimax_key), ('sync_key', current.sync_key),
                                           ('openrouter_key', current.openrouter_key),
                                           ('volc_access_key', current.volc_access_key),
                                           ('volc_secret_key', current.volc_secret_key),
                                           ('volc_sts_token', current.volc_sts_token),
                                           ('volc_app_id', current.volc_app_id),
                                           ('rtc_app_id', current.rtc_app_id),
                                           ('rtc_app_key', current.rtc_app_key),
                                           ('volc_role_url', current.volc_role_url)]
                    }}, file)
                tmp.replace(self.path)
            except OSError:
                raise ServiceError('无法保存本机 API 设置，请检查写入权限。') from None
            finally:
                if tmp and tmp.exists():
                    tmp.unlink(missing_ok=True)
            return current

    def film_payload(self, payload: object) -> object:
        if not isinstance(payload, dict) or payload.get('engine') != 'cloud_film':
            return payload
        options = payload.get('cloud')
        if not isinstance(options, dict) or {'minimax_key', 'sync_key', 'region'} & options.keys():
            raise ServiceError('请在 API 设置中保存密钥，导出时只选择模型和效果。')
        saved = self.load()
        if not saved.minimax_key:
            raise ServiceError('请先在 API 设置保存 MiniMax API Key。')
        sync = options.get('sync_model')
        if sync and not saved.sync_key:
            raise ServiceError('请先在 API 设置保存 Sync API Key，或关闭口型。')
        return {**payload, 'cloud': {**options, 'region': saved.region, 'minimax_key': saved.minimax_key,
                                     'sync_key': saved.sync_key if sync else None}}

    def openrouter_ai(self) -> dict:
        """Saved OpenRouter copy model for jobs that accept an `ai` block; empty when nothing is saved."""
        saved = self.load()
        if not saved.openrouter_key:
            return {}
        return {'copy_provider': 'openrouter', 'copy_key': saved.openrouter_key.get_secret_value(),
                'copy_api': 'https://openrouter.ai/api/v1', 'copy_model': saved.openrouter_model}

    def use_openrouter(self, payload: dict) -> dict:
        """Fill a missing `ai` block or an empty `ai.copy_key` from the saved OpenRouter key.

        A request that names another provider, or carries a typed key, is left untouched.
        """
        ai = payload.get('ai')
        if ai is None:
            ai = {}
        if not isinstance(ai, dict):
            return payload
        provider = str(ai.get('copy_provider') or 'openrouter')
        if provider != 'openrouter' or str(ai.get('copy_key') or '').strip():
            return payload
        saved = self.openrouter_ai()
        if not saved:
            return payload
        return {**payload, 'ai': {**saved, 'copy_api': ai.get('copy_api') or saved['copy_api'],
                                  'copy_model': str(ai.get('copy_model') or '').strip() or saved['copy_model']}}

    def use_minimax(self, payload: dict) -> dict:
        ai = payload.get('ai')
        if not isinstance(ai, dict) or ai.get('minimax_key') != '':
            return payload
        saved = self.load()
        if not saved.minimax_key:
            return payload
        return {**payload, 'ai': {**ai, 'minimax_key': saved.minimax_key.get_secret_value(), 'region': saved.region}}

    _VOLC_ENV_KEYS = {
        'volc_access_key': ('VOLC_ACCESS_KEY', 'VOLCENGINE_ACCESS_KEY_ID'),
        'volc_secret_key': ('VOLC_SECRET_KEY', 'VOLCENGINE_SECRET_ACCESS_KEY'),
        'volc_sts_token': ('VOLC_STS_TOKEN', 'VOLCENGINE_SECURITY_TOKEN'),
        'volc_app_id': ('VOLC_APP_ID', 'VOLCENGINE_ACCOUNT_ID'),
        'rtc_app_id': ('VOLC_RTC_APP_ID',),
        'rtc_app_key': ('VOLC_RTC_APP_KEY',),
        'volc_role_url': ('VOLC_ROLE_URL',),
    }

    def get_volc_credentials(self) -> dict[str, str]:
        saved = self.load()
        values: dict[str, str] = {}
        for field, env_names in self._VOLC_ENV_KEYS.items():
            secret = getattr(saved, field)
            value = secret.get_secret_value().strip() if secret else ''
            if not value:
                for env_name in env_names:
                    value = os.environ.get(env_name, '').strip()
                    if value:
                        break
            values[field] = value
        # Map storage field names onto VolcLiveCredentials constructor kwargs.
        return {
            'access_key_id': values.get('volc_access_key', ''),
            'secret_access_key': values.get('volc_secret_key', ''),
            'sts_token': values.get('volc_sts_token', ''),
            'volc_app_id': values.get('volc_app_id', ''),
            'rtc_app_id': values.get('rtc_app_id', ''),
            'rtc_app_key': values.get('rtc_app_key', ''),
            'role_url': values.get('volc_role_url', ''),
        }
