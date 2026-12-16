"""Stdio MCP server for the same local Studio the web workbench uses.

No third-party MCP package: JSON-RPC 2.0 over stdin/stdout, one message per line.
"""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from quzhou_ip.config_loader import PROJECT_ROOT
from quzhou_ip.studio_ai import ServiceError
from quzhou_ip.studio_chat import ChatRequest
from quzhou_ip.server.jobs import StudioJobManager
from quzhou_ip.server.store import (
    build_overview_payload,
    list_campaigns_summary,
    load_campaign_detail,
)

PROTOCOL = '2025-03-26'


def _public_url(path: str) -> str:
    base = os.getenv('QUZHOU_STUDIO_URL', 'http://127.0.0.1:8765').rstrip('/')
    return f'{base}{path}' if path.startswith('/') else path


def _link_media(value: Any) -> Any:
    if isinstance(value, dict):
        return {key: _link_media(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_link_media(item) for item in value]
    if isinstance(value, str) and value.startswith('/files/'):
        return _public_url(value)
    return value


def _text(payload: Any) -> dict[str, Any]:
    return {'content': [{'type': 'text', 'text': json.dumps(payload, ensure_ascii=False, indent=2)}]}


def _error_result(message: str) -> dict[str, Any]:
    return {'isError': True, **_text({'error': message})}


def _wait(manager: StudioJobManager, job: dict[str, Any], timeout: float) -> dict[str, Any]:
    deadline = time.monotonic() + timeout
    current = job
    while current.get('status') == 'running' and time.monotonic() < deadline:
        time.sleep(0.2)
        current = manager.get_job(current['job_id']) or current
    if current.get('status') == 'running':
        return {**current, 'note': f'{current.get("note", "")}\n仍在渲染。用 studio_job 继续查看。'.strip()}
    return current


def tools(root: Path) -> list[dict[str, Any]]:
    platforms = ['douyin', 'xiaohongshu', 'shipinhao', 'bilibili', 'wechat_mp', 'weibo']
    video_platforms = platforms[:-2] + ['weibo']
    return [
        {
            'name': 'studio_overview',
            'description': '查看网页工作台总览：小礼人设、动作与实景素材、选题、本机能力和最近作品。',
            'inputSchema': {'type': 'object', 'properties': {}, 'additionalProperties': False},
        },
        {
            'name': 'studio_plan_copy',
            'description': '按网页「策划出片」生成六端文案底稿，不渲染视频、不发布。',
            'inputSchema': {
                'type': 'object',
                'properties': {
                    'brief': {'type': 'string', 'maxLength': 1000},
                    'topic_id': {'type': 'string', 'maxLength': 100},
                    'platforms': {'type': 'array', 'items': {'type': 'string', 'enum': platforms}, 'maxItems': 6},
                },
                'additionalProperties': False,
            },
        },
        {
            'name': 'studio_storyboard',
            'description': '按网页「单片精剪」的本地编排，把一句话或「逐字：」原稿排成可改的 1–8 镜拍摄稿。',
            'inputSchema': {
                'type': 'object',
                'required': ['message'],
                'properties': {
                    'message': {'type': 'string', 'minLength': 1, 'maxLength': 1000},
                    'platform': {'type': 'string', 'enum': video_platforms, 'default': 'douyin'},
                    'skill': {'type': 'string', 'enum': ['auto', 'storyboard', 'strategy', 'social', 'experiment'], 'default': 'storyboard'},
                    'draft': {'type': 'object'},
                },
                'additionalProperties': False,
            },
        },
        {
            'name': 'studio_render',
            'description': '把已确认的拍摄稿交给网页工作台同一条本机渲染队列，生成有声预览。默认只等排队，不在对话里阻塞。',
            'inputSchema': {
                'type': 'object',
                'required': ['title', 'platform', 'shots'],
                'properties': {
                    'title': {'type': 'string', 'minLength': 1, 'maxLength': 30},
                    'platform': {'type': 'string', 'enum': video_platforms},
                    'platforms': {'type': 'array', 'items': {'type': 'string', 'enum': video_platforms}, 'minItems': 1, 'maxItems': 5},
                    'shots': {
                        'type': 'array',
                        'minItems': 1,
                        'maxItems': 8,
                        'items': {
                            'type': 'object',
                            'required': ['text', 'action', 'scene'],
                            'properties': {
                                'text': {'type': 'string'},
                                'action': {'type': 'string'},
                                'scene': {'type': 'string'},
                            },
                            'additionalProperties': False,
                        },
                    },
                    'engine': {'type': 'string', 'enum': ['local_preview', 'wav2lip'], 'default': 'local_preview'},
                    'confirmed': {'type': 'boolean', 'default': False},
                    'wait_seconds': {'type': 'number', 'minimum': 0, 'maximum': 30, 'default': 0},
                },
                'additionalProperties': False,
            },
        },
        {
            'name': 'studio_campaigns',
            'description': '列出网页工作台「我的作品」中的批次。',
            'inputSchema': {'type': 'object', 'properties': {'limit': {'type': 'integer', 'minimum': 1, 'maximum': 20, 'default': 8}}, 'additionalProperties': False},
        },
        {
            'name': 'studio_campaign',
            'description': '打开一个作品批次，返回六端文案和可在浏览器打开的成片、封面链接。',
            'inputSchema': {'type': 'object', 'required': ['campaign_id'], 'properties': {'campaign_id': {'type': 'string'}}, 'additionalProperties': False},
        },
        {
            'name': 'studio_job',
            'description': '查看网页工作台里一个生成、渲染或分镜任务的进度。',
            'inputSchema': {'type': 'object', 'required': ['job_id'], 'properties': {'job_id': {'type': 'string'}}, 'additionalProperties': False},
        },
    ]


def call_tool(name: str, arguments: dict[str, Any], root: Path, manager: StudioJobManager) -> dict[str, Any]:
    try:
        if name == 'studio_overview':
            data = build_overview_payload(root)
            data.pop('campaigns', None)
            return _text(_link_media(data))
        if name == 'studio_plan_copy':
            from quzhou_ip.studio_draft import plan

            brief = str(arguments.get('brief') or '').strip()
            topic_id = str(arguments.get('topic_id') or '').strip()
            if bool(brief) == bool(topic_id):
                raise ServiceError('brief 和 topic_id 只能填一个。')
            payload = {'draft': {'custom_brief': brief} if brief else {'topic_id': topic_id}, 'instruction': '', 'ai': {'copy_provider': 'template'}}
            if arguments.get('platforms'):
                payload['targets'] = arguments['platforms']
            return _text(plan(payload, root))
        if name == 'studio_storyboard':
            from quzhou_ip import studio_chat

            request = ChatRequest.model_validate({
                'provider': 'local',
                'platform': arguments.get('platform', 'douyin'),
                'skill': arguments.get('skill', 'storyboard'),
                'message': arguments['message'],
                'draft': arguments.get('draft'),
            })
            return _text(studio_chat.plan(request, root))
        if name == 'studio_render':
            from quzhou_ip import studio_chat

            if arguments.get('confirmed') is not True:
                raise ServiceError('渲染会占用本机并写入作品。请先向用户确认，再把 confirmed 设为 true。')
            draft = {'title': arguments['title'], 'shots': arguments['shots']}
            engine = arguments.get('engine', 'local_preview')
            if arguments.get('platforms'):
                request = studio_chat.BatchRenderRequest.model_validate({'draft': draft, 'platforms': arguments['platforms'], 'engine': engine})
            else:
                request = studio_chat.RenderRequest.model_validate({'draft': draft, 'platform': arguments['platform'], 'engine': engine})
            job = manager.start_chat_render(request)
            return _text(_link_media(_wait(manager, job, float(arguments.get('wait_seconds') or 0))))
        if name == 'studio_campaigns':
            return _text(list_campaigns_summary(root)[: int(arguments.get('limit') or 8)])
        if name == 'studio_campaign':
            detail = load_campaign_detail(str(arguments.get('campaign_id', '')), root)
            if detail is None:
                raise ServiceError('没有找到这个作品。')
            detail['workbench_url'] = _public_url('/')
            return _text(_link_media(detail))
        if name == 'studio_job':
            job = manager.get_job(str(arguments.get('job_id', '')))
            if job is None:
                raise ServiceError('没有找到这个任务。MCP 重启后，进程内任务记录会清空。')
            return _text(_link_media(job))
        return _error_result(f'没有这个工具：{name}')
    except (ServiceError, ValidationError, KeyError, TypeError, ValueError) as exc:
        return _error_result(str(exc) or '请求格式无效。')


def handle(message: dict[str, Any], root: Path, manager: StudioJobManager) -> dict[str, Any] | None:
    method = message.get('method')
    request_id = message.get('id')
    if method == 'notifications/initialized' or request_id is None:
        return None
    if method == 'initialize':
        result = {'protocolVersion': PROTOCOL, 'capabilities': {'tools': {'listChanged': False}}, 'serverInfo': {'name': 'quyouli-studio', 'version': '0.1.0'}}
    elif method == 'tools/list':
        result = {'tools': tools(root)}
    elif method == 'tools/call':
        params = message.get('params') if isinstance(message.get('params'), dict) else {}
        result = call_tool(str(params.get('name', '')), params.get('arguments') if isinstance(params.get('arguments'), dict) else {}, root, manager)
    elif method == 'ping':
        result = {}
    else:
        return {'jsonrpc': '2.0', 'id': request_id, 'error': {'code': -32601, 'message': f'不支持的方法：{method}'}}
    return {'jsonrpc': '2.0', 'id': request_id, 'result': result}


def serve(root: Path = PROJECT_ROOT) -> int:
    manager = StudioJobManager(root)
    for line in sys.stdin:
        if not line.strip():
            continue
        try:
            message = json.loads(line)
        except json.JSONDecodeError:
            response = {'jsonrpc': '2.0', 'id': None, 'error': {'code': -32700, 'message': '无效的 JSON。'}}
        else:
            response = handle(message, root, manager) if isinstance(message, dict) else {
                'jsonrpc': '2.0', 'id': None, 'error': {'code': -32600, 'message': '无效的请求。'},
            }
        if response is not None:
            sys.stdout.write(json.dumps(response, ensure_ascii=False) + '\n')
            sys.stdout.flush()
    return 0


if __name__ == '__main__':
    raise SystemExit(serve())
