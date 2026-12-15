#!/usr/bin/env python3
"""Zero-dependency CLI bridge for the QuYouli (衢有礼) ClawHive / OpenClaw skill.

Subcommands:
  check   Offline IP compliance & storyboard asset guardrail checker (no network needed).
  health  Check connectivity to a running QuYouli Studio instance.
  plan    Request a 6-platform copy pack from Studio /api/plan and return a preview URL.
  draft   Validate and normalize a storyboard Draft JSON ready for Studio rendering.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import sys
import urllib.error
import urllib.request
from typing import Any

SKILL_ENV = Path(__file__).resolve().parents[1] / '.env'


def apply_env_file(path: Path) -> None:
    """Fill missing variables from a KEY=VALUE file. Existing process env wins."""
    try:
        raw = path.read_text(encoding='utf-8')
    except OSError:
        return
    for line in raw.splitlines():
        item = line.strip()
        if not item or item.startswith('#') or '=' not in item:
            continue
        key, value = item.split('=', 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


def _load_skill_env() -> None:
    apply_env_file(SKILL_ENV)


VALID_ACTIONS = {
    'action_zuoyi',
    'action_explain',
    'action_recommend',
    'action_idle',
    'action_nod',
    'action_listen',
    'action_bow',
    'action_stone',
}

VALID_SCENES = {
    'confucius_temple',
    'confucius_siluge',
    'shuitingmen_gate',
    'ancient_wall_walk',
    'xianla_braised',
    'changshan_huyou',
    'quzhou_kaobing',
    'jianglang_mountain',
    'lanke_mountain',
    'shuitingmen_lanterns',
    'nianbadu_town',
    'longyou_caves',
    'quzhou_ancient_tower',
    'quzhou_garden',
    'lixian_gate',
    'quzhou_bell_tower',
    'zhouxuanlingwang_temple',
    'quzhou_museum',
    'qujiang_dusk',
    'longyou_minjuyuan',
    'sanmenyuan_village',
    'longyou_longzhou_pagoda',
    'qingyang_village',
    'changshan_tangxi_bridge',
    'qianjiangyuan_park',
}

VALID_PLATFORMS = ('douyin', 'xiaohongshu', 'shipinhao', 'bilibili', 'wechat_mp', 'weibo')
VIDEO_PLATFORMS = ('douyin', 'xiaohongshu', 'shipinhao', 'bilibili', 'weibo')

_FREE_POLICY_RE = re.compile(r'全球免费游|免费游|免费开放|免门票|免票|免费景区|景区.{0,6}免费|景点.{0,6}免费|全免费|免费入园|0元游')
_DISCLAIMER_RE = re.compile(r'(官方最新公告为准|衢州文旅.{0,12}公告为准|以.{0,10}官方公告为准)')
_SPICY_RE = re.compile(r'三头一掌|鸭头|兔头|鱼头|鸭掌|鲜辣|辣都|青蛳|衢州辣')
_SPICY_HINT_RE = re.compile(r'微辣|中辣|特辣|辣度|双柚汁|水晶糕|解辣|不吃辣')
_AIGC_RE = re.compile(r'AI数字人|AI\s*辅助生成|AIGC|人工智能生成')
_STAGE_NOTE_RE = re.compile(r'[（(][^）)]*(镜头|特写|全景|景别|切画面|字幕|配乐)[^）)]*[）)]|\[\[')


def check_compliance(
    text: str = '',
    shots: list[dict[str, Any]] | None = None,
    *,
    cloud_film: bool = False,
) -> dict[str, Any]:
    """Run offline IP persona, compliance, and Studio storyboard asset checks."""
    blockers: list[str] = []
    warnings: list[str] = []
    suggestions: list[str] = []

    combined_parts = [text.strip()] if text.strip() else []
    if shots is not None:
        if not isinstance(shots, list) or not (1 <= len(shots) <= 8):
            blockers.append('工坊分镜数量必须在 1–8 镜之间。')
        else:
            for idx, shot in enumerate(shots, start=1):
                if not isinstance(shot, dict):
                    blockers.append(f'第 {idx} 镜格式无效，应为 JSON 对象。')
                    continue
                line = str(shot.get('text', '')).strip()
                action = str(shot.get('action', '')).strip()
                scene = str(shot.get('scene', '')).strip()
                if not line:
                    blockers.append(f'第 {idx} 镜缺少口播台词 (text)。')
                else:
                    combined_parts.append(line)
                    if len(line) > 60:
                        blockers.append(f'第 {idx} 镜台词超出工坊 60 字硬上限（当前 {len(line)} 字）。')
                    elif len(line) > 40 or len(line) < 6:
                        warnings.append(f'第 {idx} 镜台词为 {len(line)} 字，建议控制在 6–40 字以保证口播节奏。')
                    if _STAGE_NOTE_RE.search(line):
                        blockers.append(f'第 {idx} 镜台词中混入了镜头/制作备注，请保持纯可朗读单行台词。')
                if action not in VALID_ACTIONS:
                    blockers.append(f'第 {idx} 镜动作 ID「{action}」不在 8 套合法动作库中。')
                if scene not in VALID_SCENES:
                    blockers.append(f'第 {idx} 镜实景 ID「{scene}」不在 25 组授权实景库中。')
                if scene == 'quzhou_kaobing':
                    msg = f'第 {idx} 镜选用了 quzhou_kaobing（图库外地示意图），建议换为衢州实景或注明补拍。'
                    if cloud_film:
                        blockers.append(msg + ' 云端精剪禁止使用该素材。')
                    else:
                        warnings.append(msg)
            if shots and isinstance(shots[0], dict):
                first_action = shots[0].get('action')
                if first_action not in ('action_zuoyi', 'action_bow'):
                    suggestions.append('首镜建议使用 action_zuoyi（低位作揖迎客）强化「衢有礼」辨识度。')

    combined = '\n'.join(combined_parts)
    if combined:
        if _FREE_POLICY_RE.search(combined) and not _DISCLAIMER_RE.search(combined):
            blockers.append(
                '提及免费游/免票政策但缺少官方免责提示，必须补充：「具体开放日期、景区名单及预约规则以衢州文旅官方最新公告为准」。'
            )
        if _SPICY_RE.search(combined) and not _SPICY_HINT_RE.search(combined):
            warnings.append('提及衢州鲜辣美食但未见辣度提示，建议补充微辣/中辣分级及双柚汁/水晶糕解辣搭子。')
        if not _AIGC_RE.search(combined):
            suggestions.append('发布时请保留「AI数字人辅助生成」平台合规标识。')

    return {
        'passed': not blockers,
        'blockers': blockers,
        'warnings': warnings,
        'suggestions': suggestions,
        'checked_shots': len(shots) if isinstance(shots, list) else 0,
    }


def _studio_url(cli_url: str | None) -> str:
    _load_skill_env()
    url = (cli_url or os.environ.get('QUZHOU_STUDIO_URL') or 'http://127.0.0.1:8765').strip()
    return url.rstrip('/')


def _studio_token(cli_token: str | None) -> str:
    _load_skill_env()
    return (cli_token or os.environ.get('QUZHOU_STUDIO_TOKEN') or '').strip()


def _http_json(
    url: str,
    *,
    method: str = 'GET',
    payload: dict[str, Any] | None = None,
    token: str = '',
    timeout: float = 15.0,
) -> dict[str, Any]:
    headers = {'Accept': 'application/json'}
    data = None
    if payload is not None:
        headers['Content-Type'] = 'application/json'
        data = json.dumps(payload, ensure_ascii=False).encode('utf-8')
    if token:
        headers['X-Studio-Token'] = token
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode('utf-8'))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode('utf-8', errors='replace')
        raise RuntimeError(f'工坊接口返回 HTTP {exc.code}: {body}') from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f'无法连接衢有礼内容工坊 ({url}): {exc.reason}') from exc


def cmd_check(args: argparse.Namespace) -> int:
    text = args.text or ''
    if args.text_file:
        text = Path(args.text_file).read_text(encoding='utf-8')
    shots = None
    if args.shots_file:
        raw = json.loads(Path(args.shots_file).read_text(encoding='utf-8'))
        shots = raw.get('shots') if isinstance(raw, dict) else raw
    elif args.shots_json:
        raw = json.loads(args.shots_json)
        shots = raw.get('shots') if isinstance(raw, dict) else raw
    result = check_compliance(text, shots, cloud_film=args.cloud_film)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result['passed'] else 2


def cmd_health(args: argparse.Namespace) -> int:
    base = _studio_url(args.studio_url)
    try:
        data = _http_json(f'{base}/api/health', timeout=args.timeout)
    except RuntimeError as exc:
        print(json.dumps({'reachable': False, 'studio_url': base, 'error': str(exc)}, ensure_ascii=False, indent=2))
        return 1
    print(json.dumps({'reachable': True, 'studio_url': base, 'health': data}, ensure_ascii=False, indent=2))
    return 0


def cmd_plan(args: argparse.Namespace) -> int:
    if bool(args.brief) == bool(args.topic_id):
        raise SystemExit('请二选一传入 --brief 或 --topic-id。')
    base = _studio_url(args.studio_url)
    token = _studio_token(args.token)
    targets = [t.strip() for t in args.platforms.split(',') if t.strip()] if args.platforms else list(VALID_PLATFORMS)
    invalid = [t for t in targets if t not in VALID_PLATFORMS]
    if invalid:
        raise SystemExit(f'不支持的平台 ID: {", ".join(invalid)}')
    draft: dict[str, Any] = {'custom_brief': args.brief} if args.brief else {'topic_id': args.topic_id}
    payload = {
        'draft': draft,
        'targets': targets,
        'instruction': '',
        'ai': {'copy_provider': 'template'},
    }
    try:
        data = _http_json(f'{base}/api/plan', method='POST', payload=payload, token=token, timeout=args.timeout)
    except RuntimeError as exc:
        print(json.dumps({'ok': False, 'studio_url': base, 'error': str(exc)}, ensure_ascii=False, indent=2))
        return 1
    out = {
        'ok': True,
        'studio_url': base,
        'preview_url': f'{base}/',
        'targets': targets,
        'plan': data,
    }
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0


def cmd_draft(args: argparse.Namespace) -> int:
    if args.platform not in VIDEO_PLATFORMS:
        raise SystemExit(f'视频分镜平台仅支持: {", ".join(VIDEO_PLATFORMS)}')
    raw = json.loads(Path(args.shots_file).read_text(encoding='utf-8')) if args.shots_file else json.loads(args.shots_json)
    shots = raw.get('shots') if isinstance(raw, dict) else raw
    title = args.title.strip()[:30]
    report = check_compliance(title, shots, cloud_film=args.cloud_film)
    base = _studio_url(args.studio_url)
    output = {
        'studio_url': base,
        'platform': args.platform,
        'draft': {'title': title, 'shots': shots},
        'compliance': report,
    }
    print(json.dumps(output, ensure_ascii=False, indent=2))
    return 0 if report['passed'] else 2


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description='衢有礼 IP Skill 工坊桥接与合规校验 CLI')
    sub = parser.add_subparsers(dest='command', required=True)

    p_check = sub.add_parser('check', help='离线校验文案与分镜是否符合衢有礼 IP 红线与工坊资产')
    p_check.add_argument('--text', default='', help='待校验正文或口播文本')
    p_check.add_argument('--text-file', help='从文件读取待校验文本')
    p_check.add_argument('--shots-file', help='包含分镜数组或 {shots: [...]} 的 JSON 文件')
    p_check.add_argument('--shots-json', help='分镜 JSON 字符串')
    p_check.add_argument('--cloud-film', action='store_true', help='按云端精剪规则严格校验')
    p_check.set_defaults(func=cmd_check)

    p_health = sub.add_parser('health', help='探测衢有礼内容工坊连通性')
    p_health.add_argument('--studio-url', help='工坊地址，默认读 QUZHOU_STUDIO_URL 或 http://127.0.0.1:8765')
    p_health.add_argument('--timeout', type=float, default=8.0)
    p_health.set_defaults(func=cmd_health)

    p_plan = sub.add_parser('plan', help='调用工坊 /api/plan 生成六端结构化底稿')
    p_plan.add_argument('--brief', help='一句话热点简报')
    p_plan.add_argument('--topic-id', help='内置选题 ID（如 ancient_city_night）')
    p_plan.add_argument('--platforms', help='逗号分隔平台列表，默认全部六端')
    p_plan.add_argument('--studio-url', help='工坊地址')
    p_plan.add_argument('--token', help='工坊生成口令，默认读 QUZHOU_STUDIO_TOKEN')
    p_plan.add_argument('--timeout', type=float, default=15.0)
    p_plan.set_defaults(func=cmd_plan)

    p_draft = sub.add_parser('draft', help='校验并生成工坊标准分镜 Draft JSON')
    p_draft.add_argument('--title', required=True, help='成片标题（最多 30 字）')
    p_draft.add_argument('--platform', default='douyin', help='目标视频平台')
    group = p_draft.add_mutually_exclusive_group(required=True)
    group.add_argument('--shots-file', help='分镜 JSON 文件路径')
    group.add_argument('--shots-json', help='分镜 JSON 字符串')
    p_draft.add_argument('--cloud-film', action='store_true', help='按云端精剪规则校验')
    p_draft.add_argument('--studio-url', help='工坊地址')
    p_draft.set_defaults(func=cmd_draft)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == '__main__':
    sys.exit(main())
