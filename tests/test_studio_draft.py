from pathlib import Path
import json

import pytest

from quzhou_ip import pipeline, studio_ai, studio_draft
from quzhou_ip.config_loader import PROJECT_ROOT
from quzhou_ip.studio_ai import ServiceError


def sample():
    return studio_draft.plan({'draft': {'custom_brief': '水亭门夜游，分你半块烤饼'}}, PROJECT_ROOT)


def test_only_target_is_sent_and_rewritten(monkeypatch):
    draft = sample()
    draft['scripts']['douyin']['title'] = '手改的抖音标题'
    patch = dict(draft['scripts']['xiaohongshu'], title='分你半块烤饼')

    def complete(cfg, prompt):
        assert '手改的抖音标题' not in prompt
        assert '更亲切' in prompt
        return json.dumps({'xiaohongshu': patch})

    monkeypatch.setattr(studio_ai, '_complete', complete)
    monkeypatch.setattr(studio_ai.StudioAI, 'copy_target', lambda self: None)
    result = studio_draft.plan({'draft': draft, 'ai': {'copy_provider': 'openrouter'},
                                'instruction': '更亲切', 'targets': ['xiaohongshu']}, PROJECT_ROOT)
    assert result['scripts'] == {**draft['scripts'], 'xiaohongshu': patch}


def test_approved_pack_delivery(tmp_path: Path, monkeypatch):
    draft = sample()
    draft['scripts']['douyin'].update(title='手改标题', spoken_script='分你半块。', cover_headline='尝一口')
    draft['scripts']['wechat_mp']['caption_body'] = '第一段\n\n第二段'
    approved = studio_draft.prepare(draft, PROJECT_ROOT, final=True)
    runtime = pipeline.load_runtime(root=PROJECT_ROOT)
    runtime['project']['output_root'] = str(tmp_path)
    monkeypatch.setattr(pipeline, 'load_runtime', lambda **kwargs: runtime)
    monkeypatch.setattr(pipeline, 'generate_campaign_pack', lambda **kwargs: pytest.fail('重复起稿'))
    covers = {}

    def cover(script, output_png, **kwargs):
        covers[script.platform] = script.cover_headline
        output_png.touch()

    monkeypatch.setattr(pipeline, 'render_platform_cover', cover)
    pipeline.run_campaign(approved_pack=approved, skip_video=True)
    saved = json.loads((tmp_path / approved.campaign_id / 'campaign_pack.json').read_text())
    assert len(saved['scripts']) == 6 and covers['douyin'] == '尝一口'
    for key, copy in draft['scripts'].items():
        assert {f: saved['scripts'][key][f] for f in copy} == copy


def test_partial_or_invalid_draft_is_not_generated():
    draft = sample()
    with pytest.raises(ServiceError):
        studio_draft.prepare({**draft, 'campaign_id': 'custom'}, PROJECT_ROOT, final=True)
    del draft['scripts']['weibo']
    with pytest.raises(ServiceError):
        studio_draft.prepare(draft, PROJECT_ROOT, final=True)
