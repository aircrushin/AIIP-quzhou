import json

import pytest
from pydantic import ValidationError

from quzhou_ip import local_harness, studio_chat, studio_skills
from quzhou_ip.config_loader import PROJECT_ROOT
from quzhou_ip.studio_ai import ServiceError


@pytest.mark.parametrize('message,skill,marker', [
    ('水亭门一周选题', 'strategy', '三阶段推广'),
    ('水亭门种草文案', 'social', '#衢有礼'),
    ('水亭门首句 A/B 测试', 'experiment', '起播数'),
])
def test_local_templates_and_manual_override(message, skill, marker):
    req = studio_chat.ChatRequest(provider='local', platform='douyin', message=message)
    result = studio_chat.plan(req, PROJECT_ROOT)
    assert result['skill'] == skill and result['draft'] is None and marker in result['reply']
    manual = req.model_copy(update={'skill': 'storyboard'})
    assert studio_chat.plan(manual, PROJECT_ROOT)['draft']['shots']
    assert studio_skills.resolve_skill('auto', '逐字：' + message) == 'storyboard'


@pytest.mark.parametrize('skill,marker', [('strategy', '候选及取舍'), ('social', '发布前校对'), ('experiment', '可证伪假设')])
def test_online_skill_review_and_draft_protection(monkeypatch, skill, marker):
    req = studio_chat.ChatRequest(provider='codex', platform='douyin', message='小礼带我逛水亭门', skill=skill)
    payload = studio_chat.preview(req, PROJECT_ROOT)
    prompt = payload['prompt']
    assert payload['skill'] == skill and marker in prompt
    assert payload['mode'] == 'sandbox' and 'workspace' not in payload and 'session_id' not in payload
    assert all(token not in prompt for token in ('小礼', '衢有礼', '.claude/', 'config/', 'src/', 'knowledge/'))
    assert json.loads(prompt.split('\n', 1)[1])['本轮用户要求'].startswith('[昵称]')
    with pytest.raises(ServiceError, match='预览'):
        studio_chat.prepare_stream(req.model_copy(update={'skill': 'storyboard'}), PROJECT_ROOT,
                                   reviewed=payload['fingerprint'])
    raw = {'reply': '[昵称]的方案', 'title': '不应入轨',
           'shots': [{'text': '一起看看水亭门。', 'scene': '水亭门', 'action': '作揖'}]}
    monkeypatch.setattr(local_harness, 'ask', lambda *args: raw)
    monkeypatch.setattr(local_harness, 'stream', lambda *args, **kw: (raw, {}))
    result = studio_chat.plan(req, PROJECT_ROOT, reviewed=payload['fingerprint'])
    args = studio_chat.prepare_stream(req, PROJECT_ROOT, reviewed=payload['fingerprint'])
    for reply in (result, studio_chat.run_stream(req, PROJECT_ROOT, *args)):
        assert reply['draft'] is None and reply['skill'] == skill and reply['reply'] == '小礼的方案'


def test_marketing_skills_cannot_inherit_write_mode(monkeypatch):
    req = studio_chat.ChatRequest(provider='codex', platform='douyin', message='排一周选题',
                                  skill='strategy', mode='workspace-write', session_id='native-session-42')
    outbound = studio_chat.preview(req, PROJECT_ROOT)
    assert outbound['mode'] == 'sandbox'
    assert 'workspace' not in outbound and 'session_id' not in outbound

    def ask(provider, prompt, schema, **kwargs):
        assert not kwargs
        return {'reply': '建议', 'title': '', 'shots': []}

    monkeypatch.setattr(local_harness, 'ask', ask)
    monkeypatch.setattr(local_harness, 'stream', lambda p, prompt, schema, on_event, cancel_event: (ask(p, prompt, schema), {}))
    reviewed = outbound['fingerprint']
    assert studio_chat.plan(req, PROJECT_ROOT, reviewed=reviewed)['skill'] == 'strategy'
    assert studio_chat.run_stream(req, PROJECT_ROOT, *studio_chat.prepare_stream(req, PROJECT_ROOT, reviewed=reviewed))['skill'] == 'strategy'


def test_invalid_or_missing_skill(tmp_path):
    with pytest.raises(ValidationError):
        studio_chat.ChatRequest(provider='local', platform='douyin', message='你好', skill='unknown')
    with pytest.raises(ServiceError, match='无法读取'):
        studio_skills.instructions('social', tmp_path)
