"""Guardrails enforcing backend module dependency direction and compatibility facades."""
from __future__ import annotations

import ast
import subprocess
import sys
from collections import defaultdict
from pathlib import Path

from quzhou_ip import asset_catalog, errors, pipeline, storyboard, studio_ai
from quzhou_ip.config_loader import PROJECT_ROOT
from quzhou_ip.engines import action_choreographer, xhs_carousel
from quzhou_ip.publishers import manifest


def _collect_runtime_graph() -> tuple[dict[str, Path], dict[str, set[str]]]:
    src = PROJECT_ROOT / 'src' / 'quzhou_ip'
    mod_map: dict[str, Path] = {}
    for path in sorted(src.rglob('*.py')):
        rel = path.relative_to(PROJECT_ROOT / 'src').with_suffix('')
        parts = list(rel.parts)
        if parts[-1] == '__init__':
            parts = parts[:-1]
        mod_map['.'.join(parts)] = path

    edges: dict[str, set[str]] = defaultdict(set)
    for mod, path in mod_map.items():
        tree = ast.parse(path.read_text(encoding='utf-8'))

        class Visitor(ast.NodeVisitor):
            def visit_If(self, node: ast.If) -> None:
                if isinstance(node.test, ast.Name) and node.test.id == 'TYPE_CHECKING':
                    return
                self.generic_visit(node)

            def _record(self, target: str) -> None:
                if not target.startswith('quzhou_ip'):
                    return
                resolved = target
                while resolved and resolved not in mod_map:
                    resolved = resolved.rsplit('.', 1)[0] if '.' in resolved else ''
                if resolved and resolved != mod:
                    edges[mod].add(resolved)

            def visit_Import(self, node: ast.Import) -> None:
                for alias in node.names:
                    self._record(alias.name)

            def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
                base = node.module or ''
                if node.level:
                    pkg = mod.rsplit('.', node.level)[0] if '.' in mod else mod
                    base = f'{pkg}.{base}' if base else pkg
                for alias in node.names:
                    full = f'{base}.{alias.name}' if base else alias.name
                    self._record(full if full in mod_map else base)

        Visitor().visit(tree)
    return mod_map, edges


def test_no_internal_import_cycles():
    mod_map, edges = _collect_runtime_graph()
    visited: set[str] = set()
    in_stack: set[str] = set()
    cycles: list[list[str]] = []
    stack: list[str] = []

    def dfs(node: str) -> None:
        visited.add(node)
        in_stack.add(node)
        stack.append(node)
        for nxt in sorted(edges.get(node, ())):
            if nxt in in_stack:
                cycles.append(stack[stack.index(nxt):] + [nxt])
            elif nxt not in visited:
                dfs(nxt)
        stack.pop()
        in_stack.remove(node)

    for mod in sorted(mod_map):
        if mod not in visited:
            dfs(mod)
    assert cycles == []


def test_engines_never_depend_on_upper_layers():
    mod_map, edges = _collect_runtime_graph()
    allowed_prefixes = (
        'quzhou_ip.engines.',
        'quzhou_ip.errors',
        'quzhou_ip.models',
        'quzhou_ip.config_loader',
        'quzhou_ip.asset_catalog',
    )
    violations = {
        mod: sorted(dep for dep in edges.get(mod, ()) if not dep.startswith(allowed_prefixes))
        for mod in sorted(mod_map)
        if mod.startswith('quzhou_ip.engines.')
    }
    violations = {k: v for k, v in violations.items() if v}
    assert violations == {}


def test_errors_module_has_zero_internal_dependencies():
    _, edges = _collect_runtime_graph()
    assert edges.get('quzhou_ip.errors', set()) == set()


def _imported_modules_after(target_module: str) -> set[str]:
    proc = subprocess.run(
        [
            sys.executable,
            '-c',
            f'import json, sys, {target_module}; '
            'print(json.dumps(sorted(m for m in sys.modules if m.startswith("quzhou_ip"))))',
        ],
        capture_output=True,
        text=True,
        cwd=PROJECT_ROOT,
        check=True,
    )
    import json
    return set(json.loads(proc.stdout))


def test_lightweight_layers_do_not_pull_in_render_engines():
    store_loaded = _imported_modules_after('quzhou_ip.server.store')
    assert not any(m.startswith('quzhou_ip.engines') for m in store_loaded)
    assert 'quzhou_ip.storyboard' not in store_loaded
    assert 'quzhou_ip.studio_ai' not in store_loaded

    chat_loaded = _imported_modules_after('quzhou_ip.studio_chat')
    assert not any(m.startswith('quzhou_ip.engines') for m in chat_loaded)
    assert 'quzhou_ip.storyboard' not in chat_loaded
    assert 'quzhou_ip.studio_ai' not in chat_loaded

    lipsync_loaded = _imported_modules_after('quzhou_ip.engines.cloud_lipsync')
    assert 'quzhou_ip.engines.tts_engine' not in lipsync_loaded
    assert 'quzhou_ip.studio_ai' not in lipsync_loaded

    render_loaded = _imported_modules_after('quzhou_ip.chat_render')
    assert 'quzhou_ip.pipeline' not in render_loaded
    assert 'quzhou_ip.storyboard' not in render_loaded


def test_compatibility_reexports_preserve_identity():
    assert studio_ai.ServiceError is errors.ServiceError
    assert storyboard.ServiceError is errors.ServiceError
    assert storyboard.ShotEdit is asset_catalog.ShotEdit
    assert storyboard.library is asset_catalog.library
    assert storyboard.split_lines is asset_catalog.split_lines
    assert storyboard.read_board is asset_catalog.read_board
    assert xhs_carousel.load_carousel_slides is asset_catalog.load_carousel_slides
    assert action_choreographer.ActionClipSpec is asset_catalog.ActionClipSpec
    assert action_choreographer.resolve_action_clips is asset_catalog.resolve_action_clips
    assert pipeline.resolve_portrait_path is asset_catalog.resolve_portrait_path
    assert pipeline.resolve_base_video_path is asset_catalog.resolve_base_video_path
    assert pipeline._render_dashboard_html is manifest.render_dashboard_html
