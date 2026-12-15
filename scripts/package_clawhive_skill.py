#!/usr/bin/env python3
"""Validate and package the self-contained QuYouli IP skill for NetEase ClawHive / OpenClaw."""
from __future__ import annotations

import argparse
from pathlib import Path
import sys
import zipfile

import yaml

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_SKILL_DIR = PROJECT_ROOT / 'skills' / 'quyouli-ip'
DEFAULT_OUTPUT_ZIP = PROJECT_ROOT / 'output' / 'clawhive' / 'quyouli-ip-clawhive-skill.zip'

EXCLUDED_NAMES = {'.DS_Store', 'Thumbs.db', '__pycache__', '.env'}
EXCLUDED_SUFFIXES = {'.pyc', '.pyo'}


def parse_frontmatter(skill_md: Path) -> tuple[dict, str]:
    raw = skill_md.read_text(encoding='utf-8')
    if not raw.startswith('---\n'):
        raise ValueError(f'{skill_md} 缺少 YAML frontmatter 开头 ---')
    parts = raw.split('\n---\n', 1)
    if len(parts) != 2:
        raise ValueError(f'{skill_md} 缺少 YAML frontmatter 结束 ---')
    frontmatter = yaml.safe_load(parts[0][4:])
    if not isinstance(frontmatter, dict):
        raise ValueError(f'{skill_md} frontmatter 必须是映射对象')
    return frontmatter, parts[1]


def validate_skill_dir(skill_dir: Path, repo_root: Path = PROJECT_ROOT) -> list[str]:
    """Validate ClawHive/OpenClaw format and consistency with repository configs."""
    errors: list[str] = []
    skill_md = skill_dir / 'SKILL.md'
    if not skill_md.is_file():
        return [f'缺少核心入口文件: {skill_md}']

    try:
        fm, body = parse_frontmatter(skill_md)
    except ValueError as exc:
        return [str(exc)]

    for field in ('name', 'description'):
        if not isinstance(fm.get(field), str) or not fm[field].strip():
            errors.append(f'SKILL.md frontmatter 缺少非空字段: {field}')

    for forbidden in ('license', 'price', 'pricing'):
        if forbidden in fm:
            errors.append(f'SKILL.md frontmatter 不应包含 ClawHub/OpenClaw 禁用字段: {forbidden}')

    openclaw_meta = (fm.get('metadata') or {}).get('openclaw')
    if not isinstance(openclaw_meta, dict):
        errors.append('SKILL.md frontmatter 缺少 metadata.openclaw 配置')

    if len(body.strip()) < 200:
        errors.append('SKILL.md 正文内容过短')

    required_files = [
        'references/persona.md',
        'references/quzhou-guide.md',
        'references/actions-and-scenes.md',
        'references/platforms.md',
        'scripts/studio_bridge.py',
        'mcp.json',
    ]
    for rel in required_files:
        if not (skill_dir / rel).is_file():
            errors.append(f'缺少必需随包文件: {rel}')

    actions_doc = (skill_dir / 'references' / 'actions-and-scenes.md')
    if actions_doc.is_file():
        doc_text = actions_doc.read_text(encoding='utf-8')
        action_cfg = yaml.safe_load((repo_root / 'config' / 'action_library.yaml').read_text(encoding='utf-8'))
        for item in action_cfg.get('actions', []):
            if item['id'] not in doc_text:
                errors.append(f"references/actions-and-scenes.md 缺少动作 ID: {item['id']}")
        broll_cfg = yaml.safe_load((repo_root / 'config' / 'broll_library.yaml').read_text(encoding='utf-8'))
        for item in broll_cfg.get('items', []):
            if item['id'] not in doc_text:
                errors.append(f"references/actions-and-scenes.md 缺少实景 ID: {item['id']}")

    platforms_doc = (skill_dir / 'references' / 'platforms.md')
    if platforms_doc.is_file():
        doc_text = platforms_doc.read_text(encoding='utf-8')
        plat_cfg = yaml.safe_load((repo_root / 'config' / 'platforms.yaml').read_text(encoding='utf-8'))
        for key in plat_cfg.get('platforms', {}):
            if key not in doc_text:
                errors.append(f'references/platforms.md 缺少平台 ID: {key}')

    return errors


def package_skill(skill_dir: Path, output_zip: Path, repo_root: Path = PROJECT_ROOT) -> list[str]:
    errors = validate_skill_dir(skill_dir, repo_root=repo_root)
    if errors:
        raise ValueError('Skill 校验失败:\n- ' + '\n- '.join(errors))

    output_zip.parent.mkdir(parents=True, exist_ok=True)
    packaged: list[str] = []
    skill_name = skill_dir.name
    with zipfile.ZipFile(output_zip, 'w', compression=zipfile.ZIP_DEFLATED) as zf:
        for path in sorted(skill_dir.rglob('*')):
            if any(part in EXCLUDED_NAMES for part in path.parts):
                continue
            if path.name.startswith('.env.') and path.name != '.env.example':
                continue
            if path.is_dir() or path.suffix in EXCLUDED_SUFFIXES:
                continue
            arcname = f'{skill_name}/{path.relative_to(skill_dir).as_posix()}'
            zf.write(path, arcname)
            packaged.append(arcname)
    return packaged


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description='校验并打包「衢有礼」网易帝王蟹（ClawHive）Skill')
    parser.add_argument('--skill-dir', type=Path, default=DEFAULT_SKILL_DIR)
    parser.add_argument('--output', type=Path, default=DEFAULT_OUTPUT_ZIP)
    parser.add_argument('--check-only', action='store_true', help='仅校验不打包')
    args = parser.parse_args(argv)

    if args.check_only:
        errors = validate_skill_dir(args.skill_dir)
        if errors:
            print('校验未通过:', file=sys.stderr)
            for err in errors:
                print(f'  - {err}', file=sys.stderr)
            return 1
        print(f'校验通过: {args.skill_dir}')
        return 0

    files = package_skill(args.skill_dir, args.output)
    print(f'已生成可导入 Skill 包: {args.output}')
    for name in files:
        print(f'  + {name}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
