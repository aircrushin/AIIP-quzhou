from __future__ import annotations

import importlib.util
import json
import os
from pathlib import Path
import threading
import zipfile

from quzhou_ip.config_loader import PROJECT_ROOT, load_action_library, load_broll_library
from quzhou_ip.studio_server import create_studio_server


def _load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


BRIDGE_PATH = PROJECT_ROOT / 'skills' / 'quyouli-ip' / 'scripts' / 'studio_bridge.py'
PACKAGER_PATH = PROJECT_ROOT / 'scripts' / 'package_clawhive_skill.py'
SKILL_DIR = PROJECT_ROOT / 'skills' / 'quyouli-ip'


def test_clawhive_skill_validates_and_packages_cleanly(tmp_path):
    packager = _load_module('package_clawhive_skill', PACKAGER_PATH)
    errors = packager.validate_skill_dir(SKILL_DIR, repo_root=PROJECT_ROOT)
    assert errors == []

    out_zip = tmp_path / 'quyouli-ip.zip'
    packaged = packager.package_skill(SKILL_DIR, out_zip, repo_root=PROJECT_ROOT)
    assert out_zip.is_file()
    assert 'quyouli-ip/SKILL.md' in packaged
    assert 'quyouli-ip/scripts/studio_bridge.py' in packaged
    assert all('__pycache__' not in item and '.DS_Store' not in item for item in packaged)

    with zipfile.ZipFile(out_zip) as zf:
        names = set(zf.namelist())
        assert {
            'quyouli-ip/SKILL.md',
            'quyouli-ip/references/persona.md',
            'quyouli-ip/references/quzhou-guide.md',
            'quyouli-ip/references/actions-and-scenes.md',
            'quyouli-ip/references/platforms.md',
            'quyouli-ip/scripts/studio_bridge.py',
            'quyouli-ip/.env.example',
            'quyouli-ip/mcp.json',
        } <= names
        assert 'quyouli-ip/.env' not in names


def test_skill_env_file_fills_only_missing_values(tmp_path, monkeypatch):
    bridge = _load_module('studio_bridge_env', BRIDGE_PATH)
    env_file = tmp_path / '.env'
    env_file.write_text('QUZHOU_STUDIO_URL=http://example.invalid\nQUZHOU_STUDIO_TOKEN=local-token\n# 注释\n', encoding='utf-8')
    monkeypatch.setenv('QUZHOU_STUDIO_URL', 'http://127.0.0.1:8765')
    monkeypatch.delenv('QUZHOU_STUDIO_TOKEN', raising=False)
    bridge.apply_env_file(env_file)
    assert os.environ['QUZHOU_STUDIO_URL'] == 'http://127.0.0.1:8765'
    assert os.environ['QUZHOU_STUDIO_TOKEN'] == 'local-token'


def test_bridge_compliance_guardrails_and_storyboard_validation():
    bridge = _load_module('studio_bridge', BRIDGE_PATH)

    assert bridge.VALID_ACTIONS == {item['id'] for item in load_action_library(root=PROJECT_ROOT)}
    assert bridge.VALID_SCENES == {item['id'] for item in load_broll_library(root=PROJECT_ROOT)}

    bad = bridge.check_compliance(
        text='全球免费游衢州全年全免，快来吃三头一掌鸭头！',
        shots=[
            {'text': '（镜头拉近）快来吃鸭头吧', 'action': 'unknown_action', 'scene': 'unknown_scene'},
        ],
    )
    assert bad['passed'] is False
    assert any('官方最新公告为准' in b for b in bad['blockers'])
    assert any('镜头/制作备注' in b for b in bad['blockers'])
    assert any('合法动作库' in b for b in bad['blockers'])
    assert any('授权实景库' in b for b in bad['blockers'])
    assert any('辣度' in w for w in bad['warnings'])

    good = bridge.check_compliance(
        text='作揖有礼啦！水亭门亮灯配微辣鸭头和冰镇双柚汁，全球免费游衢州具体开放日期、景区名单及预约规则以衢州文旅官方最新公告为准。（AI数字人辅助生成）',
        shots=[
            {'text': '作揖有礼啦！降温夜里一起逛水亭门吧。', 'action': 'action_zuoyi', 'scene': 'shuitingmen_lanterns'},
            {'text': '鲜辣鸭头建议从微辣尝起，配双柚汁刚刚好。', 'action': 'action_recommend', 'scene': 'changshan_huyou'},
        ],
    )
    assert good['passed'] is True
    assert good['blockers'] == []
    assert good['warnings'] == []
    assert good['checked_shots'] == 2

    kaobing_cloud = bridge.check_compliance(
        shots=[{'text': '炭炉现烤的衢州烤饼香气四溢。', 'action': 'action_explain', 'scene': 'quzhou_kaobing'}],
        cloud_film=True,
    )
    assert kaobing_cloud['passed'] is False
    assert any('云端精剪禁止使用' in b for b in kaobing_cloud['blockers'])

    demo_free = bridge.check_compliance(text='今年全年所有衢州景区全免费，直接冲吃鸭头！')
    assert demo_free['passed'] is False
    assert any('官方最新公告为准' in b for b in demo_free['blockers'])


def test_bridge_connects_to_live_studio_server(capsys):
    bridge = _load_module('studio_bridge', BRIDGE_PATH)
    server = create_studio_server(host='127.0.0.1', port=0, root=PROJECT_ROOT)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        base = f'http://127.0.0.1:{port}'
        assert bridge.main(['health', '--studio-url', base]) == 0
        health_out = json.loads(capsys.readouterr().out)
        assert health_out['reachable'] is True
        assert health_out['health']['status'] == 'ok'

        assert bridge.main(['plan', '--studio-url', base, '--brief', '降温夜游水亭门配炭炉烤饼', '--platforms', 'douyin,xiaohongshu']) == 0
        plan_out = json.loads(capsys.readouterr().out)
        assert plan_out['ok'] is True
        assert set(plan_out['plan']['scripts'].keys()) == {'douyin', 'xiaohongshu', 'shipinhao', 'bilibili', 'wechat_mp', 'weibo'}
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=3)
