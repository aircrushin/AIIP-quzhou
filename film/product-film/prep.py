#!/usr/bin/env python3
"""准备渲染素材：从动作视频抽干净静帧、取头像，并调用一次真实 MCP 分镜。

前置：本机工坊在 http://127.0.0.1:8765 运行（用于 studio_storyboard）。
若工坊未运行，跳过分镜抓取并保留已有的 work/storyboard.json。
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WORK = Path(__file__).resolve().parent / 'work'
ASSETS = WORK / 'assets'

FRAMES = {
    # 名称: (源视频, 时间点秒)
    'zuoyi_clean.png': ('assets/avatar/actions/action_zuoyi_25fps.mp4', 2.6),
    'explain_clean.png': ('assets/avatar/actions/action_explain_25fps.mp4', 3.0),
}

PROMPT = '这周突然降温，帮柯城文旅拍一条 30 秒抖音，推水亭门夜游配热乎烤饼和鸭头，直接给工坊分镜和动作编排。'


def extract_frames():
    ASSETS.mkdir(parents=True, exist_ok=True)
    for name, (src, at) in FRAMES.items():
        subprocess.run(['ffmpeg', '-v', 'error', '-y', '-ss', str(at), '-i', str(ROOT / src),
                        '-frames:v', '1', str(ASSETS / name)], check=True)
        print('frame', name)
    # 帝王蟹窗口里的头像：直接取写实母版
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', str(ROOT / 'assets/avatar/quyouli_real.png'),
                    '-frames:v', '1', str(ASSETS / 'avatar.png')], check=True)
    print('frame avatar.png')


def fetch_storyboard():
    """向本机 MCP 发一次真实 tools/call，把返回值存成渲染用的分镜。"""
    messages = [
        {'jsonrpc': '2.0', 'id': 1, 'method': 'initialize', 'params': {
            'protocolVersion': '2024-11-05', 'capabilities': {}, 'clientInfo': {'name': 'product-film', 'version': '1'}}},
        {'jsonrpc': '2.0', 'method': 'notifications/initialized'},
        {'jsonrpc': '2.0', 'id': 2, 'method': 'tools/call', 'params': {
            'name': 'studio_storyboard', 'arguments': {'message': PROMPT}}},
    ]
    payload = '\n'.join(json.dumps(m, ensure_ascii=False) for m in messages) + '\n'
    env = {'QUZHOU_STUDIO_URL': 'http://127.0.0.1:8765', 'PYTHONPATH': str(ROOT / 'src'), 'PATH': '/usr/bin:/bin'}
    proc = subprocess.run([str(ROOT / '.venv/bin/python'), '-m', 'quzhou_ip.studio_mcp'], input=payload,
                          capture_output=True, text=True, timeout=90, cwd=ROOT, env=env)
    for line in proc.stdout.splitlines():
        msg = json.loads(line)
        if msg.get('id') == 2:
            result = msg['result']
            if result.get('isError'):
                raise SystemExit(f'MCP 调用失败：{result}')
            storyboard = json.loads(result['content'][0]['text'])
            (WORK / 'storyboard.json').write_text(json.dumps(storyboard, ensure_ascii=False, indent=2), 'utf-8')
            print('storyboard', len(storyboard['draft']['shots']), 'shots')
            return
    raise SystemExit(f'未收到 MCP 回复：{proc.stderr[-400:]}')


if __name__ == '__main__':
    extract_frames()
    if '--skip-storyboard' not in sys.argv:
        fetch_storyboard()
