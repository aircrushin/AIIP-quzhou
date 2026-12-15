import json
import subprocess
import sys

from quzhou_ip.config_loader import PROJECT_ROOT
from quzhou_ip.studio_mcp import StudioJobManager, call_tool, handle, tools
from quzhou_ip.studio_server import StudioJobManager as ServerJobs


def _request(method: str, request_id: int, params: dict | None = None) -> dict:
    message = {'jsonrpc': '2.0', 'id': request_id, 'method': method}
    if params is not None:
        message['params'] = params
    return message


def test_mcp_initialize_and_tool_list():
    manager = StudioJobManager(PROJECT_ROOT)
    started = handle(_request('initialize', 1, {'protocolVersion': '2025-03-26'}), PROJECT_ROOT, manager)
    assert started['result']['serverInfo']['name'] == 'quyouli-studio'
    listed = handle(_request('tools/list', 2), PROJECT_ROOT, manager)
    names = {item['name'] for item in listed['result']['tools']}
    assert {
        'studio_overview', 'studio_plan_copy', 'studio_storyboard',
        'studio_render', 'studio_campaigns', 'studio_campaign', 'studio_job',
    } <= names
    assert handle({'jsonrpc': '2.0', 'method': 'notifications/initialized'}, PROJECT_ROOT, manager) is None


def test_storyboard_matches_web_workbench_and_render_requires_confirmation():
    manager = StudioJobManager(PROJECT_ROOT)
    result = call_tool('studio_storyboard', {'message': '带我看看水亭门', 'platform': 'douyin'}, PROJECT_ROOT, manager)
    payload = json.loads(result['content'][0]['text'])
    assert payload['draft']['shots']
    assert {shot['scene'] for shot in payload['draft']['shots']}

    blocked = call_tool('studio_render', {
        'title': payload['draft']['title'], 'platform': 'douyin', 'shots': payload['draft']['shots'],
    }, PROJECT_ROOT, manager)
    assert blocked['isError'] is True
    assert 'confirmed' in blocked['content'][0]['text']


def test_stdio_server_round_trip():
    proc = subprocess.run(
        [sys.executable, '-m', 'quzhou_ip.studio_mcp'],
        input=json.dumps(_request('tools/list', 7)) + '\n',
        text=True, capture_output=True, cwd=PROJECT_ROOT, timeout=20,
        env={**dict(**{k: v for k, v in __import__('os').environ.items()}), 'PYTHONPATH': str(PROJECT_ROOT / 'src')},
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    response = json.loads(proc.stdout.splitlines()[0])
    assert response['id'] == 7
    assert any(item['name'] == 'studio_plan_copy' for item in response['result']['tools'])


def test_job_manager_is_web_workbench_queue():
    assert StudioJobManager is ServerJobs
    assert [item['name'] for item in tools(PROJECT_ROOT)].count('studio_render') == 1
