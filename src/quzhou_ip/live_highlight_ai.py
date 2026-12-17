"""Optional LLM reranking for live-slicer highlight windows (OpenRouter, OpenAI-compatible).

The slicer keeps its offline keyword scorer as the baseline. When the operator configures a
copy model in Studio settings, this module asks the model to judge every candidate window in one
batch, and the caller blends the model score with the rule score. Any failure (missing key, bad
URL, timeout, invalid JSON) raises ``LiveHighlightAIError`` so the caller can fall back to rules.
"""
from __future__ import annotations

import json
import re
from typing import Any
from urllib.parse import urlsplit

import httpx

DEFAULT_MODEL = "z-ai/glm-5.3-flash"
OPENROUTER_HOST = "openrouter.ai"
OPENROUTER_API = "https://openrouter.ai/api/v1"
MAX_CANDIDATES = 120
MAX_WINDOW_CHARS = 600
MODEL_WEIGHT = 0.65  # model score share in the blended final score
MAX_OUTPUT_TOKENS = 16384

CATEGORY_NAMES = ("鲜辣种草", "夜游机位", "南孔围棋", "避坑攻略", "互动高光")

SYSTEM_PROMPT = (
    "你是衢州文旅短视频运营的切片选品专家。直播回放会被切成竖屏引流短视频，"
    "发布到抖音、小红书、视频号。你要逐条判断口播片段能否独立成片并带来完播、收藏或评论。\n"
    "评判标准：\n"
    "1. 独立成片：离开上下文也能听懂，有完整的起承转合，不以半句话开头或结尾。\n"
    "2. 钩子：开头有吸引停留的疑问、反差、提醒或利益点；纯寒暄、纯过渡、纯念稿低分。\n"
    "3. 文旅价值：包含具体、可执行、可搜索的衢州信息（地点、美食、机位、路线、避坑、故事）。\n"
    "4. 互动：自然引导评论、收藏、转发或追问。\n"
    "评分区间：90-100 可做爆款主切片；80-89 优质切片；70-79 可用需打磨；60-69 一般；低于 60 不建议切片。\n"
    "标题要像真实爆款短视频标题：不超过 16 个汉字，口语化，可用一个感叹号或问号，"
    "必须来自片段原文信息，不得编造价格、时间、地名或数据。\n"
    "分类只能从以下选择：" + "、".join(CATEGORY_NAMES) + "。\n"
    "只输出 JSON，不要输出解释文字。"
)


class LiveHighlightAIError(Exception):
    """Raised when the LLM reranking cannot be used; callers fall back to rule scoring."""


def resolve_target(provider: Any, key: Any, api: str, model: str) -> tuple[str, str, str]:
    """Return (base_api, key, model), validating inputs before any network access."""
    if not str(key or "").strip():
        raise LiveHighlightAIError("未配置大模型密钥。")
    base = str(api or "").strip().rstrip("/")
    parts = urlsplit(base)
    if parts.scheme != "https" or parts.hostname != OPENROUTER_HOST or parts.port or parts.query:
        raise LiveHighlightAIError("请先在设置中选择 OpenRouter 并核对服务地址。")
    chosen = str(model or "").strip() or DEFAULT_MODEL
    if not re.fullmatch(r"[\w.~:@-]+/[\w.~:@-]+", chosen, re.ASCII):
        raise LiveHighlightAIError("模型 ID 格式无效。")
    return base, str(key).strip(), chosen


def _window_payload(candidates: list[dict[str, Any]]) -> list[dict[str, Any]]:
    rows = []
    for idx, cand in enumerate(candidates[:MAX_CANDIDATES]):
        text = re.sub(r"\s+", " ", str(cand.get("subtitle_preview") or "")).strip()
        rows.append(
            {
                "id": idx,
                "time": f"{int(cand['start_ms']) // 1000}-{int(cand['end_ms']) // 1000}s",
                "rule_category": str(cand.get("category") or ""),
                "text": text[:MAX_WINDOW_CHARS],
            }
        )
    return rows


def build_messages(title: str, candidates: list[dict[str, Any]]) -> list[dict[str, str]]:
    rows = _window_payload(candidates)
    user = (
        f"直播回放标题：{title or '（未命名）'}\n"
        f"共 {len(rows)} 个候选片段，请逐条评分。输出格式：\n"
        '{"windows":[{"id":0,"score":86,"hook":24,"tourism":26,"rhythm":14,"engagement":10,'
        '"complete":true,"category":"夜游机位","title":"水亭门夜游机位！退三步封神",'
        '"reason":"一句话说明为什么能切"}]}\n'
        "hook 0-30、tourism 0-35、rhythm 0-20、engagement 0-15，四项相加约等于 score。"
        "每个 id 必须恰好出现一次。\n"
        "候选片段：\n" + json.dumps(rows, ensure_ascii=False)
    )
    return [{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": user}]


def _extract_json(content: str) -> dict[str, Any]:
    text = content.strip()
    fence = re.search(r"```(?:json)?\s*(.*?)```", text, re.S)
    if fence:
        text = fence.group(1).strip()
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError:
        start, end = text.find("{"), text.rfind("}")
        if start < 0 or end <= start:
            raise LiveHighlightAIError("大模型未返回 JSON 结果。") from None
        try:
            parsed = json.loads(text[start : end + 1])
        except json.JSONDecodeError:
            raise LiveHighlightAIError("大模型返回的 JSON 无法解析。") from None
    if not isinstance(parsed, dict):
        raise LiveHighlightAIError("大模型返回的 JSON 结构无效。")
    return parsed


def _as_int(value: Any, low: int, high: int, default: int) -> int:
    try:
        number = int(round(float(value)))
    except (TypeError, ValueError):
        return default
    return max(low, min(high, number))


def _clean_title(value: Any, fallback: str) -> str:
    title = re.sub(r"\s+", "", str(value or ""))
    title = re.sub(r"^[#＃「」“”\"'【】\s]+|[「」“”\"'【】\s]+$", "", title)
    if not title:
        return fallback
    return title[:16]


def normalize_windows(parsed: dict[str, Any], candidates: list[dict[str, Any]]) -> dict[int, dict[str, Any]]:
    """Map candidate index -> validated model judgement. Unknown ids are dropped."""
    raw_windows = parsed.get("windows")
    if not isinstance(raw_windows, list):
        raise LiveHighlightAIError("大模型结果缺少 windows 列表。")
    total = min(len(candidates), MAX_CANDIDATES)
    judged: dict[int, dict[str, Any]] = {}
    for item in raw_windows:
        if not isinstance(item, dict):
            continue
        try:
            idx = int(item.get("id"))
        except (TypeError, ValueError):
            continue
        if not 0 <= idx < total or idx in judged:
            continue
        hook = _as_int(item.get("hook"), 0, 30, 0)
        tourism = _as_int(item.get("tourism"), 0, 35, 0)
        rhythm = _as_int(item.get("rhythm"), 0, 20, 0)
        engagement = _as_int(item.get("engagement"), 0, 15, 0)
        parts_total = hook + tourism + rhythm + engagement
        score = _as_int(item.get("score"), 0, 100, parts_total)
        if score <= 0:
            score = parts_total
        if score <= 0:
            continue
        category = str(item.get("category") or "").strip()
        if category not in CATEGORY_NAMES:
            category = str(candidates[idx].get("category") or "")
        judged[idx] = {
            "score": max(0, min(100, score)),
            "breakdown": {"hook": hook, "tourism": tourism, "rhythm": rhythm, "engagement": engagement},
            "category": category,
            "title": _clean_title(item.get("title"), str(candidates[idx].get("hook_title") or "")),
            "reason": re.sub(r"\s+", " ", str(item.get("reason") or "")).strip()[:160],
            "complete": item.get("complete") is not False,
        }
    if not judged:
        raise LiveHighlightAIError("大模型没有给出任何有效评分。")
    return judged


def _post(cfg: Any, messages: list[dict[str, str]], model: str, timeout: float) -> tuple[dict[str, Any], str]:
    """POST one chat completion; returns (decoded JSON, model actually used)."""
    provider = str(getattr(cfg, "copy_provider", "") or "")
    if provider != "openrouter":
        raise LiveHighlightAIError("AI 高光复评目前仅支持 OpenRouter。")
    key = cfg.copy_key.get_secret_value() if hasattr(cfg.copy_key, "get_secret_value") else str(cfg.copy_key)
    api = str(getattr(cfg, "copy_api", "") or "")
    base, key, model = resolve_target(provider, key, api, str(getattr(cfg, "copy_model", "") or "") or model)
    body = {
        "model": model,
        "messages": messages,
        "temperature": 0.2,
        "max_tokens": MAX_OUTPUT_TOKENS,
        # OpenRouter may route to reasoning-heavy upstreams; without this cap their hidden
        # reasoning can eat the whole budget and leave the JSON truncated or empty.
        "reasoning": {"effort": "low", "exclude": True},
        "response_format": {"type": "json_object"},
    }
    headers = {"Authorization": f"Bearer {key}", "HTTP-Referer": "http://localhost", "X-Title": "Quzhou Studio Live Slicer"}
    try:
        response = httpx.post(f"{base}/chat/completions", timeout=timeout, headers=headers, json=body)
    except httpx.TimeoutException:
        raise LiveHighlightAIError("大模型评分超时，已改用本地规则评分。") from None
    except httpx.HTTPError:
        raise LiveHighlightAIError("无法连接大模型服务，已改用本地规则评分。") from None
    if response.status_code == 401:
        raise LiveHighlightAIError("大模型密钥无效或已过期。")
    if response.status_code == 402:
        raise LiveHighlightAIError("大模型账户余额不足。")
    if response.status_code == 429:
        raise LiveHighlightAIError("大模型请求过于频繁，请稍后重试。")
    try:
        response.raise_for_status()
        return response.json(), model
    except (httpx.HTTPStatusError, ValueError):
        raise LiveHighlightAIError(f"大模型请求失败（HTTP {response.status_code}）。") from None


def judge_windows(
    cfg: Any,
    title: str,
    candidates: list[dict[str, Any]],
    *,
    timeout: float = 60.0,
) -> dict[str, Any]:
    """Ask the configured LLM to score every candidate. Raises LiveHighlightAIError on any failure."""
    if not candidates:
        raise LiveHighlightAIError("没有可评分的候选片段。")
    messages = build_messages(title, candidates)
    error: LiveHighlightAIError | None = None
    # OpenRouter may route a reasoning-heavy upstream that exhausts its budget and returns
    # nothing usable; the retry is usually served by a different provider.
    for _attempt in range(2):
        data, model = _post(cfg, messages, DEFAULT_MODEL, timeout)
        try:
            choice = data["choices"][0]
            content = choice["message"]["content"]
        except (KeyError, IndexError, TypeError):
            error = LiveHighlightAIError("大模型返回内容为空。")
            continue
        if not isinstance(content, str) or not content.strip():
            truncated = choice.get("finish_reason") == "length"
            error = LiveHighlightAIError("大模型输出被截断（token 预算耗尽）。" if truncated else "大模型返回内容为空。")
            continue
        try:
            judged = normalize_windows(_extract_json(content), candidates)
        except LiveHighlightAIError as exc:
            if choice.get("finish_reason") != "length":
                raise
            error = LiveHighlightAIError("大模型输出被截断（token 预算耗尽）。")
            error.__cause__ = exc
            continue
        usage = data.get("usage") if isinstance(data.get("usage"), dict) else {}
        return {"judged": judged, "model": model, "usage": usage}
    raise error or LiveHighlightAIError("大模型返回内容为空。")


def blend_score(rule_score: int, model_score: int) -> int:
    blended = MODEL_WEIGHT * model_score + (1 - MODEL_WEIGHT) * rule_score
    return max(0, min(100, int(round(blended))))
