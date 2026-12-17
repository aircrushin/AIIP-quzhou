from __future__ import annotations

import json

import httpx
import pytest
from pydantic import SecretStr

from quzhou_ip import live_highlight_ai as ai
from quzhou_ip.live_slicer import (
    _apply_ai_judgement,
    _candidates_for_ai,
    parse_ai_config,
    rerank_with_ai,
)
from quzhou_ip.studio_ai import StudioAI

KEY = "sk-or-v1-test"
API = "https://openrouter.ai/api/v1"


def _cfg(**overrides) -> StudioAI:
    values = {"copy_provider": "openrouter", "copy_key": SecretStr(KEY), "copy_api": API, "copy_model": ""}
    values.update(overrides)
    return StudioAI(**values)


def _cand(idx: int, score: int, start_ms: int, category: str = "夜游机位", title: str = "规则标题") -> dict:
    return {
        "start_ms": start_ms,
        "end_ms": start_ms + 12_000,
        "score": score,
        "score_breakdown": {"hook": 10, "tourism": 10, "rhythm": 10, "engagement": 10},
        "category": category,
        "hook_title": title,
        "subtitle_preview": f"片段{idx}：水亭门夜游机位退三步",
        "reason": "规则理由",
        "suggested_platform": "xiaohongshu",
        "hashtags": ["#水亭门夜游", "#衢有礼"],
        "copy_caption": "旧文案",
        "cover_time_ms": start_ms + 5_000,
    }


@pytest.mark.parametrize(
    "key,api,model,reason",
    [
        ("", API, "", "密钥"),
        (KEY, "https://evil.example.com/v1", "", "OpenRouter"),
        (KEY, "http://openrouter.ai/api/v1", "", "OpenRouter"),
        (KEY, API, "not-a-model", "模型"),
    ],
)
def test_resolve_target_rejects_unsafe_inputs(key: str, api: str, model: str, reason: str) -> None:
    with pytest.raises(ai.LiveHighlightAIError, match=reason):
        ai.resolve_target("openrouter", key, api, model)


def test_resolve_target_defaults_model_and_returns_clean_base() -> None:
    base, key, model = ai.resolve_target("openrouter", KEY, API + "/", "  ")
    assert (base, key, model) == (API, KEY, ai.DEFAULT_MODEL)
    assert ai.DEFAULT_MODEL == "z-ai/glm-5.3-flash"


def test_parse_ai_config_requires_openrouter_key_and_pins_url() -> None:
    with pytest.raises(ValueError, match="OpenRouter"):
        parse_ai_config({"copy_provider": "openai", "copy_key": KEY, "copy_api": API})
    with pytest.raises(ValueError, match="密钥"):
        parse_ai_config({"copy_provider": "openrouter", "copy_api": API})
    cfg = parse_ai_config({"copy_provider": "openrouter", "copy_key": KEY, "copy_api": API + "/", "copy_model": ""})
    assert cfg.copy_api == API
    assert cfg.copy_model == ai.DEFAULT_MODEL


def test_normalize_windows_validates_ranges_and_drops_unknown_ids() -> None:
    candidates = [_cand(0, 80, 0), _cand(1, 70, 20_000)]
    parsed = {
        "windows": [
            {"id": 0, "score": 120, "hook": 40, "tourism": 40, "rhythm": 30, "engagement": 30,
             "category": "不存在的分类", "title": "「水亭门夜游机位！退三步封神」", "reason": " 好 " * 200},
            {"id": 7, "score": 90},
            {"id": 1, "hook": 20, "tourism": 20, "rhythm": 10, "engagement": 5,
             "category": "鲜辣种草", "title": "", "complete": False},
            {"id": 1, "score": 10},
        ]
    }
    judged = ai.normalize_windows(parsed, candidates)
    assert set(judged) == {0, 1}
    first = judged[0]
    assert first["score"] == 100
    assert first["breakdown"] == {"hook": 30, "tourism": 35, "rhythm": 20, "engagement": 15}
    assert first["category"] == "夜游机位"  # unknown category falls back to the rule category
    assert first["title"] == "水亭门夜游机位！退三步封神"
    assert len(first["reason"]) <= 160
    assert judged[1]["score"] == 55  # falls back to the sum of parts
    assert judged[1]["category"] == "鲜辣种草"
    assert judged[1]["title"] == "规则标题"
    assert judged[1]["complete"] is False


def test_normalize_windows_rejects_missing_or_empty_windows() -> None:
    with pytest.raises(ai.LiveHighlightAIError):
        ai.normalize_windows({"windows": "nope"}, [_cand(0, 80, 0)])
    with pytest.raises(ai.LiveHighlightAIError):
        ai.normalize_windows({"windows": [{"id": 0, "score": 0}]}, [_cand(0, 80, 0)])


def test_extract_json_accepts_fenced_and_wrapped_output() -> None:
    assert ai._extract_json('```json\n{"windows": []}\n```') == {"windows": []}
    assert ai._extract_json('结果如下：{"windows": []} 完毕') == {"windows": []}
    with pytest.raises(ai.LiveHighlightAIError):
        ai._extract_json("抱歉，我无法完成")


def test_build_messages_carries_title_text_and_json_contract() -> None:
    messages = ai.build_messages("水亭门夜游直播", [_cand(0, 80, 0), _cand(1, 70, 20_000)])
    assert messages[0]["role"] == "system"
    assert "鲜辣种草" in messages[0]["content"]
    user = messages[1]["content"]
    assert "水亭门夜游直播" in user
    assert '"id": 1' in user
    assert "共 2 个候选片段" in user


def test_judge_windows_sends_request_and_returns_usage(monkeypatch: pytest.MonkeyPatch) -> None:
    captured: dict = {}

    def fake_post(url, timeout, headers, json):  # noqa: A002 - mirror httpx signature
        captured.update(url=url, timeout=timeout, headers=headers, body=json)
        return _reply_response([{"id": 0, "score": 91, "hook": 27, "tourism": 30, "rhythm": 20, "engagement": 14,
                                 "category": "夜游机位", "title": "水亭门夜游机位！退三步封神", "reason": "独立成片，钩子强"}])

    monkeypatch.setattr(ai.httpx, "post", fake_post)
    outcome = ai.judge_windows(_cfg(), "水亭门夜游直播", [_cand(0, 80, 0)], timeout=30)
    assert captured["url"] == f"{API}/chat/completions"
    assert captured["headers"]["Authorization"] == f"Bearer {KEY}"
    assert captured["body"]["response_format"] == {"type": "json_object"}
    assert captured["body"]["model"] == "z-ai/glm-5.3-flash"
    assert captured["body"]["max_tokens"] == ai.MAX_OUTPUT_TOKENS
    assert captured["body"]["reasoning"] == {"effort": "low", "exclude": True}
    assert outcome["judged"][0]["score"] == 91
    assert outcome["usage"]["prompt_tokens"] == 1200


def _reply_response(windows: list[dict], finish_reason: str = "stop", content: str | None = None) -> httpx.Response:
    body = {"choices": [{"message": {"content": content if content is not None else json.dumps({"windows": windows}, ensure_ascii=False)},
                         "finish_reason": finish_reason}],
            "usage": {"prompt_tokens": 1200, "completion_tokens": 300}}
    return httpx.Response(200, json=body, request=httpx.Request("POST", f"{API}/chat/completions"))


def test_judge_windows_retries_once_when_upstream_truncates(monkeypatch: pytest.MonkeyPatch) -> None:
    replies = iter([
        _reply_response([], finish_reason="length", content='{"windows":[{"id":0,'),
        _reply_response([{"id": 0, "score": 88, "hook": 26, "tourism": 30, "rhythm": 19, "engagement": 13,
                          "category": "夜游机位", "title": "退三步封神", "reason": "机位信息具体"}]),
    ])
    calls: list[dict] = []

    def fake_post(url, timeout, headers, json):  # noqa: A002 - mirror httpx signature
        calls.append(json)
        return next(replies)

    monkeypatch.setattr(ai.httpx, "post", fake_post)
    outcome = ai.judge_windows(_cfg(), "t", [_cand(0, 80, 0)])
    assert len(calls) == 2
    assert outcome["judged"][0]["score"] == 88


def test_judge_windows_reports_truncation_when_every_attempt_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[int] = []

    def fake_post(*args, **kwargs):
        calls.append(1)
        return _reply_response([], finish_reason="length", content="")

    monkeypatch.setattr(ai.httpx, "post", fake_post)
    with pytest.raises(ai.LiveHighlightAIError, match="截断"):
        ai.judge_windows(_cfg(), "t", [_cand(0, 80, 0)])
    assert len(calls) == 2


@pytest.mark.parametrize(
    "status,reason",
    [(401, "密钥"), (402, "余额"), (429, "频繁"), (500, "HTTP 500")],
)
def test_judge_windows_maps_http_errors(monkeypatch: pytest.MonkeyPatch, status: int, reason: str) -> None:
    monkeypatch.setattr(
        ai.httpx, "post",
        lambda *args, **kwargs: httpx.Response(status, request=httpx.Request("POST", f"{API}/chat/completions")),
    )
    with pytest.raises(ai.LiveHighlightAIError, match=reason):
        ai.judge_windows(_cfg(), "t", [_cand(0, 80, 0)])


def test_judge_windows_maps_transport_errors(monkeypatch: pytest.MonkeyPatch) -> None:
    def boom(*args, **kwargs):
        raise httpx.ConnectError("down")

    monkeypatch.setattr(ai.httpx, "post", boom)
    with pytest.raises(ai.LiveHighlightAIError, match="无法连接"):
        ai.judge_windows(_cfg(), "t", [_cand(0, 80, 0)])


def test_candidates_for_ai_covers_every_chapter_with_best_rules() -> None:
    candidates = []
    for chapter in range(4):
        for rank in range(10):
            candidates.append(_cand(chapter * 10 + rank, 60 + rank, chapter * 30_000 + rank * 1_000))
    picked = _candidates_for_ai(candidates, duration_ms=120_000, top_per_chapter=3)
    assert len(picked) == 12
    by_chapter: dict[int, int] = {}
    for cand in picked:
        by_chapter.setdefault(cand["start_ms"] // 30_000, 0)
        by_chapter[cand["start_ms"] // 30_000] += 1
    assert by_chapter == {0: 3, 1: 3, 2: 3, 3: 3}
    assert all(cand["score"] >= 67 for cand in picked)  # only the top-3 rule scores per chapter


def test_candidates_for_ai_returns_all_when_small() -> None:
    candidates = [_cand(0, 80, 0), _cand(1, 70, 20_000)]
    assert _candidates_for_ai(candidates, duration_ms=56_000) == candidates


def test_apply_ai_judgement_blends_scores_and_rewrites_copy() -> None:
    cand = _cand(0, 60, 0)
    _apply_ai_judgement(cand, {
        "score": 95, "breakdown": {"hook": 28, "tourism": 32, "rhythm": 20, "engagement": 15},
        "category": "鲜辣种草", "title": "衢州鸭头千万别乱点！微辣配双柚汁", "reason": "独立成片，避坑钩子强", "complete": True,
    })
    assert cand["rule_score"] == 60
    assert cand["ai_score"] == 95
    assert cand["score"] == ai.blend_score(60, 95) == 83
    assert cand["score_breakdown"]["tourism"] == 32
    assert cand["category"] == "鲜辣种草"
    assert cand["suggested_platform"] == "douyin"
    assert any("#衢州鲜辣美食" == tag for tag in cand["hashtags"])
    assert cand["hook_title"] == "衢州鸭头千万别乱点！微辣配双柚汁"
    assert cand["reason"] == "独立成片，避坑钩子强"
    assert cand["copy_caption"].startswith("衢州鸭头千万别乱点！微辣配双柚汁\n")
    assert "AI数字人辅助生成" in cand["copy_caption"]
    assert "raw_total" not in cand


def test_apply_ai_judgement_keeps_rule_breakdown_for_incomplete_window() -> None:
    cand = _cand(0, 60, 0)
    before = dict(cand["score_breakdown"])
    _apply_ai_judgement(cand, {
        "score": 40, "breakdown": {"hook": 5, "tourism": 10, "rhythm": 5, "engagement": 5},
        "category": "夜游机位", "title": "", "reason": "", "complete": False,
    })
    assert cand["score_breakdown"] == before
    assert cand["hook_title"] == "规则标题"
    assert cand["reason"] == "规则理由"
    assert cand["score"] == ai.blend_score(60, 40) == 47


def test_rerank_with_ai_falls_back_on_error(monkeypatch: pytest.MonkeyPatch) -> None:
    def boom(*args, **kwargs):
        raise ai.LiveHighlightAIError("大模型请求过于频繁，请稍后重试。")

    monkeypatch.setattr(ai.httpx, "post", boom)
    candidates = [_cand(0, 80, 0)]
    status = rerank_with_ai(candidates, 56_000, "t", _cfg())
    assert status["status"] == "rules"
    assert "频繁" in status["error"]
    assert "ai_score" not in candidates[0]


def test_rerank_with_ai_applies_model_scores(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        ai.httpx, "post",
        lambda *args, **kwargs: _reply_response([{"id": 0, "score": 95, "hook": 28, "tourism": 32, "rhythm": 20,
                                                  "engagement": 15, "category": "夜游机位", "title": "水亭门夜游机位！退三步封神",
                                                  "reason": "机位信息具体", "complete": True}]),
    )
    candidates = [_cand(0, 80, 0)]
    status = rerank_with_ai(candidates, 56_000, "t", _cfg())
    assert status == {"status": "model", "model": "z-ai/glm-5.3-flash", "scored": 1, "error": ""}
    assert candidates[0]["ai_score"] == 95
    assert candidates[0]["score"] == ai.blend_score(80, 95) == 90
