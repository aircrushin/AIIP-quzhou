"""Offline tests for the direct-local planner, both CLI protocols, and reviewed render jobs."""
from datetime import datetime
import json
import os
from pathlib import Path
import re
import subprocess
import threading
import time
from types import SimpleNamespace

import httpx
import pytest
from pydantic import ValidationError

from quzhou_ip import chat_render, local_harness, studio_chat
from quzhou_ip.config_loader import PROJECT_ROOT
from quzhou_ip.studio_ai import ServiceError
from quzhou_ip.studio_chat import ChatRequest, Draft, RenderRequest
from quzhou_ip.studio_server import create_studio_server


@pytest.fixture(autouse=True)
def no_installed_cli(monkeypatch):
    """Only test-specific, offline executable fixtures may be launched by this module."""
    def unexpected_cli(provider):
        raise AssertionError(f'Unexpected installed CLI invocation: {provider}')
    monkeypatch.setattr(local_harness, '_binary', unexpected_cli)


def local(message, draft=None):
    return studio_chat.plan(ChatRequest(provider='local', platform='douyin', message=message, draft=draft), PROJECT_ROOT)


def test_offline_draft_edits_do_not_mutate_original(monkeypatch):
    monkeypatch.setattr(local_harness, 'ask', lambda *_: pytest.fail('local must not use a model'))
    draft = local('夜游水亭门，吃烤饼')['draft']
    assert 'quzhou_kaobing' in {s['scene'] for s in draft['shots']}
    edited = local('第二镜改成：这盏灯真好看。', draft)['draft']
    assert edited['shots'][1]['text'] == '这盏灯真好看。'
    assert draft['shots'][1]['text'] != edited['shots'][1]['text']
    assert edited['shots'][2:] == draft['shots'][2:]
    added = local('加一镜江郎山', edited)['draft']
    assert added['shots'][-2]['scene'] == 'jianglang_mountain'
    added_new = local('加一镜钱江源', edited)['draft']
    assert added_new['shots'][-2]['scene'] == 'qianjiangyuan_park'
    all_scenes = studio_chat.library(PROJECT_ROOT)['scenes']
    scene_names = [studio_chat._PUBLIC_NAMES[s['id']] for s in all_scenes]
    assert len(scene_names) == len(set(scene_names)) >= 24
    assert all(s['id'] in studio_chat._LINES for s in all_scenes)
    assert local('删除第一镜', added)['draft']['shots'] == added['shots'][1:]
    assert local('第八镜改成：你好', draft)['draft'] is None
    assert local('看不懂的要求', draft)['draft'] is None
    assert local('再短一点', draft)['draft'] != draft
    assert local('请问现在几点？')['draft'] is None


def test_verbatim_and_limits():
    text = '小礼带你游衢州。江郎山的三爿石，你见过吗？' * 3
    d = local('逐字：' + text)['draft']
    assert ''.join(s['text'] for s in d['shots']) == text
    for bad in ('', ' ', '！', 'a' * 61, '[[rate 1]] text', 'two\nlines'):
        with pytest.raises(ValidationError):
            Draft(title='夜游', shots=[dict(text=bad, scene='a', action='b')])
    with pytest.raises(ValidationError):
        Draft(title='夜游', shots=d['shots'] * 9)
    with pytest.raises(ValidationError):
        ChatRequest(provider='shell', message='hi', platform='douyin')
    with pytest.raises(ValidationError):
        ChatRequest(provider='local', message='hi', platform='douyin', history=['x'] * 6)
    with pytest.raises(ValidationError):
        RenderRequest(platform='douyin', engine='minimax', draft=d)
    with pytest.raises(ValidationError):
        RenderRequest(platform='douyin', engine='local_preview', draft=d, ai={})


def test_planner_sees_latest_edit_only_and_validates(monkeypatch):
    d = local('逐字：这是我手动改的台词。小礼带你逛水亭门。')['draft']
    req = ChatRequest(provider='codex', message='再改一次', platform='douyin', draft=d,
                      history=[{'message': '之前的要求', 'reply': '先拍水亭门吗？'}])
    def respond(provider, prompt, schema):
        assert provider == 'codex'
        assert all(s in prompt for s in ('手动改', '之前的要求', '再改一次', '先拍水亭门吗？', '[昵称]'))
        assert all(s not in prompt + json.dumps(schema) for s in (
            '/files/', str(PROJECT_ROOT), 'shuitingmen_gate', 'action_explain', '小礼', '衢有礼', '棋子簪'))
        assert not schema['additionalProperties']
        assert '水亭门' in schema['properties']['shots']['items']['properties']['scene']['enum']
        context = json.loads(prompt.split('\n', 1)[1])
        return dict(reply='已改', **context['当前草稿'])
    def planned():
        fingerprint = studio_chat.preview(req, PROJECT_ROOT)['fingerprint']
        return studio_chat.plan(req, PROJECT_ROOT, reviewed=fingerprint)

    monkeypatch.setattr(local_harness, 'ask', respond)
    assert planned()['draft'] == d
    monkeypatch.setattr(local_harness, 'ask', lambda *_: dict(reply='需要多长？', title='', shots=[]))
    assert planned()['draft'] is None
    monkeypatch.setattr(local_harness, 'ask', lambda *_: dict(reply='a', title='b', shots=[], command='anything'))
    with pytest.raises(ServiceError, match='格式'):
        planned()
    monkeypatch.setattr(local_harness, 'ask', lambda *_: dict(reply='a', title='b', shots=[dict(text='话', scene='outside', action='action_idle')]))
    with pytest.raises(ServiceError, match='不可用'):
        planned()


@pytest.mark.parametrize('name', ['claude', 'codex'])
def test_real_subprocess_contract_with_offline_fixture(tmp_path, monkeypatch, name):
    # Executable fixtures check actual stdin / argv separation, env filtering, clean cwd and decoding.
    binary = tmp_path / name
    binary.write_text('''#!/usr/bin/env python3
import json, os, sys
from pathlib import Path
args = sys.argv[1:]
assert not any(k in os.environ for k in ('QUZHOU_STUDIO_TOKEN', 'OPENAI_API_KEY', 'ANTHROPIC_API_KEY'))
assert not Path('src').exists()
if 'status' in args:
    print(json.dumps({'loggedIn': True, 'email': 'private'}))
    exit(0)
assert sys.stdin.read() == '代词 --test' and '--test' not in args
result = {'reply':'好','title':'','shots':[]}
if '-p' in args:
    assert args[args.index('--tools') + 1] == '' and '--safe-mode' in args
    assert '--strict-mcp-config' in args and '--no-session-persistence' in args
    print(json.dumps({'structured_output': result}))
else:
    assert args[0] == 'exec' and args[-1] == '-' and '--ephemeral' in args
    assert 'read-only' in args and '--ignore-user-config' in args and 'shell_tool' in args
    assert json.loads(Path(args[args.index('--output-schema')+1]).read_text()) == {'type':'object'}
    Path(args[args.index('--output-last-message')+1]).write_text(json.dumps(result))
    print('do not parse event logs')
''')
    binary.chmod(0o700)
    for key in ('QUZHOU_STUDIO_TOKEN', 'OPENAI_API_KEY', 'ANTHROPIC_API_KEY'):
        monkeypatch.setenv(key, 'fixture-value')
    monkeypatch.setattr(local_harness, '_binary', lambda _: str(binary))
    assert local_harness.status(name) == 'ready'
    assert local_harness.ask(name, '代词 --test', {'type': 'object'})['reply'] == '好'


def test_cli_error_redaction(monkeypatch):
    monkeypatch.setattr(local_harness, '_binary', lambda _: 'claude')
    monkeypatch.setattr(local_harness, '_invoke', lambda *_: b'{"is_error":true,"result":"private example"}')
    with pytest.raises(ServiceError, match='合规') as exc:
        local_harness.ask('claude', 'msg', {})
    assert 'private' not in str(exc.value)


@pytest.mark.parametrize('timeout, minutes', [(120, 2), (300, 5)])
def test_cli_timeout(monkeypatch, tmp_path, timeout, minutes):
    class Stuck:
        pid = 1
        killed = False
        def __enter__(self): return self
        def __exit__(self, *_): pass
        def communicate(self, *a, **kw):
            if not self.killed:
                assert kw['timeout'] == timeout
                raise subprocess.TimeoutExpired('fixture', timeout)
            return b'', b''
        def kill(self): self.killed = True
    stuck = Stuck()
    monkeypatch.setattr(subprocess, 'Popen', lambda *a, **kw: stuck)
    monkeypatch.setattr(local_harness.os, 'killpg', lambda *_: stuck.kill(), raising=False)
    with pytest.raises(ServiceError, match=f'超过 {minutes} 分钟'):
        local_harness._invoke(['fixture'], 'message', tmp_path, 'claude', timeout=timeout)
    assert stuck.killed


def test_shot_timing_and_manual_choices(tmp_path):
    d = local('逐字：看水亭门。\n夜色真美。')['draft']
    d['shots'][1].update(action='action_idle', scene='quzhou_kaobing')
    req = RenderRequest(platform='douyin', engine='local_preview', draft=d)
    srt = tmp_path / 'voice.srt'
    srt.write_text('1\n00:00:00,000 --> 00:00:02,350\n看水亭门\n\n2\n00:00:02,350 --> 00:00:08,900\n夜色真美\n')
    actions, director = chat_render._timeline(req, [0, 2.35, 8.9], srt, PROJECT_ROOT)
    assert [b.action_id for b in actions.beats] == ['action_explain', 'action_idle']
    assert actions.beats[1].start_sec == 2.35
    assert director.broll_inserts[1].item_id == 'quzhou_kaobing'
    assert [s.end_sec for s in director.broll_inserts] == [2.35, 8.9]


@pytest.fixture
def server(monkeypatch, tmp_path):
    monkeypatch.setenv('QUZHOU_STUDIO_TOKEN', 'fixture')
    monkeypatch.setenv('QUZHOU_LOCAL_CHAT', '1')
    monkeypatch.setenv('QUZHOU_HARNESS_HISTORY_DIR', str(tmp_path / 'harness_history'))
    srv = create_studio_server('127.0.0.1', 0, root=PROJECT_ROOT)
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()
    url = f'http://127.0.0.1:{srv.server_port}'
    try:
        with httpx.Client(base_url=url, trust_env=False, headers={'Origin': url, 'X-Studio-Token': 'fixture'}) as client:
            yield client
    finally:
        srv.shutdown()
        srv.server_close()
        thread.join(timeout=2)


def test_local_only_token_and_plan(server, monkeypatch):
    monkeypatch.setattr(local_harness, 'status', lambda _: 'ready')
    path = '/local/chat/plan'
    payload = {'platform': 'douyin', 'provider': 'local', 'message': '夜游水亭门'}
    for headers in ({'Origin': 'https://example.org'}, {'X-Forwarded-For': '192.0.2.1'},
                    {'CF-Ray': 'test'}, {'Host': 'example.org'}, {'Sec-Fetch-Site': 'cross-site'}):
        assert server.post(path, headers=headers, json=payload).status_code == 403
    assert server.post(path, headers={'X-Studio-Token': ''}, json=payload).status_code == 401
    assert server.post(path, content='{}').status_code == 403
    assert server.post(path, json={**payload, 'argv': []}).status_code == 400
    assert server.post(path, json={**payload, 'message': 'a' * 65537}).status_code == 400
    assert 'access-control-allow-origin' not in server.options(path).headers
    r = server.post(path, json=payload)
    assert r.status_code == 200 and r.json()['draft']['shots']
    assert 'access-control-allow-origin' not in r.headers and r.headers['cache-control'] == 'no-store'
    assert server.post('/local/chat/status', json={}).json() == {'claude':'ready', 'codex':'ready'}
    direct = server.get('/api/overview').json()['capabilities']
    forwarded = server.get('/api/overview', headers={'Forwarded': 'for=example'}).json()['capabilities']
    for feature in ('local_chat', 'chat_preview', 'chat_stream', 'chat_workspace'):
        assert direct[feature] is True
        assert forwarded[feature] is False


def test_claude_campaign_scopes_copy_and_rejects_incomplete_replies(server, monkeypatch):
    path = '/local/chat/campaign'
    payload = {'draft': {'custom_brief': '水亭门夜游，分你半块烤饼'}}
    calls = []

    def respond(provider, prompt, schema, **kwargs):
        assert kwargs['timeout'] == 300.0
        calls.append((provider, prompt, schema['required']))
        return {key: dict(title='新标题', caption_body='正文', spoken_script='小礼带你逛',
                          cover_headline='夜游', cover_subheadline='水亭门') for key in schema['required']}

    monkeypatch.setattr(local_harness, 'ask', respond)
    assert server.post(path, headers={'Forwarded': 'for=example'}, json=payload).status_code == 403
    assert server.post(path, headers={'X-Studio-Token': ''}, json=payload).status_code == 401
    assert server.post(path, json={**payload, 'targets': ['unknown']}).status_code == 400
    assert not calls
    draft = server.post(path, json=payload).json()
    assert len(draft['scripts']) == 6 and calls[0][0] == 'claude'
    draft['scripts']['douyin']['title'] = '仅保留在抖音的标题'
    edit = {'draft': draft, 'targets': ['weibo'], 'instruction': '语气再轻松一点'}
    assert server.post(path, json=edit).json()['scripts'] == draft['scripts']
    assert calls[-1][2] == ['weibo'] and edit['instruction'] in calls[-1][1]
    assert '仅保留在抖音的标题' not in calls[-1][1]
    monkeypatch.setattr(local_harness, 'ask', lambda *args, **kwargs: {})
    assert server.post(path, json=edit).status_code == 400


def test_preview_requires_the_same_input_before_planning(server, monkeypatch):
    calls = []
    monkeypatch.setattr(local_harness, 'ask', lambda *args: calls.append(args))
    draft = local('逐字：小礼带你逛水亭门。')['draft']
    payload = dict(provider='claude', platform='weibo', message='修改片名', draft=draft,
                   history=[dict(message='前一轮', reply='好')])
    path = '/local/chat/preview'
    assert server.post(path, headers={'X-Studio-Token': ''}, json=payload).status_code == 401
    assert server.post(path, headers={'Origin': 'https://example.org'}, json=payload).status_code == 403
    assert server.post(path, json={**payload, 'provider': 'local'}).status_code == 400
    response = server.post(path, json=payload)
    assert response.status_code == 200 and response.headers['cache-control'] == 'no-store'
    assert 'access-control-allow-origin' not in response.headers
    preview = response.json()
    assert preview['provider'] == 'claude' and len(preview['fingerprint']) == 64
    context = json.loads(preview['prompt'].split('\n', 1)[1])
    assert context['画幅'] == '1:1' and context['最近问答'] == payload['history']
    assert context['当前草稿']['shots'][0]['text'] == '[昵称]带你逛水亭门。'
    assert calls == []
    path = '/local/chat/plan'
    assert server.post(path, json=payload).status_code == 400
    for change in [dict(provider='codex'), dict(message='改第二镜'), dict(platform='douyin'),
                   dict(history=[]), dict(draft=None), dict(draft={**draft, 'title': '手改片名'})]:
        rejected = server.post(path, json={**payload, **change}, headers={'X-Studio-Reviewed': preview['fingerprint']})
        assert rejected.status_code == 400 and '预览' in rejected.json()['error']
    assert calls == []


@pytest.mark.parametrize(('provider', 'platform'), [('claude', 'douyin'), ('codex', 'weibo')])
def test_two_reviewed_rounds_to_render_with_offline_cli(server, monkeypatch, tmp_path, provider, platform):
    # Only this temporary executable runs. Exercise both real adapter protocols over the Studio API.
    binary = tmp_path / provider
    binary.write_text('''#!/usr/bin/env python3
import json, sys
from pathlib import Path
args = sys.argv[1:]
prompt = sys.stdin.read()
if '-p' in args:
    schema = json.loads(args[args.index('--json-schema') + 1])
else:
    schema = json.loads(Path(args[args.index('--output-schema') + 1]).read_text())
with Path(__file__).with_suffix('.jsonl').open('a') as log:
    print(json.dumps([prompt, schema]), file=log)
context = json.loads(prompt.splitlines()[-1])
if context['当前草稿'] is None:
    assert context['最近问答'] == []
    result = dict(title='巷口等你', reply='排了三镜。', shots=[
        dict(text='[昵称]在水亭门等你。', action='作揖', scene='水亭门'),
        dict(text='巷子里的灯亮了。', action='摊手讲解', scene='水亭门夜灯'),
        dict(text='刚出炉的烤饼，分你一半。', action='侧手推荐', scene='炭炉烤饼')])
else:
    assert context['最近问答'] == [dict(message='排三镜', reply='排了三镜。')]
    result = dict(reply='只改了第二镜。', **context['当前草稿'])
    result['shots'][1]['text'] = '青砖上也亮起了小灯。'
if '-p' in args:
    print(json.dumps(dict(structured_output=result)))
else:
    Path(args[args.index('--output-last-message') + 1]).write_text(json.dumps(result))
''', encoding='utf-8')
    binary.chmod(0o700)
    monkeypatch.setattr(local_harness, '_binary', lambda name: str(binary) if name == provider else None)
    log = binary.with_suffix('.jsonl')
    reviewed_inputs = []

    def round_trip(**values):
        payload = dict(provider=provider, platform=platform, **values)
        preview = server.post('/local/chat/preview', json=payload).raise_for_status().json()
        assert (len(log.read_text().splitlines()) if log.exists() else 0) == len(reviewed_inputs)
        reviewed_inputs.append([preview['prompt'], preview['schema']])
        result = server.post('/local/chat/plan', json=payload, headers={'X-Studio-Reviewed': preview['fingerprint']})
        assert result.status_code == 200, result.text
        assert [json.loads(line) for line in log.read_text().splitlines()] == reviewed_inputs
        return result.json()

    first = round_trip(message='排三镜')
    draft = first['draft']
    assert draft['shots'][0]['text'] == '小礼在水亭门等你。'
    draft['shots'][0]['text'] = '小礼在城门下等你。'
    draft['shots'][-1]['action'] = 'action_idle'
    second = round_trip(message='第二镜只改台词', draft=draft, history=[dict(message='排三镜', reply=first['reply'])])
    approved = second['draft']
    expected = [dict(s) for s in draft['shots']]
    expected[1]['text'] = '青砖上也亮起了小灯。'
    assert approved == {'title': draft['title'], 'shots': expected}
    received = []

    def capture_render(req, root, note):
        received.append(req.model_dump())
        return {'campaign_id': 'fixture', 'platform': req.platform}

    monkeypatch.setattr(chat_render, 'render', capture_render)
    payload = dict(platform=platform, engine='local_preview', draft=approved)
    response = server.post('/local/chat/render', json=payload)
    assert response.status_code == 202
    for _ in range(50):
        job = server.get('/api/jobs/' + response.json()['job_id']).json()
        if job['status'] != 'running':
            break
        time.sleep(.01)
    assert job['result']['campaign_id'] == 'fixture' and received == [payload]
    if os.environ.get('QUZHOU_TEST_CHAT_MEDIA') == '1':
        check_local_movie(RenderRequest.model_validate(received[0]), tmp_path / 'movie')
    assert len(log.read_text().splitlines()) == 2


def check_local_movie(req: RenderRequest, directory: Path):
    """Opt-in Mac smoke test. Keep media out of Studio history and use only local speech."""
    key = req.platform
    width, height, ratio = {'douyin': (1080, 1920, '9:16'), 'weibo': (1080, 1080, '1:1')}[key]
    chat_render._render_into(req, PROJECT_ROOT, directory, datetime.now(), print)
    folder = directory / 'media' / key
    movie = folder / f'{key}_final.mp4'
    script = json.loads((directory / 'campaign_pack.json').read_text())['scripts'][key]
    assert script['aspect_ratio'] == ratio and script['resolution'] == f'{width}x{height}'
    assert script['title'] == req.draft.title
    assert script['spoken_script'] == ''.join(s.text for s in req.draft.shots)
    board = json.loads((folder / 'storyboard/board.json').read_text())['shots']
    assert [{k: row[k] for k in ('text', 'action', 'scene')} for row in board] == req.draft.model_dump()['shots']
    actions = json.loads((folder / f'{key}_final_action_plan.json').read_text())['beats']
    inserts = json.loads((folder / f'{key}_final_director_plan.json').read_text())['broll_inserts']
    assert [b['action_id'] for b in actions] == [s.action for s in req.draft.shots]
    assert [b['item_id'] for b in inserts] == [s.scene for s in req.draft.shots]
    cues = chat_render.parse_srt(folder / f'{key}_voice.srt')
    for shot, beat in zip(req.draft.shots, actions):
        line = ''.join(c.text for c in cues if beat['start_sec'] <= (c.start_sec + c.end_sec) / 2 < beat['end_sec'])
        assert re.sub(r'\W', '', line) == re.sub(r'\W', '', shot.text)
    probe = subprocess.check_output(['ffprobe', '-v', 'error', '-show_streams', '-of', 'json', str(movie)], timeout=30)
    tracks = {s['codec_type']: s for s in json.loads(probe)['streams']}
    video, audio = tracks['video'], tracks['audio']
    assert (video['width'], video['height'], video['codec_name']) == (width, height, 'h264')
    assert audio['codec_name'] == 'aac'
    assert abs(float(video['duration']) - float(audio['duration'])) < .1
    assert abs(float(audio['duration']) - cues[-1].end_sec) < .1
    subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-xerror', '-i', str(movie), '-map', '0:v:0',
                    '-map', '0:a:0', '-f', 'null', '-'], check=True, timeout=120)
    print(f'{key}: {width}x{height}, {audio["duration"]}s, {len(actions)} shots matched; H.264/AAC decoded')


def test_render_uses_approved_draft_once(server, monkeypatch):
    finish = threading.Event()
    d = local('逐字：水亭门。')['draft']
    def fake_render(req, root, note):
        assert req.draft.model_dump() == d
        note('配音中')
        finish.wait(3)
        return {'campaign_id': 'fixture', 'platform': req.platform}
    monkeypatch.setattr(chat_render, 'render', fake_render)
    monkeypatch.setattr(local_harness, 'ask', lambda *_: pytest.fail('must never re-prompt'))
    payload = {'draft': d, 'platform': 'douyin', 'engine': 'local_preview'}
    path = '/local/chat/render'
    first = server.post(path, json=payload)
    assert first.status_code == 202
    assert server.post(path, json=payload).status_code == 400
    finish.set()
    for _ in range(50):
        job = server.get('/api/jobs/' + first.json()['job_id']).json()
        if job['status'] != 'running': break
        time.sleep(.01)
    assert job['kind'] == 'chat' and job['result']['campaign_id'] == 'fixture'
    assert 'draft' not in job


@pytest.mark.parametrize('fail_platform', [None, 'xiaohongshu'])
def test_render_platform_batch(server, monkeypatch, fail_platform):
    draft = local('逐字：水亭门。')['draft']
    platforms = ['douyin', 'xiaohongshu', 'shipinhao', 'bilibili', 'weibo']
    rendered = []

    def fake_render(req, root, progress):
        assert req.draft.model_dump() == draft
        rendered.append(req.platform)
        progress('合成中')
        if req.platform == fail_platform:
            raise ServiceError('测试渲染失败')
        return {'campaign_id': f'fixture-{req.platform}', 'platform': req.platform}

    monkeypatch.setattr(chat_render, 'render', fake_render)
    payload = {'draft': draft, 'platforms': platforms, 'engine': 'local_preview'}
    response = server.post('/local/chat/render', json=payload)
    assert response.status_code == 202
    for _ in range(50):
        job = server.get('/api/jobs/' + response.json()['job_id']).json()
        if job['status'] != 'running':
            break
        time.sleep(.01)
    assert rendered == platforms
    assert job['result']['campaign_id'] == 'fixture-douyin'
    if fail_platform:
        assert job['status'] == 'failed'
        assert '4/5' in job['note']
        assert '小红书：测试渲染失败' in job['error']
    else:
        assert job['status'] == 'completed'
        assert job['note'] == '已导出 5 个平台'


@pytest.mark.parametrize('platforms', [[], ['douyin', 'douyin'], ['wechat'], ['invalid', 'douyin']])
def test_render_rejects_invalid_platform_batches(server, monkeypatch, platforms):
    monkeypatch.setattr(chat_render, 'render', lambda *_: pytest.fail('must not render'))
    payload = {'draft': local('逐字：水亭门。')['draft'], 'platforms': platforms, 'engine': 'local_preview'}
    assert server.post('/local/chat/render', json=payload).status_code == 400


def _parse_sse(text: str) -> list[tuple[str, dict]]:
    frames: list[tuple[str, dict]] = []
    for raw in text.strip().split('\n\n'):
        if not raw.strip():
            continue
        name = 'message'
        data_lines = []
        for line in raw.splitlines():
            if line.startswith('event:'):
                name = line[6:].strip()
            elif line.startswith('data:'):
                data_lines.append(line[5:].lstrip())
        if data_lines:
            frames.append((name, json.loads('\n'.join(data_lines))))
    return frames


def test_campaign_stream_only_sends_copy_before_validated_result(server, monkeypatch, tmp_path):
    binary = tmp_path / 'claude-campaign'
    release = tmp_path / 'release'
    binary.write_text(f'''#!/usr/bin/env python3
import json, sys, time
from pathlib import Path
args = sys.argv[1:]
assert '--include-partial-messages' in args and args[args.index('--tools') + 1] == ''
sys.stdin.read()
def out(obj):
    print(json.dumps(obj, ensure_ascii=False), flush=True)
def event(kind, **data):
    out(dict(type='stream_event', event=dict(type=kind, **data)))
event('message_start', message={{'id': 'm1'}})
event('content_block_start', index=0, content_block={{'type': 'thinking', 'thinking': 'private thinking'}})
event('content_block_start', index=1, content_block={{'type': 'tool_use', 'name': 'StructuredOutput'}})
event('content_block_delta', index=1, delta={{'type': 'input_json_delta', 'partial_json': '{{"weibo":{{"title":"城门'}})
release = Path({str(release)!r})
while not release.is_file():
    time.sleep(.03)
copy = dict(title='城门下等你', caption_body='一起看水亭门夜景。', spoken_script='小礼带你逛',
            cover_headline='夜游', cover_subheadline='水亭门')
out(dict(type='result', subtype='success', structured_output={{'weibo': copy}}))
''', encoding='utf-8')
    binary.chmod(0o700)
    monkeypatch.setattr(local_harness, '_binary', lambda _: str(binary))
    path = '/local/chat/campaign'
    headers = {'Accept': 'text/event-stream'}
    payload = {'draft': {'custom_brief': '水亭门夜游'}, 'targets': ['weibo']}
    assert server.post(path, headers={**headers, 'Origin': 'https://example.org'}, json=payload).status_code == 403
    assert server.post(path, headers={**headers, 'X-Studio-Token': ''}, json=payload).status_code == 401
    with server.stream('POST', path, headers=headers, json=payload) as response:
        try:
            assert response.headers['content-type'].startswith('text/event-stream')
            parts = response.iter_lines()
            initial = '\n'.join(next(parts) for _ in range(9))
            assert _parse_sse(initial) == [
                ('phase', {'phase': 'preparing'}), ('phase', {'phase': 'writing'}),
                ('copy', {'channel': 'weibo', 'fields': {'title': '城门'}}),
            ]
            assert server.post(path, headers=headers, json=payload).status_code == 409
        finally:
            release.touch()
        tail = _parse_sse('\n'.join(parts))
    assert [name for name, _ in tail] == ['copy', 'phase', 'done']
    assert tail[-2][1] == {'phase': 'checking'}
    draft = tail[-1][1]
    assert len(draft['scripts']) == 6 and draft['scripts']['weibo']['title'] == '城门下等你'


def test_campaign_disconnect_cancels_silent_cli_and_releases_slot(server, monkeypatch, tmp_path):
    binary = tmp_path / 'claude-silent'
    started = tmp_path / 'pid'
    binary.write_text(f'''#!/usr/bin/env python3
import os, sys, time
from pathlib import Path
sys.stdin.read()
Path({str(started)!r}).write_text(str(os.getpid()))
time.sleep(30)
''', encoding='utf-8')
    binary.chmod(0o700)
    monkeypatch.setattr(local_harness, '_binary', lambda _: str(binary))
    monkeypatch.setattr(local_harness, 'status', lambda _: 'ready')
    with server.stream('POST', '/local/chat/campaign', headers={'Accept': 'text/event-stream'},
                       json={'draft': {'topic_id': 'ancient_city_night'}}) as response:
        assert 'event: heartbeat' in response.iter_lines()
        pid = int(started.read_text())
        os.kill(pid, 0)
    deadline = time.monotonic() + 8
    while time.monotonic() < deadline:
        reopened = server.post('/local/chat/status', json={})
        if reopened.status_code != 409:
            break
        time.sleep(.1)
    assert reopened.status_code == 200
    with pytest.raises(ProcessLookupError):
        os.kill(pid, 0)


def test_campaign_stream_validation_failure_never_sends_done(server, monkeypatch):
    def invalid(*args, **kwargs):
        return {'douyin': {'title': '只有标题'}}, {'private': 'never send trace'}

    monkeypatch.setattr(local_harness, 'stream', invalid)
    frames = _parse_sse(server.post('/local/chat/campaign', headers={'Accept': 'text/event-stream'},
                                   json={'draft': {'topic_id': 'ancient_city_night'}}).text)
    assert [name for name, _ in frames] == ['phase', 'phase', 'copy', 'phase', 'error']
    assert '原稿已保留' in frames[-1][1]['error']


@pytest.mark.parametrize('provider', ['claude', 'codex'])
def test_stream_endpoint_emits_full_sandboxed_trace(server, monkeypatch, tmp_path, provider):
    binary = tmp_path / f'{provider}-stream'
    binary.write_text('''#!/usr/bin/env python3
import json, os, sys
from pathlib import Path
args = sys.argv[1:]
assert not any(k in os.environ for k in ('QUZHOU_STUDIO_TOKEN', 'OPENAI_API_KEY', 'ANTHROPIC_API_KEY'))
assert not Path('src').exists()
prompt = sys.stdin.read()
result = {
    'title': '水亭门夜色',
    'reply': '已排好一镜水亭门。',
    'shots': [{'text': '[昵称]在水亭门等你。', 'action': '作揖', 'scene': '水亭门'}],
}
if '-p' in args:
    assert '--output-format' in args and args[args.index('--output-format') + 1] == 'stream-json'
    assert '--verbose' in args and '--include-partial-messages' in args
    assert args[args.index('--tools') + 1] == '' and '--safe-mode' in args
    print(json.dumps({'type': 'system', 'subtype': 'init', 'model': 'claude-test', 'session_id': 'sess-1', 'tools': []}), flush=True)
    print(json.dumps({'type': 'stream_event', 'event': {'type': 'message_start', 'message': {'id': 'm1', 'model': 'claude-test'}}}), flush=True)
    print(json.dumps({'type': 'stream_event', 'event': {'type': 'content_block_start', 'index': 0, 'content_block': {'type': 'thinking', 'thinking': ''}}}), flush=True)
    print(json.dumps({'type': 'stream_event', 'event': {'type': 'content_block_delta', 'index': 0, 'delta': {'type': 'thinking_delta', 'thinking': '先构思'}}}), flush=True)
    print(json.dumps({'type': 'stream_event', 'event': {'type': 'content_block_delta', 'index': 0, 'delta': {'type': 'thinking_delta', 'thinking': '水亭门开场'}}}), flush=True)
    print(json.dumps({'type': 'assistant', 'message': {'id': 'm1', 'model': 'claude-test', 'content': [
        {'type': 'thinking', 'thinking': '先构思水亭门开场'},
        {'type': 'tool_use', 'id': 'tu-1', 'name': 'StructuredOutput', 'input': result},
    ]}}), flush=True)
    print(json.dumps({'type': 'user', 'message': {'content': [
        {'type': 'tool_result', 'tool_use_id': 'tu-1', 'content': 'validated', 'is_error': False},
    ]}}), flush=True)
    print(json.dumps({'type': 'result', 'subtype': 'success', 'is_error': False, 'session_id': 'sess-1',
                      'duration_ms': 320, 'num_turns': 1, 'total_cost_usd': 0.0012,
                      'usage': {'input_tokens': 120, 'output_tokens': 45},
                      'structured_output': result}), flush=True)
else:
    assert args[0] == 'exec' and '--json' in args and 'read-only' in args and 'shell_tool' in args
    print(json.dumps({'type': 'thread.started', 'thread_id': 'th-1'}), flush=True)
    print(json.dumps({'type': 'turn.started'}), flush=True)
    print(json.dumps({'type': 'item.started', 'item': {'id': 'i1', 'type': 'reasoning', 'text': '构思'}}), flush=True)
    print(json.dumps({'type': 'item.completed', 'item': {'id': 'i1', 'type': 'reasoning', 'text': '构思水亭门开场'}}), flush=True)
    print(json.dumps({'type': 'item.completed', 'item': {'id': 'i2', 'type': 'mcp_tool_call', 'server': 'schema', 'tool': 'check', 'arguments': {'shots': 1}, 'result': 'ok'}}), flush=True)
    print(json.dumps({'type': 'item.completed', 'item': {'id': 'i3', 'type': 'agent_message', 'text': json.dumps(result, ensure_ascii=False)}}), flush=True)
    print(json.dumps({'type': 'turn.completed', 'usage': {'input_tokens': 90, 'cached_input_tokens': 10, 'output_tokens': 40}}), flush=True)
    Path(args[args.index('--output-last-message') + 1]).write_text(json.dumps(result, ensure_ascii=False))
''', encoding='utf-8')
    binary.chmod(0o700)
    for key in ('OPENAI_API_KEY', 'ANTHROPIC_API_KEY'):
        monkeypatch.setenv(key, 'fixture-secret')
    monkeypatch.setattr(local_harness, '_binary', lambda name: str(binary) if name == provider else None)

    payload = dict(provider=provider, platform='douyin', message='拍一镜水亭门')
    # Missing/wrong preview fingerprint must fail with 400 JSON before opening SSE.
    assert server.post('/local/chat/stream', json=payload).status_code == 400
    assert server.post('/local/chat/stream', headers={'Origin': 'https://example.org'}, json=payload).status_code == 403

    preview = server.post('/local/chat/preview', json=payload).raise_for_status().json()
    with server.stream('POST', '/local/chat/stream', json=payload,
                       headers={'X-Studio-Reviewed': preview['fingerprint']}) as response:
        assert response.status_code == 200
        assert 'text/event-stream' in response.headers['content-type']
        assert response.headers['cache-control'] == 'no-store'
        assert 'access-control-allow-origin' not in response.headers
        body = ''.join(response.iter_text())

    frames = _parse_sse(body)
    trace_events = [data for name, data in frames if name == 'trace']
    done_events = [data for name, data in frames if name == 'done']
    assert len(done_events) == 1
    done = done_events[0]
    assert done['reply'] == '已排好一镜水亭门。'
    assert done['draft']['shots'][0]['text'] == '小礼在水亭门等你。'
    kinds = [ev['kind'] for ev in trace_events]
    assert 'input' in kinds and 'session' in kinds and 'thinking' in kinds and 'tool_use' in kinds and 'output' in kinds
    summary = done['trace']
    assert summary['provider'] == provider and summary['sandbox'] == 'read-only'
    assert summary['usage']['output_tokens'] in (40, 45)
    # Thinking deltas/updates collapse into one recorded thinking block in trace summary.
    thinking_blocks = [ev for ev in summary['events'] if ev['kind'] == 'thinking']
    assert len(thinking_blocks) == 1 and '水亭门开场' in thinking_blocks[0]['text']


def test_stream_error_preserves_partial_trace_and_supports_cancel(server, monkeypatch, tmp_path):
    failing = tmp_path / 'claude-fail'
    failing.write_text('''#!/usr/bin/env python3
import json, sys
sys.stdin.read()
print(json.dumps({'type': 'system', 'subtype': 'init', 'model': 'claude-test'}), flush=True)
print('{"is_error":true,"result":"schema mismatch"}', flush=True)
sys.exit(1)
''', encoding='utf-8')
    failing.chmod(0o700)
    monkeypatch.setattr(local_harness, '_binary', lambda _: str(failing))
    payload = dict(provider='claude', platform='douyin', message='拍一镜')
    preview = server.post('/local/chat/preview', json=payload).raise_for_status().json()
    with server.stream('POST', '/local/chat/stream', json=payload,
                       headers={'X-Studio-Reviewed': preview['fingerprint']}) as response:
        assert response.status_code == 200
        frames = _parse_sse(''.join(response.iter_text()))
    err_frames = [data for name, data in frames if name == 'error']
    assert len(err_frames) == 1
    assert err_frames[0]['trace']['provider'] == 'claude'
    assert any(ev['kind'] == 'input' for ev in err_frames[0]['trace']['events'])

    slow = tmp_path / 'claude-slow'
    slow.write_text('''#!/usr/bin/env python3
import sys, time
sys.stdin.read()
time.sleep(30)
''', encoding='utf-8')
    slow.chmod(0o700)
    monkeypatch.setattr(local_harness, '_binary', lambda _: str(slow))
    cancel = threading.Event()
    threading.Timer(0.15, cancel.set).start()
    with pytest.raises(local_harness.HarnessStreamError, match='取消') as exc:
        local_harness.stream('claude', 'hi', {'type': 'object'}, cancel_event=cancel)
    assert exc.value.trace is not None


def test_model_validation_and_catalog_discovery(server, monkeypatch, tmp_path):
    for bad in ('--dangerously-skip-permissions', '-m', 'gpt 5', 'claude;rm', '../evil'):
        with pytest.raises(ValidationError):
            ChatRequest(provider='claude', model=bad, message='hi', platform='douyin')
        with pytest.raises(ServiceError, match='模型'):
            local_harness.normalize_model(bad)
    assert ChatRequest(provider='claude', model='  ', message='hi', platform='douyin').model is None
    assert ChatRequest(provider='claude', model='sonnet[1m]', message='hi', platform='douyin').model == 'sonnet[1m]'

    codex_home = tmp_path / 'codex-home'
    codex_home.mkdir()
    (codex_home / 'models_cache.json').write_text(json.dumps({
        'identity': {'account': 'should-never-leak'},
        'models': [
            {'slug': 'hidden-model', 'display_name': 'Hidden', 'visibility': 'hide', 'priority': 0},
            {'slug': 'gpt-6.2-astra', 'display_name': 'GPT-6.2 Astra', 'visibility': 'list', 'priority': 2},
            {'slug': 'gpt-6.2-sol', 'display_name': 'GPT-6.2 Sol', 'visibility': 'list', 'priority': 1},
            {'slug': '--bad-flag', 'display_name': 'Bad', 'visibility': 'list', 'priority': 0},
        ],
    }), encoding='utf-8')
    monkeypatch.setenv('CODEX_HOME', str(codex_home))

    assert server.post('/local/chat/models', headers={'X-Studio-Token': ''}, json={}).status_code == 401
    assert server.post('/local/chat/models', headers={'Origin': 'https://example.org'}, json={}).status_code == 403
    resp = server.post('/local/chat/models', json={})
    assert resp.status_code == 200 and resp.headers['cache-control'] == 'no-store'
    catalog = resp.json()
    assert 'should-never-leak' not in resp.text
    assert any(m['id'] == 'sonnet' for m in catalog['claude'])
    assert [m['id'] for m in catalog['codex']] == ['gpt-6.2-sol', 'gpt-6.2-astra']


@pytest.mark.parametrize(('provider', 'model'), [('claude', 'opus'), ('codex', 'gpt-6.2-sol')])
def test_model_selection_forwards_flag_and_binds_preview_fingerprint(server, monkeypatch, tmp_path, provider, model):
    binary = tmp_path / f'{provider}-model'
    binary.write_text('''#!/usr/bin/env python3
import json, sys
from pathlib import Path
args = sys.argv[1:]
sys.stdin.read()
assert '--model' in args
chosen = args[args.index('--model') + 1]
result = {'title': '模型验证', 'reply': f'使用 {chosen} 完成。', 'shots': [{'text': '逛水亭门。', 'action': '作揖', 'scene': '水亭门'}]}
if '-p' in args:
    if 'stream-json' in args:
        print(json.dumps({'type': 'system', 'subtype': 'init', 'model': chosen}), flush=True)
        print(json.dumps({'type': 'result', 'subtype': 'success', 'is_error': False, 'structured_output': result}), flush=True)
    else:
        print(json.dumps({'structured_output': result}))
else:
    assert args[-1] == '-'
    if '--json' in args:
        print(json.dumps({'type': 'thread.started', 'thread_id': 'th-m'}), flush=True)
        print(json.dumps({'type': 'turn.completed', 'usage': {'input_tokens': 10, 'output_tokens': 5}}), flush=True)
    Path(args[args.index('--output-last-message') + 1]).write_text(json.dumps(result, ensure_ascii=False))
''', encoding='utf-8')
    binary.chmod(0o700)
    monkeypatch.setattr(local_harness, '_binary', lambda name: str(binary) if name == provider else None)

    payload = dict(provider=provider, model=model, platform='douyin', message='拍一镜水亭门')
    preview = server.post('/local/chat/preview', json=payload).raise_for_status().json()
    assert preview['model'] == model

    # Changing model after preview must be rejected.
    changed = server.post('/local/chat/plan', json={**payload, 'model': 'other-model'},
                          headers={'X-Studio-Reviewed': preview['fingerprint']})
    assert changed.status_code == 400 and '预览' in changed.json()['error']

    planned = server.post('/local/chat/plan', json=payload,
                          headers={'X-Studio-Reviewed': preview['fingerprint']})
    assert planned.status_code == 200
    assert model in planned.json()['reply']

    with server.stream('POST', '/local/chat/stream', json=payload,
                       headers={'X-Studio-Reviewed': preview['fingerprint']}) as response:
        assert response.status_code == 200
        frames = _parse_sse(''.join(response.iter_text()))
    done = [data for name, data in frames if name == 'done'][0]
    assert done['trace']['model'] == model
    assert '--model' in done['trace']['command'] and model in done['trace']['command']


def test_workspace_mode_and_session_validation(server):
    for bad_sid in ('--resume', '-x', 'bad id', 'a;b', '../escape'):
        with pytest.raises(ValidationError):
            ChatRequest(provider='claude', mode='workspace-ro', session_id=bad_sid, message='hi', platform='douyin')
        with pytest.raises(ServiceError, match='会话'):
            local_harness.normalize_session_id(bad_sid)
    with pytest.raises(ValidationError):
        ChatRequest(provider='claude', mode='danger', message='hi', platform='douyin')
    # Sandbox mode must reject session_id resume attempts.
    rejected = server.post('/local/chat/preview', json=dict(
        provider='claude', mode='sandbox', session_id='sess-1', platform='douyin', message='检查配置',
    ))
    assert rejected.status_code == 400 and '沙箱' in rejected.json()['error']


@pytest.mark.parametrize('provider', ['claude', 'codex'])
def test_workspace_modes_and_native_session_resume(server, monkeypatch, tmp_path, provider):
    binary = tmp_path / f'{provider}-workspace'
    binary.write_text('''#!/usr/bin/env python3
import json, os, sys
from pathlib import Path
args = sys.argv[1:]
assert not any(k in os.environ for k in ('QUZHOU_STUDIO_TOKEN', 'OPENAI_API_KEY', 'ANTHROPIC_API_KEY'))
# Must run inside the real project root without dropping temp schema/reply files into it.
assert Path('src/quzhou_ip/local_harness.py').is_file()
assert not Path('schema.json').exists() and not Path('reply.json').exists()
sys.stdin.read()
if '-p' in args:
    assert '--no-session-persistence' not in args
    tools = args[args.index('--tools') + 1]
    perm = args[args.index('--permission-mode') + 1]
    if '--resume' in args:
        sid = args[args.index('--resume') + 1]
        assert sid == 'sess-ws-1' and 'Edit' in tools and 'Bash' in tools and perm == 'acceptEdits'
        result = {'reply': '已在工作区可写模式续接会话并完成修改。', 'title': '', 'shots': []}
        print(json.dumps({'type': 'system', 'subtype': 'init', 'model': 'claude-ws', 'session_id': sid}), flush=True)
        print(json.dumps({'type': 'assistant', 'message': {'id': 'm2', 'content': [
            {'type': 'tool_use', 'id': 'tu-edit', 'name': 'Edit', 'input': {'file_path': 'README.md', 'old_string': 'a', 'new_string': 'b'}},
        ]}}), flush=True)
        print(json.dumps({'type': 'user', 'message': {'content': [
            {'type': 'tool_result', 'tool_use_id': 'tu-edit', 'content': 'updated', 'is_error': False},
        ]}}), flush=True)
        print(json.dumps({'type': 'result', 'subtype': 'success', 'is_error': False, 'session_id': sid, 'structured_output': result}), flush=True)
    else:
        assert tools == 'Read,Glob,Grep' and perm == 'dontAsk'
        result = {'reply': '已检查工作区只读文件。', 'title': '', 'shots': []}
        print(json.dumps({'type': 'system', 'subtype': 'init', 'model': 'claude-ws', 'session_id': 'sess-ws-1'}), flush=True)
        print(json.dumps({'type': 'assistant', 'message': {'id': 'm1', 'content': [
            {'type': 'tool_use', 'id': 'tu-read', 'name': 'Read', 'input': {'file_path': 'config/broll_library.yaml'}},
        ]}}), flush=True)
        print(json.dumps({'type': 'user', 'message': {'content': [
            {'type': 'tool_result', 'tool_use_id': 'tu-read', 'content': 'scenes: 24', 'is_error': False},
        ]}}), flush=True)
        print(json.dumps({'type': 'result', 'subtype': 'success', 'is_error': False, 'session_id': 'sess-ws-1', 'structured_output': result}), flush=True)
else:
    assert '--ephemeral' not in args and 'shell_tool' not in args
    schema_file = Path(args[args.index('--output-schema') + 1])
    reply_file = Path(args[args.index('--output-last-message') + 1])
    assert schema_file.is_absolute() and schema_file.is_file()
    if args[:2] == ['exec', 'resume']:
        assert args[-2:] == ['th-ws-1', '-']
        assert 'sandbox_mode="workspace-write"' in args
        result = {'reply': '已在工作区可写模式续接 Codex 会话。', 'title': '', 'shots': []}
        print(json.dumps({'type': 'thread.started', 'thread_id': 'th-ws-1'}), flush=True)
        print(json.dumps({'type': 'item.completed', 'item': {'id': 'fc1', 'type': 'file_change', 'changes': [{'path': 'README.md', 'kind': 'update'}], 'status': 'completed'}}), flush=True)
        print(json.dumps({'type': 'turn.completed', 'usage': {'input_tokens': 50, 'output_tokens': 20}}), flush=True)
    else:
        assert args[0] == 'exec' and '--sandbox' in args and args[args.index('--sandbox') + 1] == 'read-only'
        assert args[-1] == '-'
        result = {'reply': '已在工作区只读模式检查文件。', 'title': '', 'shots': []}
        print(json.dumps({'type': 'thread.started', 'thread_id': 'th-ws-1'}), flush=True)
        print(json.dumps({'type': 'item.completed', 'item': {'id': 'cmd1', 'type': 'command_execution', 'command': 'ls config', 'exit_code': 0, 'aggregated_output': 'broll_library.yaml'}}), flush=True)
        print(json.dumps({'type': 'turn.completed', 'usage': {'input_tokens': 40, 'output_tokens': 15}}), flush=True)
    reply_file.write_text(json.dumps(result, ensure_ascii=False), encoding='utf-8')
''', encoding='utf-8')
    binary.chmod(0o700)
    monkeypatch.setattr(local_harness, '_binary', lambda name: str(binary) if name == provider else None)

    # Turn 1: workspace-ro
    first_payload = dict(provider=provider, mode='workspace-ro', platform='douyin', message='检查素材配置')
    first_preview = server.post('/local/chat/preview', json=first_payload).raise_for_status().json()
    assert first_preview['mode'] == 'workspace-ro' and first_preview['workspace'] == PROJECT_ROOT.name
    # Changing mode after preview must fail.
    mismatch = server.post('/local/chat/stream', json={**first_payload, 'mode': 'workspace-write'},
                           headers={'X-Studio-Reviewed': first_preview['fingerprint']})
    assert mismatch.status_code == 400 and '预览' in mismatch.json()['error']

    with server.stream('POST', '/local/chat/stream', json=first_payload,
                       headers={'X-Studio-Reviewed': first_preview['fingerprint']}) as resp:
        assert resp.status_code == 200
        frames = _parse_sse(''.join(resp.iter_text()))
    done1 = [data for name, data in frames if name == 'done'][0]
    assert done1['draft'] is None
    trace1 = done1['trace']
    assert trace1['mode'] == 'workspace-ro' and trace1['sandbox'] == 'workspace-read-only'
    assert trace1['workspace'] == PROJECT_ROOT.name
    sid = trace1['session_id']
    assert sid == ('sess-ws-1' if provider == 'claude' else 'th-ws-1')
    if provider == 'claude':
        assert any(ev['kind'] == 'tool_result' and ev['data'].get('name') == 'Read' for ev in trace1['events'])
    else:
        assert any(ev['kind'] == 'tool_use' and ev['data'].get('tool') == 'command_execution' for ev in trace1['events'])

    # Turn 2: workspace-write with native session resume
    second_payload = dict(provider=provider, mode='workspace-write', session_id=sid,
                          platform='douyin', message='按刚才结果更新 README')
    second_preview = server.post('/local/chat/preview', json=second_payload).raise_for_status().json()
    assert second_preview['mode'] == 'workspace-write' and second_preview['session_id'] == sid
    # Changing session_id after preview must fail.
    bad_sid = server.post('/local/chat/stream', json={**second_payload, 'session_id': 'other-sid'},
                          headers={'X-Studio-Reviewed': second_preview['fingerprint']})
    assert bad_sid.status_code == 400 and '预览' in bad_sid.json()['error']

    with server.stream('POST', '/local/chat/stream', json=second_payload,
                       headers={'X-Studio-Reviewed': second_preview['fingerprint']}) as resp:
        assert resp.status_code == 200
        frames2 = _parse_sse(''.join(resp.iter_text()))
    done2 = [data for name, data in frames2 if name == 'done'][0]
    trace2 = done2['trace']
    assert trace2['mode'] == 'workspace-write' and trace2['sandbox'] == 'workspace-write'
    assert trace2['resumed_session_id'] == sid and trace2['session_id'] == sid
    assert any(ev['kind'] == 'tool_use' for ev in trace2['events'])
