"""Public copy-model metadata, never credentials. Clients select IDs, not arbitrary URLs."""
from __future__ import annotations

import ipaddress
import re
import socket
import threading
import time
from urllib.parse import urlsplit

import httpx

from quzhou_ip.config_loader import load_yaml


PINNED = load_yaml('config/copy_providers.yaml')
_PROTOCOLS = {
    '@ai-sdk/openai-compatible': 'chat',
    '@ai-sdk/openai': 'chat',
    '@ai-sdk/anthropic': 'anthropic',
}


def _public_api(api: str) -> bool:
    # Reject local names, IP literals, credentials, ports, query parameters and URL templates.
    return bool(re.fullmatch(r'https://(?:[a-zA-Z0-9-]+\.)+[a-zA-Z]{2,}(?:/[\w.~-]+)*', api, re.ASCII))


def public_destination(api: str) -> bool:
    try:
        addresses = socket.getaddrinfo(urlsplit(api).hostname, 443, type=socket.SOCK_STREAM)
        return bool(addresses) and all(ipaddress.ip_address(row[4][0]).is_global for row in addresses)
    except (OSError, ValueError, UnicodeError):
        return False


def _models(raw: dict) -> list[dict]:
    models = raw.get('models')
    if not isinstance(models, dict):
        return []
    result = []
    for mid, m in models.items():
        if not isinstance(m, dict) or m.get('status') == 'deprecated':
            continue
        modes = m.get('modalities') or {}
        if not isinstance(modes, dict) or not all('text' in (modes.get(k) or []) for k in ('input', 'output')):
            continue
        result.append({'id': mid, 'name': str(m.get('name') or mid), 'date': str(m.get('release_date') or '')})
    return sorted(result, key=lambda m: m['date'], reverse=True)


def build_providers(raw: dict) -> dict[str, dict]:
    providers = {}
    for pid, entry in {**PINNED, **raw}.items():
        if pid == 'template' or not isinstance(entry, dict):
            continue
        models = _models(entry)
        if pid in PINNED:
            info = PINNED[pid]
            protocol = info.get('protocol', 'chat')
        else:
            info = entry
            protocol = _PROTOCOLS.get(info.get('npm'))
            if not models or not protocol:
                continue
        api = str(info.get('api') or '').rstrip('/')
        if not _public_api(api):
            continue
        providers[pid] = {'id': pid, 'name': str(info.get('name') or pid), 'api': api,
                          'protocol': protocol, 'models': models, 'pinned': pid in PINNED}
    return providers


class Catalog:
    def __init__(self):
        self.lock = threading.Lock()
        self.providers = build_providers({})
        self.updated = None
        self.next_attempt = 0.0
        self.stale = True

    def get(self, refresh: bool = False) -> dict:
        with self.lock:
            now = time.monotonic()
            if now >= self.next_attempt and (refresh or self.updated is None or now - self.updated >= 3600):
                self.next_attempt = now + 30  # Coalesce concurrent refreshes, including after failures.
                try:
                    response = httpx.get('https://models.dev/api.json', timeout=5)
                    response.raise_for_status()
                    raw = response.json()
                    if not isinstance(raw, dict) or not raw:
                        raise ValueError
                    providers = build_providers(raw)
                    if not any(p['models'] for p in providers.values()):
                        raise ValueError
                except (httpx.HTTPError, TypeError, ValueError):
                    self.stale = True
                else:
                    self.providers = providers
                    self.updated = now
                    self.stale = False
            return {'providers': list(self.providers.values()), 'stale': self.stale}

    def resolve(self, pid: str) -> dict | None:
        # Pinned services work without a catalog round trip, even on a cold start.
        if pid not in PINNED:
            self.get()
        return self.providers.get(pid)


catalog = Catalog()
