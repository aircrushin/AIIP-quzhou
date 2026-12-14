import json
from typing import get_args

import httpx
import pytest
import yaml

from quzhou_ip import content_generator, studio_ai, studio_chat
from quzhou_ip.config_loader import PROJECT_ROOT, load_platforms
from quzhou_ip.marketing import marketing_brief


@pytest.mark.parametrize('name', ['quzhou-strategy', 'quzhou-social', 'quzhou-experiment'])
def test_skill_manifest(name):
    path = PROJECT_ROOT / '.claude' / 'skills' / name / 'SKILL.md'
    prefix, metadata, body = path.read_text(encoding='utf-8').split('---', 2)
    skill = yaml.safe_load(metadata)
    assert not prefix and skill['name'] == name and skill['description'] and body.strip()


def test_platform_rules_are_scoped():
    for key, platform in load_platforms(PROJECT_ROOT).items():
        brief = marketing_brief([key])
        assert platform['label'] + '：' in brief
        assert brief == marketing_brief([key, key])


@pytest.mark.parametrize('mode', ['sandbox', 'workspace-ro', 'workspace-write'])
def test_reviewed_prompt_has_only_selected_video_guidance(mode):
    req = studio_chat.ChatRequest(provider='codex', mode=mode, message='小礼带我看水亭门', platform='xiaohongshu')
    prompt = studio_chat.preview(req, PROJECT_ROOT)['prompt']
    rules, context = prompt.split('\n', 1)
    assert '可收藏' in rules and '前三秒' not in rules
    if mode == 'sandbox':
        assert '小礼' not in prompt and '衢有礼' not in prompt
    assert json.loads(context)['平台'] == '小红书'


def test_offline_channels_share_footage_not_openings():
    openings, endings = set(), set()
    platforms = get_args(studio_chat.VideoPlatform)
    for key in platforms:
        req = studio_chat.ChatRequest(provider='local', platform=key, message='水亭门')
        draft = studio_chat.Draft.model_validate(studio_chat.plan(req, PROJECT_ROOT)['draft'])
        assert '水亭门' in draft.shots[0].text
        assert all(6 <= len(shot.text) <= 40 for shot in (draft.shots[0], draft.shots[-1]))
        openings.add(draft.shots[0].text)
        endings.add(draft.shots[-1].text)
    assert len(openings) == len(endings) == len(platforms)


def test_studio_and_cli_apply_same_selected_channels(monkeypatch):
    prompts = []
    channels = ['douyin', 'wechat_mp']

    def complete(cfg, prompt):
        prompts.append(prompt)
        return prompt.split('草稿：', 1)[1].split('\n', 1)[0]

    monkeypatch.setattr(studio_ai, '_complete', complete)
    content_generator.generate_campaign_pack(selected_platforms=channels, studio_ai=studio_ai.StudioAI(openrouter_key='test'))

    def post(url, **kwargs):
        prompts.append(kwargs['json']['messages'][0]['content'])
        return httpx.Response(200, request=httpx.Request('POST', url),
                              json={'choices': [{'message': {'content': '{}'}}]})

    monkeypatch.setattr(httpx, 'post', post)
    monkeypatch.setenv('OPENAI_API_KEY', 'test')
    monkeypatch.setattr(content_generator, 'load_runtime', lambda **kw: {'llm': {'mode': 'openai_compatible'}})
    content_generator.generate_campaign_pack(selected_platforms=channels)
    assert len(prompts) == 2
    for prompt in prompts:
        assert '前三秒' in prompt and '行前核对项' in prompt and '小红书：' not in prompt
