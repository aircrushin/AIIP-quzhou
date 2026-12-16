"""Local CLI adapters with sandboxed and opt-in workspace native agent modes.

Supports one-shot and structured streaming events, read-only sandbox (default),
workspace read-only/write agent execution, and validated native session resume.
"""
from __future__ import annotations

from collections.abc import Callable
import json
import os
from pathlib import Path
import queue
import re
import shutil
import signal
import subprocess
import tempfile
import threading
import time
from typing import Any, Literal

from quzhou_ip.studio_ai import ServiceError

Harness = Literal['claude', 'codex']
AgentMode = Literal['sandbox', 'workspace-ro', 'workspace-write']
_NAMES = {'claude': 'Claude Code', 'codex': 'Codex'}
_MODE_LABELS: dict[AgentMode, str] = {
    'sandbox': '只读沙箱',
    'workspace-ro': '工作区只读',
    'workspace-write': '工作区可写',
}
_MODE_SANDBOX: dict[AgentMode, str] = {
    'sandbox': 'read-only',
    'workspace-ro': 'workspace-read-only',
    'workspace-write': 'workspace-write',
}
_MAX_RESPONSE = 128 * 1024
_MAX_STREAM_BYTES = 2 * 1024 * 1024
_MAX_WORKSPACE_STREAM_BYTES = 4 * 1024 * 1024
_MAX_LINE_BYTES = 256 * 1024
_MAX_EVENT_TEXT = 16 * 1024
_MAX_TRACE_EVENTS = 400
_TIMEOUT_SECONDS = 120.0
_WORKSPACE_TIMEOUT_SECONDS = 300.0
_KILL_GRACE_SECONDS = 0.5
_SECRET_ENV_HINT_RE = re.compile(r'(?:KEY|TOKEN|SECRET|PASSWORD|PASSWD|CREDENTIAL|AUTH|COOKIE)', re.I)
_SECRET_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r'(?i)\b(bearer\s+)[A-Za-z0-9._~+/=-]{8,}'), r'\1[REDACTED]'),
    (re.compile(r'(?i)\b((?:x-api-key|api[_-]?key|access[_-]?token|auth[_-]?token|secret[_-]?key|password|token)\s*[:=]\s*["\']?)[^\s"\',;}{]{6,}'), r'\1[REDACTED]'),
    (re.compile(r'\b(?:sk-(?:ant-|proj-)?|ghp_|gho_|glpat-|xox[baprs]-|AIza)[A-Za-z0-9._-]{8,}'), '[REDACTED]'),
)
_MODEL_RE = re.compile(r'^[A-Za-z0-9][A-Za-z0-9._:/@\[\]-]{0,127}$')
_SESSION_ID_RE = re.compile(r'^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$')
_MAX_MODEL_CACHE_BYTES = 2 * 1024 * 1024

_CLAUDE_MODELS: tuple[dict[str, str], ...] = (
    {'id': 'sonnet', 'label': 'Sonnet（最新默认）'},
    {'id': 'opus', 'label': 'Opus（深度策划）'},
    {'id': 'haiku', 'label': 'Haiku（轻量极速）'},
    {'id': 'fable', 'label': 'Fable'},
    {'id': 'claude-sonnet-5-5', 'label': 'Claude Sonnet 5.5'},
    {'id': 'claude-opus-5-5', 'label': 'Claude Opus 5.5'},
    {'id': 'claude-haiku-5-5', 'label': 'Claude Haiku 5.5'},
    {'id': 'claude-fable-5-2', 'label': 'Claude Fable 5.2'},
)

_CODEX_FALLBACK_MODELS: tuple[dict[str, str], ...] = (
    {'id': 'gpt-5.4', 'label': 'GPT-5.4'},
    {'id': 'gpt-5.3-codex', 'label': 'GPT-5.3 Codex'},
    {'id': 'gpt-5.2-codex', 'label': 'GPT-5.2 Codex'},
    {'id': 'gpt-5.1-codex-mini', 'label': 'GPT-5.1 Codex Mini'},
    {'id': 'o3', 'label': 'o3'},
)


def is_valid_model(model: str) -> bool:
    return bool(_MODEL_RE.fullmatch(model))


def normalize_model(model: str | None) -> str | None:
    if model is None:
        return None
    if not isinstance(model, str):
        raise ServiceError('模型名称格式无效。')
    cleaned = model.strip()
    if not cleaned:
        return None
    if not is_valid_model(cleaned):
        raise ServiceError('模型名称格式无效，只能包含字母、数字和常见分隔符，且不能以 - 开头。')
    return cleaned


def is_valid_session_id(session_id: str) -> bool:
    return bool(_SESSION_ID_RE.fullmatch(session_id))


def normalize_session_id(session_id: str | None) -> str | None:
    if session_id is None:
        return None
    if not isinstance(session_id, str):
        raise ServiceError('会话 ID 格式无效。')
    cleaned = session_id.strip()
    if not cleaned:
        return None
    if not is_valid_session_id(cleaned):
        raise ServiceError('会话 ID 格式无效，不能包含空白或以 - 开头。')
    return cleaned


def normalize_mode(mode: str | None) -> AgentMode:
    if mode is None or mode == '':
        return 'sandbox'
    if mode in _MODE_LABELS:
        return mode  # type: ignore[return-value]
    raise ServiceError('不支持的执行模式，请选择只读沙箱、工作区只读或工作区可写。')


def _codex_cached_models() -> list[dict[str, str]]:
    codex_home = os.environ.get('CODEX_HOME')
    cache_path = (Path(codex_home) if codex_home else Path.home() / '.codex') / 'models_cache.json'
    try:
        if cache_path.is_symlink() or not cache_path.is_file() or cache_path.stat().st_size > _MAX_MODEL_CACHE_BYTES:
            return [dict(m) for m in _CODEX_FALLBACK_MODELS]
        raw = json.loads(cache_path.read_text(encoding='utf-8'))
        entries = raw.get('models') if isinstance(raw, dict) else None
        if not isinstance(entries, list):
            return [dict(m) for m in _CODEX_FALLBACK_MODELS]
        ranked: list[tuple[int, int, dict[str, str]]] = []
        seen: set[str] = set()
        for idx, item in enumerate(entries):
            if not isinstance(item, dict) or item.get('visibility') != 'list':
                continue
            slug = item.get('slug')
            if not isinstance(slug, str) or not is_valid_model(slug) or slug in seen:
                continue
            seen.add(slug)
            label = item.get('display_name')
            display = label.strip()[:80] if isinstance(label, str) and label.strip() else slug
            priority = item.get('priority')
            rank = priority if isinstance(priority, int) else 1000
            ranked.append((rank, idx, {'id': slug, 'label': display}))
        if not ranked:
            return [dict(m) for m in _CODEX_FALLBACK_MODELS]
        ranked.sort(key=lambda row: (row[0], row[1]))
        return [row[2] for row in ranked[:24]]
    except (OSError, ValueError, TypeError):
        return [dict(m) for m in _CODEX_FALLBACK_MODELS]


def available_models(provider: Harness) -> list[dict[str, str]]:
    """Return selectable model options for a CLI harness without exposing account data."""
    if provider == 'claude':
        return [dict(m) for m in _CLAUDE_MODELS]
    if provider == 'codex':
        return _codex_cached_models()
    raise ServiceError('请选择 Claude Code 或 Codex。')


def all_models() -> dict[str, list[dict[str, str]]]:
    return {key: available_models(key) for key in ('claude', 'codex')}


class HarnessStreamError(ServiceError):
    """Raised when a streaming CLI invocation fails, carrying any partial trace collected."""

    def __init__(self, message: str, trace: dict[str, Any] | None = None) -> None:
        super().__init__(message)
        self.trace = trace


def _environment() -> dict[str, str]:
    # Use the CLI's own login store. Never forward Studio tokens, API keys or nested agent context.
    keep = ('HOME', 'USER', 'LOGNAME', 'PATH', 'LANG', 'LC_ALL', 'TMPDIR', 'SYSTEMROOT',
            'USERPROFILE', 'APPDATA', 'LOCALAPPDATA', 'CODEX_HOME', 'CLAUDE_CONFIG_DIR',
            'HTTPS_PROXY', 'HTTP_PROXY', 'NO_PROXY', 'SSL_CERT_FILE', 'NODE_EXTRA_CA_CERTS')
    return {key: os.environ[key] for key in keep if key in os.environ}


def _binary(provider: Harness) -> str:
    if provider not in _NAMES:
        raise ServiceError('请选择 Claude Code 或 Codex。')
    exe = shutil.which(provider)
    if not exe:
        raise ServiceError(f'未找到 {_NAMES[provider]}，请安装后重新启动工坊。')
    return str(Path(exe).absolute())


def status(provider: Harness) -> str:
    """Only return a state, not account identifiers, config, paths or raw CLI output."""
    try:
        exe = _binary(provider)
    except ServiceError:
        return 'missing'
    args = ['auth', 'status', '--json'] if provider == 'claude' else ['login', 'status']
    try:
        with tempfile.TemporaryDirectory() as tmp:
            proc = subprocess.run([exe, *args], env=_environment(), cwd=tmp, stdin=subprocess.DEVNULL,
                                  capture_output=True, timeout=6)
        if provider == 'claude':
            logged_in = json.loads(proc.stdout)['loggedIn']
            return 'ready' if logged_in else 'login'
        if proc.returncode == 0:
            return 'ready'
        if b'not logged in' in (proc.stdout + proc.stderr).lower():
            return 'login'
    except (OSError, subprocess.SubprocessError, ValueError, TypeError, KeyError):
        pass
    return 'unknown'


def _kill_process(process: subprocess.Popen[bytes]) -> None:
    if os.name == 'posix':
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
    else:
        process.kill()


def _error_for_exit(provider: Harness, diagnostic: bytes) -> ServiceError:
    lower = diagnostic.lower()
    if any(word in lower for word in (b'not logged in', b'login required', b'authentication', b'401')):
        return ServiceError(f'请先在终端运行 {provider}，登录后重新检测。')
    if any(word in lower for word in (b'quota', b'rate limit', b'429', b'usage limit')):
        return ServiceError(f'{_NAMES[provider]} 暂无可用额度，请稍后重试或选本地编排。')
    if any(word in lower for word in (b'model_not_found', b'invalid model', b'unknown model', b'does not exist', b'not supported when using')):
        return ServiceError(f'{_NAMES[provider]} 不支持所选模型，请切换其他模型或改用默认模型。')
    if any(word in lower for word in (b'no conversation found', b'session not found', b'unknown session', b'thread not found', b'could not find session')):
        return ServiceError(f'{_NAMES[provider]} 未找到可续接的原生会话，请重置会话后重试。')
    return ServiceError(f'{_NAMES[provider]} 未能完成策划，请检查 CLI 版本、登录和网络。')


def _resolve_workspace(mode: AgentMode, workspace: Path | None, temp_dir: Path) -> Path:
    if mode == 'sandbox':
        return temp_dir
    if workspace is None:
        raise ServiceError('工作区模式需要指定有效的项目目录。')
    resolved = Path(workspace).resolve()
    if not resolved.is_dir():
        raise ServiceError('工作区目录不存在或不可访问。')
    return resolved


def _build_cli_args(
    provider: Harness,
    exe: str,
    *,
    streaming: bool,
    spec: str,
    schema_arg: str,
    reply_arg: str,
    model: str | None,
    mode: AgentMode,
    session_id: str | None,
) -> list[str]:
    if provider == 'claude':
        if mode == 'sandbox':
            args = [exe, '-p', '--safe-mode', '--tools', '', '--strict-mcp-config',
                    '--disable-slash-commands', '--permission-mode', 'dontAsk',
                    '--no-session-persistence']
        elif mode == 'workspace-ro':
            args = [exe, '-p', '--safe-mode', '--tools', 'Read,Glob,Grep',
                    '--allowedTools', 'Read', 'Glob', 'Grep',
                    '--strict-mcp-config', '--disable-slash-commands',
                    '--permission-mode', 'dontAsk']
        else:
            args = [exe, '-p', '--safe-mode', '--tools', 'Read,Glob,Grep,Edit,Write,Bash',
                    '--allowedTools', 'Read', 'Glob', 'Grep', 'Edit', 'Write', 'Bash',
                    '--strict-mcp-config', '--disable-slash-commands',
                    '--permission-mode', 'acceptEdits']
        if streaming:
            args.extend(['--verbose', '--output-format', 'stream-json', '--include-partial-messages'])
        else:
            args.extend(['--output-format', 'json'])
        args.extend(['--json-schema', spec])
        if model:
            args.extend(['--model', model])
        if session_id:
            args.extend(['--resume', session_id])
        return args

    if mode == 'sandbox':
        args = [exe, 'exec']
        if streaming:
            args.append('--json')
        args.extend(['--ephemeral', '--skip-git-repo-check', '--ignore-user-config',
                     '--sandbox', 'read-only', '-c', 'approval_policy="never"', '-c', 'web_search="disabled"',
                     '--disable', 'shell_tool', '--disable', 'unified_exec', '--disable', 'apps',
                     '--disable', 'hooks', '--disable', 'plugins', '--disable', 'multi_agent',
                     '--output-schema', schema_arg, '--output-last-message', reply_arg])
        if model:
            args.extend(['--model', model])
        args.append('-')
        return args

    codex_sandbox = 'read-only' if mode == 'workspace-ro' else 'workspace-write'
    if session_id:
        args = [exe, 'exec', 'resume']
        if streaming:
            args.append('--json')
        args.extend(['--skip-git-repo-check', '--ignore-user-config',
                     '-c', f'sandbox_mode="{codex_sandbox}"',
                     '-c', 'approval_policy="never"', '-c', 'web_search="disabled"',
                     '--output-schema', schema_arg, '--output-last-message', reply_arg])
        if model:
            args.extend(['--model', model])
        args.extend([session_id, '-'])
        return args

    args = [exe, 'exec']
    if streaming:
        args.append('--json')
    args.extend(['--skip-git-repo-check', '--ignore-user-config',
                 '--sandbox', codex_sandbox,
                 '-c', 'approval_policy="never"', '-c', 'web_search="disabled"',
                 '--output-schema', schema_arg, '--output-last-message', reply_arg])
    if model:
        args.extend(['--model', model])
    args.append('-')
    return args


def _invoke(args: list[str], prompt: str, work: Path, provider: Harness, *, timeout: float = _TIMEOUT_SECONDS) -> bytes:
    with subprocess.Popen(args, env=_environment(), cwd=work, stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          start_new_session=os.name == 'posix') as process:
        try:
            out, err = process.communicate(prompt.encode('utf-8'), timeout=timeout)
        except subprocess.TimeoutExpired:
            _kill_process(process)
            process.communicate()
            limit = f'{timeout / 60:g} 分钟' if timeout >= 60 else f'{timeout:g} 秒'
            raise ServiceError(f'策划超过 {limit}，已停止。请缩短要求或改用本地编排。') from None
    if process.returncode:
        raise _error_for_exit(provider, err + out)
    return out


def ask(
    provider: Harness,
    prompt: str,
    schema: dict[str, Any],
    *,
    model: str | None = None,
    mode: AgentMode = 'sandbox',
    workspace: Path | None = None,
    session_id: str | None = None,
    timeout: float | None = None,
) -> dict:
    exe = _binary(provider)
    chosen_model = normalize_model(model)
    chosen_mode = normalize_mode(mode)
    chosen_session = normalize_session_id(session_id)
    if chosen_mode == 'sandbox' and chosen_session:
        raise ServiceError('只读沙箱模式不支持续接原生会话，请切换至工作区模式。')
    spec = json.dumps(schema, ensure_ascii=False, separators=(',', ':'))
    if timeout is None:
        timeout = _TIMEOUT_SECONDS if chosen_mode == 'sandbox' else _WORKSPACE_TIMEOUT_SECONDS
    try:
        with tempfile.TemporaryDirectory(prefix='studio-brief-') as tmp:
            tmp_dir = Path(tmp)
            work = _resolve_workspace(chosen_mode, workspace, tmp_dir)
            schema_file = tmp_dir / 'schema.json'
            reply_file = tmp_dir / 'reply.json'
            if provider == 'codex':
                schema_file.write_text(spec, encoding='utf-8')
            schema_arg = 'schema.json' if chosen_mode == 'sandbox' else str(schema_file)
            reply_arg = 'reply.json' if chosen_mode == 'sandbox' else str(reply_file)
            args = _build_cli_args(
                provider, exe, streaming=False, spec=spec,
                schema_arg=schema_arg, reply_arg=reply_arg,
                model=chosen_model, mode=chosen_mode, session_id=chosen_session,
            )
            if provider == 'claude':
                raw = _invoke(args, prompt, work, provider, timeout=timeout)
                if len(raw) > _MAX_RESPONSE:
                    raise ValueError
                envelope = json.loads(raw)
                if not isinstance(envelope, dict) or envelope.get('is_error'):
                    raise ValueError
                result = envelope.get('structured_output') or json.loads(envelope['result'])
            else:
                _invoke(args, prompt, work, provider, timeout=timeout)
                if reply_file.is_symlink() or not reply_file.is_file() or reply_file.stat().st_size > _MAX_RESPONSE:
                    raise ValueError
                result = json.loads(reply_file.read_bytes())
            if not isinstance(result, dict):
                raise ValueError
            return result
    except ServiceError:
        raise
    except (KeyError, TypeError, ValueError, RecursionError):
        raise ServiceError('模型没有返回合规的分镜，请重新描述需求。') from None
    except OSError:
        raise ServiceError(f'无法运行 {_NAMES[provider]}，请检查安装与系统权限。') from None


def _clip_text(value: str, limit: int = _MAX_EVENT_TEXT) -> str:
    if len(value) <= limit:
        return value
    return value[:limit] + f'…(已截断，共 {len(value)} 字)'


def _clip_data(value: Any, depth: int = 0) -> Any:
    if depth > 6:
        return '…'
    if isinstance(value, str):
        return _clip_text(value, 4096)
    if isinstance(value, list):
        items = [_clip_data(v, depth + 1) for v in value[:40]]
        if len(value) > 40:
            items.append(f'…(共 {len(value)} 项)')
        return items
    if isinstance(value, dict):
        out: dict[str, Any] = {}
        for idx, (k, v) in enumerate(value.items()):
            if idx >= 40:
                out['…'] = f'共 {len(value)} 项'
                break
            out[str(k)] = _clip_data(v, depth + 1)
        return out
    return value


def _command_preview(provider: Harness, args: list[str]) -> list[str]:
    display: list[str] = [provider]
    skip_next = False
    for idx, token in enumerate(args[1:], 1):
        if skip_next:
            skip_next = False
            continue
        if token == '--json-schema' and idx + 1 < len(args):
            display.extend(['--json-schema', '<schema>'])
            skip_next = True
        elif token in ('--output-schema', '--output-last-message') and idx + 1 < len(args):
            display.extend([token, Path(args[idx + 1]).name])
            skip_next = True
        else:
            display.append(token)
    return display


def _text_from_content(content: Any) -> str:
    if isinstance(content, str):
        return _clip_text(content)
    if isinstance(content, list):
        parts = []
        for item in content:
            if isinstance(item, dict) and isinstance(item.get('text'), str):
                parts.append(item['text'])
            elif isinstance(item, str):
                parts.append(item)
            else:
                parts.append(json.dumps(item, ensure_ascii=False))
        return _clip_text('\n'.join(parts))
    if content is None:
        return ''
    return _clip_text(json.dumps(content, ensure_ascii=False))


class _StreamTracker:
    def __init__(self, provider: Harness, command: list[str], prompt: str, schema: dict[str, Any],
                 on_event: Callable[[dict[str, Any]], None] | None, *, model: str | None = None,
                 mode: AgentMode = 'sandbox', workspace_label: str | None = None,
                 resumed_session_id: str | None = None) -> None:
        self.provider = provider
        self.command = command
        self.mode = mode
        self.workspace_label = workspace_label
        self.resumed_session_id = resumed_session_id
        self.started = time.monotonic()
        self.on_event = on_event
        self.events: list[dict[str, Any]] = []
        self._seq = 0
        self.model: str | None = model
        self.session_id: str | None = resumed_session_id
        self.usage: dict[str, Any] | None = None
        self.cost_usd: float | None = None
        self.structured_result: dict[str, Any] | None = None
        self.result_is_error = False
        self._claude_msg_id: str | None = None
        self._claude_msg_seq = 0
        self._claude_block_kinds: dict[tuple[str, int], tuple[str, str]] = {}
        self._claude_tool_names: dict[str, str] = {}
        input_data: dict[str, Any] = {
            'command': command,
            'mode': mode,
            'prompt': _clip_text(prompt, 32768),
            'schema': schema,
        }
        if model:
            input_data['model'] = model
        if workspace_label:
            input_data['workspace'] = workspace_label
        if resumed_session_id:
            input_data['resumed_session_id'] = resumed_session_id
        self.emit(kind='input', title=f'{_NAMES[provider]} 输入（{_MODE_LABELS[mode]}）', status='done', data=input_data)

    def emit(self, *, kind: str, title: str, text: str = '', data: Any = None,
             status: str = 'done', delta: bool = False, replace: bool = False,
             item_id: str | None = None, raw: Any = None) -> dict[str, Any]:
        self._seq += 1
        event: dict[str, Any] = {
            'id': f'ev-{self._seq}',
            'ts': round(time.monotonic() - self.started, 3),
            'provider': self.provider,
            'kind': kind,
            'title': title,
            'status': status,
        }
        if item_id:
            event['item_id'] = item_id
        if text:
            event['text'] = _clip_text(text)
        if data is not None:
            event['data'] = _clip_data(data)
        if delta:
            event['delta'] = True
        if replace:
            event['replace'] = True
        if raw is not None:
            event['raw'] = _clip_data(raw)
        self._record(event)
        if self.on_event:
            self.on_event(event)
        return event

    def _record(self, event: dict[str, Any]) -> None:
        item_id = event.get('item_id')
        if item_id:
            for existing in reversed(self.events):
                if existing.get('item_id') == item_id and existing.get('kind') == event['kind']:
                    if event.get('delta'):
                        existing['text'] = _clip_text(existing.get('text', '') + event.get('text', ''))
                        existing['ts'] = event['ts']
                        existing['status'] = event['status']
                        return
                    if event.get('replace'):
                        keep_id = existing['id']
                        existing.clear()
                        existing['id'] = keep_id
                        existing.update({k: v for k, v in event.items() if k not in ('id', 'delta', 'replace')})
                        return
                    break
        if len(self.events) < _MAX_TRACE_EVENTS:
            stored = {k: v for k, v in event.items() if k not in ('delta', 'replace')}
            self.events.append(stored)

    def summary(self, raw_output: dict[str, Any] | None = None) -> dict[str, Any]:
        return {
            'provider': self.provider,
            'mode': self.mode,
            'sandbox': _MODE_SANDBOX[self.mode],
            'workspace': self.workspace_label,
            'command': self.command,
            'duration_ms': int((time.monotonic() - self.started) * 1000),
            'model': self.model,
            'session_id': self.session_id,
            'resumed_session_id': self.resumed_session_id,
            'usage': self.usage,
            'cost_usd': self.cost_usd,
            'events': self.events,
            'raw_output': _clip_data(raw_output) if raw_output is not None else None,
        }

    def handle_stdout_line(self, line: str) -> None:
        stripped = line.strip()
        if not stripped:
            return
        try:
            obj = json.loads(stripped)
        except ValueError:
            self.emit(kind='raw', title='CLI 输出日志', text=stripped, status='done')
            return
        if not isinstance(obj, dict):
            self.emit(kind='raw', title='CLI 事件', data=obj, status='done')
            return
        if self.provider == 'claude':
            self._handle_claude(obj)
        else:
            self._handle_codex(obj)

    def _handle_claude(self, obj: dict[str, Any]) -> None:
        kind = obj.get('type')
        if kind is None:
            if obj.get('is_error'):
                self.result_is_error = True
                self.emit(kind='stderr', title='Claude Code 返回错误', text=str(obj.get('result', '')),
                          status='error', raw=obj)
                return
            payload = obj.get('structured_output')
            if payload is None and isinstance(obj.get('result'), str):
                try:
                    payload = json.loads(obj['result'])
                except ValueError:
                    payload = None
            if isinstance(payload, dict):
                self.structured_result = payload
            return

        if kind == 'system':
            subtype = str(obj.get('subtype') or 'system')
            if isinstance(obj.get('model'), str):
                self.model = obj['model']
            if isinstance(obj.get('session_id'), str):
                self.session_id = obj['session_id']
            info = {k: obj[k] for k in ('subtype', 'model', 'session_id', 'permissionMode',
                                        'tools', 'claude_code_version') if k in obj}
            title = 'Claude Code 会话启动' if subtype == 'init' else f'系统事件 · {subtype}'
            self.emit(kind='session', title=title, data=info, status='done', raw=obj)
            return

        if kind == 'stream_event':
            inner = obj.get('event')
            if not isinstance(inner, dict):
                return
            ev_type = inner.get('type')
            if ev_type == 'message_start':
                msg = inner.get('message') or {}
                msg_id = msg.get('id') if isinstance(msg, dict) else None
                if isinstance(msg_id, str) and msg_id:
                    self._claude_msg_id = msg_id
                else:
                    self._claude_msg_seq += 1
                    self._claude_msg_id = f'msg-{self._claude_msg_seq}'
                if isinstance(msg, dict) and isinstance(msg.get('model'), str):
                    self.model = msg['model']
                return
            msg_id = self._claude_msg_id or f'msg-{self._claude_msg_seq}'
            if ev_type == 'content_block_start':
                idx = int(inner.get('index', 0))
                block = inner.get('content_block') or {}
                btype = block.get('type')
                item_id = f'{msg_id}-b{idx}'
                if btype == 'thinking':
                    self._claude_block_kinds[(msg_id, idx)] = ('thinking', '思考过程')
                    self.emit(kind='thinking', title='思考过程', text=str(block.get('thinking') or ''),
                              status='running', delta=True, item_id=item_id)
                elif btype == 'text':
                    self._claude_block_kinds[(msg_id, idx)] = ('text', '模型输出')
                    self.emit(kind='text', title='模型输出', text=str(block.get('text') or ''),
                              status='running', delta=True, item_id=item_id)
                elif btype == 'tool_use':
                    name = str(block.get('name') or 'tool')
                    title = f'工具调用 · {name}'
                    self._claude_block_kinds[(msg_id, idx)] = ('tool_use', title)
                    self.emit(kind='tool_use', title=title, status='running', item_id=item_id,
                              data={'id': block.get('id'), 'name': name, 'input': block.get('input') or {}})
                return
            if ev_type == 'content_block_delta':
                idx = int(inner.get('index', 0))
                delta = inner.get('delta') or {}
                dtype = delta.get('type')
                item_id = f'{msg_id}-b{idx}'
                if dtype == 'thinking_delta' and isinstance(delta.get('thinking'), str):
                    self.emit(kind='thinking', title='思考过程', text=delta['thinking'],
                              status='running', delta=True, item_id=item_id)
                elif dtype == 'text_delta' and isinstance(delta.get('text'), str):
                    self.emit(kind='text', title='模型输出', text=delta['text'],
                              status='running', delta=True, item_id=item_id)
                elif dtype == 'input_json_delta' and isinstance(delta.get('partial_json'), str):
                    _, title = self._claude_block_kinds.get((msg_id, idx), ('tool_use', '工具调用'))
                    self.emit(kind='tool_use', title=title, text=delta['partial_json'],
                              status='running', delta=True, item_id=item_id)
                return
            if ev_type == 'content_block_stop':
                return
            return

        if kind == 'assistant':
            msg = obj.get('message') or {}
            if not isinstance(msg, dict):
                return
            if isinstance(msg.get('model'), str):
                self.model = msg['model']
            msg_id = msg.get('id') if isinstance(msg.get('id'), str) else (self._claude_msg_id or f'msg-{self._claude_msg_seq}')
            blocks = msg.get('content') or []
            if isinstance(blocks, list):
                for idx, block in enumerate(blocks):
                    if not isinstance(block, dict):
                        continue
                    btype = block.get('type')
                    item_id = f'{msg_id}-b{idx}'
                    if btype == 'thinking':
                        self.emit(kind='thinking', title='思考过程', text=str(block.get('thinking') or ''),
                                  status='done', replace=True, item_id=item_id, raw=block)
                    elif btype == 'text':
                        self.emit(kind='text', title='模型输出', text=str(block.get('text') or ''),
                                  status='done', replace=True, item_id=item_id, raw=block)
                    elif btype == 'tool_use':
                        name = str(block.get('name') or 'tool')
                        tid = block.get('id')
                        if isinstance(tid, str) and tid:
                            self._claude_tool_names[tid] = name
                        self.emit(kind='tool_use', title=f'工具调用 · {name}', status='done',
                                  replace=True, item_id=item_id,
                                  data={'id': tid, 'name': name, 'input': block.get('input')},
                                  raw=block)
            self._claude_msg_id = None
            return

        if kind == 'user':
            msg = obj.get('message') or {}
            blocks = msg.get('content') if isinstance(msg, dict) else None
            if isinstance(blocks, list):
                for block in blocks:
                    if isinstance(block, dict) and block.get('type') == 'tool_result':
                        is_error = bool(block.get('is_error'))
                        tid = block.get('tool_use_id')
                        tname = self._claude_tool_names.get(tid) if isinstance(tid, str) else None
                        base_title = f'工具返回 · {tname}' if tname else '工具返回'
                        self.emit(kind='tool_result',
                                  title=f'{base_title}（错误）' if is_error else base_title,
                                  text=_text_from_content(block.get('content')),
                                  data={'tool_use_id': tid, 'name': tname, 'is_error': is_error},
                                  status='error' if is_error else 'done', raw=block)
            return

        if kind == 'result':
            if isinstance(obj.get('session_id'), str):
                self.session_id = obj['session_id']
            if isinstance(obj.get('usage'), dict):
                self.usage = obj['usage']
            if isinstance(obj.get('total_cost_usd'), (int, float)):
                self.cost_usd = float(obj['total_cost_usd'])
            is_error = bool(obj.get('is_error'))
            if is_error:
                self.result_is_error = True
            else:
                payload = obj.get('structured_output')
                if payload is None and isinstance(obj.get('result'), str):
                    try:
                        payload = json.loads(obj['result'])
                    except ValueError:
                        payload = None
                if isinstance(payload, dict):
                    self.structured_result = payload
            meta = {k: obj[k] for k in ('subtype', 'duration_ms', 'num_turns', 'total_cost_usd',
                                        'usage', 'session_id') if k in obj}
            self.emit(kind='usage', title='执行失败' if is_error else '执行完成',
                      text=str(obj.get('result', '')) if is_error else '',
                      data=meta, status='error' if is_error else 'done', raw=obj)
            return

        self.emit(kind='raw', title=f'Claude 事件 · {kind}', data=obj, status='done', raw=obj)

    def _handle_codex(self, obj: dict[str, Any]) -> None:
        kind = str(obj.get('type') or '')
        if kind == 'thread.started':
            if isinstance(obj.get('thread_id'), str):
                self.session_id = obj['thread_id']
            info: dict[str, Any] = {'thread_id': obj.get('thread_id')}
            if self.model:
                info['model'] = self.model
            self.emit(kind='session', title='Codex 会话启动',
                      data=info, status='done', raw=obj)
            return
        if kind == 'turn.started':
            self.emit(kind='session', title='开始本轮推理', status='running', raw=obj)
            return
        if kind in ('item.started', 'item.updated', 'item.completed'):
            item = obj.get('item')
            if not isinstance(item, dict):
                return
            item_id = str(item.get('id') or '') or None
            itype = str(item.get('type') or '')
            status = 'done' if kind == 'item.completed' else 'running'
            if itype == 'reasoning':
                self.emit(kind='thinking', title='推理过程', text=str(item.get('text') or ''),
                          status=status, replace=True, item_id=item_id, raw=obj)
            elif itype == 'agent_message':
                self.emit(kind='text', title='模型输出', text=str(item.get('text') or ''),
                          status=status, replace=True, item_id=item_id, raw=obj)
            elif itype == 'command_execution':
                exit_code = item.get('exit_code')
                failed = status == 'done' and exit_code not in (None, 0)
                self.emit(kind='tool_use', title='命令执行',
                          text=str(item.get('aggregated_output') or ''),
                          data={'tool': 'command_execution', 'command': item.get('command'),
                                'exit_code': exit_code, 'status': item.get('status')},
                          status='error' if failed else status, replace=True, item_id=item_id, raw=obj)
            elif itype == 'mcp_tool_call':
                server = item.get('server') or 'mcp'
                tool = item.get('tool') or 'tool'
                failed = bool(item.get('error'))
                self.emit(kind='tool_use', title=f'工具调用 · {server}/{tool}',
                          data={'server': server, 'tool': tool, 'arguments': item.get('arguments'),
                                'result': item.get('result'), 'error': item.get('error')},
                          status='error' if failed else status, replace=True, item_id=item_id, raw=obj)
            elif itype == 'file_change':
                self.emit(kind='tool_use', title='文件变更',
                          data={'tool': 'file_change', 'changes': item.get('changes') or [],
                                'status': item.get('status')},
                          status=status, replace=True, item_id=item_id, raw=obj)
            elif itype == 'web_search':
                self.emit(kind='tool_use', title='网页检索',
                          data={'tool': 'web_search', 'query': item.get('query') or ''},
                          status=status, replace=True, item_id=item_id, raw=obj)
            elif itype == 'todo_list':
                self.emit(kind='session', title='任务清单',
                          data={'items': item.get('items') or []},
                          status=status, replace=True, item_id=item_id, raw=obj)
            elif itype == 'error':
                self.emit(kind='stderr', title='Agent 错误', text=str(item.get('message') or ''),
                          status='error', replace=True, item_id=item_id, raw=obj)
            else:
                self.emit(kind='raw', title=f'Codex 项 · {itype or "unknown"}',
                          data=item, status=status, replace=True, item_id=item_id, raw=obj)
            return
        if kind == 'turn.completed':
            if isinstance(obj.get('usage'), dict):
                self.usage = obj['usage']
            self.emit(kind='usage', title='执行完成', data={'usage': obj.get('usage')},
                      status='done', raw=obj)
            return
        if kind in ('turn.failed', 'error'):
            err = obj.get('error')
            msg = err.get('message') if isinstance(err, dict) else (obj.get('message') or str(err or ''))
            self.emit(kind='stderr', title='Codex 错误', text=str(msg), status='error', raw=obj)
            return
        self.emit(kind='raw', title=f'Codex 事件 · {kind or "unknown"}', data=obj, status='done', raw=obj)


def _invoke_stream(args: list[str], prompt: str, work: Path, provider: Harness,
                   tracker: _StreamTracker, cancel_event: threading.Event | None = None,
                   *, timeout: float = _TIMEOUT_SECONDS,
                   max_stream_bytes: int = _MAX_STREAM_BYTES,
                   on_tick: Callable[[], None] | None = None) -> None:
    events_q: queue.Queue[tuple[str, bytes | None]] = queue.Queue()
    diagnostic = bytearray()
    total_bytes = 0

    def pump(pipe: Any, channel: str) -> None:
        try:
            while True:
                line = pipe.readline()
                if not line:
                    break
                events_q.put((channel, line))
        finally:
            events_q.put((channel, None))

    with subprocess.Popen(args, env=_environment(), cwd=work, stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          start_new_session=os.name == 'posix') as process:
        assert process.stdin is not None and process.stdout is not None and process.stderr is not None
        try:
            process.stdin.write(prompt.encode('utf-8'))
            process.stdin.close()
        except BrokenPipeError:
            pass

        t_out = threading.Thread(target=pump, args=(process.stdout, 'stdout'), daemon=True)
        t_err = threading.Thread(target=pump, args=(process.stderr, 'stderr'), daemon=True)
        t_out.start()
        t_err.start()

        deadline = time.monotonic() + timeout
        closed = 0
        while closed < 2:
            if on_tick:
                on_tick()
            if cancel_event and cancel_event.is_set():
                _kill_process(process)
                process.wait(timeout=3)
                raise HarnessStreamError('已取消本次模型调用。', tracker.summary())
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                _kill_process(process)
                process.wait(timeout=3)
                limit_min = int(timeout // 60)
                msg = f'执行超过 {limit_min} 分钟，已停止。'
                tracker.emit(kind='stderr', title='执行超时', text=msg, status='error')
                raise HarnessStreamError(f'{msg}请缩短要求或改用本地编排。', tracker.summary())
            try:
                channel, line = events_q.get(timeout=min(0.2, remaining))
            except queue.Empty:
                continue
            if line is None:
                closed += 1
                continue
            total_bytes += len(line)
            if len(diagnostic) < 16384:
                diagnostic.extend(line[:16384 - len(diagnostic)])
            if total_bytes > max_stream_bytes:
                _kill_process(process)
                process.wait(timeout=3)
                raise HarnessStreamError('模型流式输出超过上限，已停止。', tracker.summary())
            text = line.decode('utf-8', errors='replace')
            if channel == 'stdout':
                tracker.handle_stdout_line(text)
            else:
                stripped = text.strip()
                if stripped:
                    tracker.emit(kind='stderr', title='CLI 诊断输出', text=stripped, status='done')

        t_out.join(timeout=1)
        t_err.join(timeout=1)
        process.wait(timeout=5)
        if process.returncode:
            err = _error_for_exit(provider, bytes(diagnostic))
            raise HarnessStreamError(str(err), tracker.summary())


def stream(
    provider: Harness,
    prompt: str,
    schema: dict[str, Any],
    *,
    model: str | None = None,
    mode: AgentMode = 'sandbox',
    workspace: Path | None = None,
    session_id: str | None = None,
    on_event: Callable[[dict[str, Any]], None] | None = None,
    cancel_event: threading.Event | None = None,
    timeout: float | None = None,
    on_tick: Callable[[], None] | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Run the local CLI with structured streaming events and return (result, trace)."""
    exe = _binary(provider)
    chosen_model = normalize_model(model)
    chosen_mode = normalize_mode(mode)
    chosen_session = normalize_session_id(session_id)
    if chosen_mode == 'sandbox' and chosen_session:
        raise ServiceError('只读沙箱模式不支持续接原生会话，请切换至工作区模式。')
    spec = json.dumps(schema, ensure_ascii=False, separators=(',', ':'))
    if timeout is None:
        timeout = _TIMEOUT_SECONDS if chosen_mode == 'sandbox' else _WORKSPACE_TIMEOUT_SECONDS
    max_bytes = _MAX_STREAM_BYTES if chosen_mode == 'sandbox' else _MAX_WORKSPACE_STREAM_BYTES
    tracker: _StreamTracker | None = None
    try:
        with tempfile.TemporaryDirectory(prefix='studio-brief-') as tmp:
            tmp_dir = Path(tmp)
            work = _resolve_workspace(chosen_mode, workspace, tmp_dir)
            schema_file = tmp_dir / 'schema.json'
            reply_file = tmp_dir / 'reply.json'
            if provider == 'codex':
                schema_file.write_text(spec, encoding='utf-8')
            schema_arg = 'schema.json' if chosen_mode == 'sandbox' else str(schema_file)
            reply_arg = 'reply.json' if chosen_mode == 'sandbox' else str(reply_file)
            args = _build_cli_args(
                provider, exe, streaming=True, spec=spec,
                schema_arg=schema_arg, reply_arg=reply_arg,
                model=chosen_model, mode=chosen_mode, session_id=chosen_session,
            )
            workspace_label = work.name if chosen_mode != 'sandbox' else None
            tracker = _StreamTracker(
                provider, _command_preview(provider, args), prompt, schema, on_event,
                model=chosen_model, mode=chosen_mode,
                workspace_label=workspace_label, resumed_session_id=chosen_session,
            )
            _invoke_stream(
                args, prompt, work, provider, tracker,
                cancel_event=cancel_event, timeout=timeout, max_stream_bytes=max_bytes, on_tick=on_tick,
            )
            if provider == 'claude':
                if tracker.result_is_error or not isinstance(tracker.structured_result, dict):
                    raise ValueError
                result = tracker.structured_result
            else:
                if reply_file.is_symlink() or not reply_file.is_file() or reply_file.stat().st_size > _MAX_RESPONSE:
                    raise ValueError
                result = json.loads(reply_file.read_bytes())
                if not isinstance(result, dict):
                    raise ValueError
            tracker.emit(kind='output', title='结构化输出', data=result, status='done')
            return result, tracker.summary(result)
    except HarnessStreamError:
        raise
    except ServiceError:
        raise
    except (KeyError, TypeError, ValueError, RecursionError):
        raise HarnessStreamError('模型没有返回合规的分镜，请重新描述需求。', tracker.summary() if tracker else None) from None
    except OSError:
        raise HarnessStreamError(f'无法运行 {_NAMES[provider]}，请检查安装与系统权限。', tracker.summary() if tracker else None) from None
