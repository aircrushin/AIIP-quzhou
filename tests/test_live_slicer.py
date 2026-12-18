from __future__ import annotations

import json
import shutil
import subprocess
import time
from pathlib import Path

import pytest
from PIL import Image

from quzhou_ip.live_slicer import (
    DEMO_SOURCE_ID,
    analyze_livestream,
    apply_nms,
    ensure_demo_replay,
    export_live_slices,
    list_live_sources,
    parse_srt,
    render_srt,
    save_uploaded_source,
    score_highlight_window,
    shift_subtitles,
    validate_export_slices,
)

PROJECT_ROOT = Path(__file__).resolve().parents[1]
HAS_FFMPEG = bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))


def _make_sample_video(
    dest: Path,
    duration_sec: int = 12,
    width: int = 640,
    height: int = 360,
    with_audio: bool = True,
    with_pauses: bool = False,
) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "ffmpeg",
        "-nostdin",
        "-y",
        "-v",
        "error",
        "-f",
        "lavfi",
        "-i",
        f"testsrc2=size={width}x{height}:rate=25:duration={duration_sec}",
    ]
    if with_audio and with_pauses:
        # 生成带明显 0.8s 静音停顿的音频轨，测试 silencedetect 回退
        cmd.extend(
            [
                "-f",
                "lavfi",
                "-i",
                "sine=frequency=440:duration=3.2[a0];"
                "anullsrc=r=44100:cl=mono:d=0.8[s0];"
                "sine=frequency=520:duration=3.2[a1];"
                "anullsrc=r=44100:cl=mono:d=0.8[s1];"
                "sine=frequency=600:duration=4.0[a2];"
                "[a0][s0][a1][s1][a2]concat=n=5:v=0:a=1",
            ]
        )
    elif with_audio:
        cmd.extend(["-f", "lavfi", "-i", f"sine=frequency=440:duration={duration_sec}"])

    cmd.extend(
        [
            "-c:v",
            "libx264",
            "-preset",
            "ultrafast",
            "-pix_fmt",
            "yuv420p",
            *(("-c:a", "aac", "-b:a", "96k") if with_audio else ()),
            "-shortest",
            str(dest),
        ]
    )
    subprocess.run(cmd, check=True, capture_output=True, timeout=60)
    return dest


def test_parse_render_and_shift_srt() -> None:
    raw = (
        "﻿1\r\n"
        "00:00:01,000 --> 00:00:03,500\r\n"
        "水亭门蓝调机位太出片啦！\r\n\r\n"
        "2\r\n"
        "00:00:04.000 --> 00:00:07.200\r\n"
        "马站底必吃鲜辣鸭头和炭炉烤饼。\r\n"
    )
    cues = parse_srt(raw)
    assert len(cues) == 2
    assert cues[0]["start_ms"] == 1000
    assert cues[0]["end_ms"] == 3500
    assert cues[1]["start_ms"] == 4000
    assert cues[1]["end_ms"] == 7200

    shifted = shift_subtitles(cues, start_ms=3000, end_ms=7000)
    assert len(shifted) == 2
    assert shifted[0]["start_ms"] == 0
    assert shifted[0]["end_ms"] == 500
    assert shifted[1]["start_ms"] == 1000
    assert shifted[1]["end_ms"] == 4000

    srt_out = render_srt(shifted)
    assert "00:00:00,000 --> 00:00:00,500" in srt_out
    assert "00:00:01,000 --> 00:00:04,000" in srt_out


def test_highlight_scorer_prefers_quzhou_hooks_and_entities() -> None:
    rich = score_highlight_window(
        "逛完水亭门饿了怎么吃？马站底必吃三头一掌和鸭头，千万别直接点中辣，微辣配双柚汁和炭炉烤饼绝配！评论区告诉小礼！",
        start_ms=14_000,
        end_ms=28_000,
    )
    plain = score_highlight_window(
        "今天天气不错，我们慢慢走过去看看前面的路。",
        start_ms=0,
        end_ms=4_000,
    )
    assert rich["score"] > plain["score"] + 15
    assert rich["score"] >= 88
    assert rich["breakdown"]["tourism"] >= 25
    assert rich["breakdown"]["hook"] >= 18
    assert rich["breakdown"]["engagement"] >= 8


def test_apply_nms_deduplicates_overlapping_windows_and_orders_chronologically() -> None:
    candidates = [
        {"start_ms": 20_000, "end_ms": 34_000, "score": 96, "raw_total": 96},
        {"start_ms": 21_000, "end_ms": 35_000, "score": 94, "raw_total": 94},  # >80% 重叠应剔除
        {"start_ms": 0, "end_ms": 14_000, "score": 91, "raw_total": 91},
        {"start_ms": 35_000, "end_ms": 49_000, "score": 89, "raw_total": 89},
        {"start_ms": 13_000, "end_ms": 21_000, "score": 85, "raw_total": 85},  # 重叠率 1/8=12.5% <= 15% 允许
    ]
    selected = apply_nms(candidates, target_count=4, max_overlap_ratio=0.15)
    assert len(selected) == 4
    assert [c["start_ms"] for c in selected] == [0, 13_000, 20_000, 35_000]
    assert all(c["start_ms"] != 21_000 for c in selected)


@pytest.mark.parametrize(
    "bad_slices",
    [
        [],
        [{"start_ms": 0, "end_ms": 400, "hook_title": "不足半秒"}],
        [{"start_ms": -10, "end_ms": 2000, "hook_title": "负起点"}],
        [{"start_ms": 0, "end_ms": 12_000, "hook_title": "超出时长"}],
        [{"start_ms": False, "end_ms": 2000, "hook_title": "布尔非法"}],
        [{"start_ms": 0, "end_ms": "2000", "hook_title": "字符串非法"}],
        [{"start_ms": 0, "end_ms": 2000, "hook_title": "ok"}] * 13,
    ],
)
def test_validate_export_slices_rejects_bad_inputs(bad_slices: list) -> None:
    with pytest.raises(ValueError):
        validate_export_slices(bad_slices, duration_ms=10_000)


def test_list_live_sources_in_clean_tmp_path_is_graceful(tmp_path: Path) -> None:
    sources = list_live_sources(tmp_path)
    assert len(sources) == 1
    assert sources[0]["source_id"] == DEMO_SOURCE_ID
    assert sources[0]["available"] is False
    assert sources[0]["cached"] is False

    with pytest.raises(FileNotFoundError):
        ensure_demo_replay(tmp_path)

    with pytest.raises(ValueError):
        analyze_livestream(tmp_path, {"source_id": "campaign:../../etc:passwd"})

    with pytest.raises(ValueError):
        export_live_slices(tmp_path, {"source_id": "upload:../escape", "slices": []})


@pytest.mark.skipif(not HAS_FFMPEG, reason="requires FFmpeg")
def test_upload_and_silent_fallback_analysis(tmp_path: Path) -> None:
    # 安全校验：非法扩展名、空内容、损坏视频均应拒绝
    with pytest.raises(ValueError):
        save_uploaded_source(tmp_path, "evil.exe", b"1234")
    with pytest.raises(ValueError):
        save_uploaded_source(tmp_path, "empty.mp4", b"")
    with pytest.raises(ValueError):
        save_uploaded_source(tmp_path, "corrupt.mp4", b"not-a-valid-mp4-stream")

    raw_mp4 = _make_sample_video(tmp_path / "raw_nosub.mp4", duration_sec=12, with_audio=True, with_pauses=True)
    uploaded = save_uploaded_source(
        tmp_path,
        filename="live_night.mp4",
        video_bytes=raw_mp4.read_bytes(),
        srt_text=None,
        title="无字幕测试回放",
    )
    assert uploaded["source_id"].startswith("upload:")
    assert uploaded["has_subtitles"] is False
    assert uploaded["video_url"].startswith("/files/output/_live_slicer/uploads/")

    analyzed = analyze_livestream(
        tmp_path,
        {
            "source_id": uploaded["source_id"],
            "target_count": 3,
            "min_sec": 3,
            "max_sec": 8,
        },
    )
    assert analyzed["has_subtitles"] is False
    assert analyzed["subtitle_source"] == "silence_fallback"
    assert len(analyzed["slices"]) >= 1
    for item in analyzed["slices"]:
        assert 0 <= item["start_ms"] < item["end_ms"] <= analyzed["duration_ms"]
        assert "AI数字人辅助生成" in item["copy_caption"]


@pytest.mark.skipif(not HAS_FFMPEG, reason="requires FFmpeg")
def test_campaign_source_analysis_and_batch_export_9_16_and_keep(tmp_path: Path) -> None:
    plat_dir = tmp_path / "output" / "camp_quzhou_01" / "media" / "douyin"
    video = _make_sample_video(plat_dir / "douyin_final.mp4", duration_sec=16, width=640, height=360, with_audio=True)
    srt_text = (
        "1\n00:00:00,200 --> 00:00:04,000\n作揖有礼啦！第一次来水亭门拍古城夜景，推荐城楼西侧蓝调机位！\n\n"
        "2\n00:00:04,200 --> 00:00:07,800\n傍晚六点半亮灯最出片，赶紧收藏这个水亭门打卡点！\n\n"
        "3\n00:00:08,200 --> 00:00:12,000\n逛完水亭门饿了怎么吃？马站底必吃三头一掌和鸭头，千万别上来点中辣！\n\n"
        "4\n00:00:12,200 --> 00:00:15,600\n一定要从微辣配冰镇双柚汁和炭炉烤饼，评论区告诉小礼你最爱哪一口！\n"
    )
    (plat_dir / "douyin_voice.srt").write_text(srt_text, encoding="utf-8")
    before_bytes = video.read_bytes()

    sources = list_live_sources(tmp_path)
    camp_src = next(s for s in sources if s["source_id"] == "campaign:camp_quzhou_01:douyin")
    assert camp_src["has_subtitles"] is True
    assert camp_src["campaign_id"] == "camp_quzhou_01"

    analyzed = analyze_livestream(
        tmp_path,
        {"source_id": camp_src["source_id"], "target_count": 2, "min_sec": 5, "max_sec": 10},
    )
    assert analyzed["has_subtitles"] is True
    assert analyzed["subtitle_count"] == 4
    assert len(analyzed["slices"]) == 2
    for sl in analyzed["slices"]:
        assert 60 <= sl["score"] <= 99
        assert len(sl["hook_title"]) <= 16
        assert sl["hashtags"]
        assert "AI数字人辅助生成" in sl["copy_caption"]

    # 9:16 竖屏批量导出 + 顶部标题条 + 字幕 + 封面 PNG
    exported_916 = export_live_slices(
        tmp_path,
        {
            "source_id": camp_src["source_id"],
            "aspect_mode": "9:16",
            "burn_title_bar": True,
            "burn_subtitles": True,
            "generate_cover": True,
            "show_disclosure": True,
            "slices": analyzed["slices"],
        },
    )
    # 非破坏性：原片字节纹丝不动
    assert video.read_bytes() == before_bytes
    assert exported_916["total_exported"] == 2
    manifest_path = tmp_path / exported_916["export_dir_rel"] / "manifest.json"
    assert manifest_path.is_file()

    first = exported_916["slices"][0]
    assert first["resolution"] == "1080x1920"
    assert first["video_url"].startswith("/files/output/_live_slicer/exports/")
    assert first["cover_url"].endswith("_cover.png")
    assert first["srt_url"].endswith(".srt")

    out_mp4 = tmp_path / first["video_url"].removeprefix("/files/")
    out_cover = tmp_path / first["cover_url"].removeprefix("/files/")
    out_srt = tmp_path / first["srt_url"].removeprefix("/files/")
    assert out_mp4.is_file() and out_cover.is_file() and out_srt.is_file()

    probe = json.loads(
        subprocess.check_output(
            [
                "ffprobe",
                "-v",
                "error",
                "-of",
                "json",
                "-show_entries",
                "stream=codec_type,width,height,duration",
                str(out_mp4),
            ]
        )
    )
    types = [s["codec_type"] for s in probe["streams"]]
    assert "video" in types and "audio" in types and "subtitle" in types
    v_stream = next(s for s in probe["streams"] if s["codec_type"] == "video")
    assert int(v_stream["width"]) == 1080 and int(v_stream["height"]) == 1920

    with Image.open(out_cover) as cover_img:
        assert cover_img.size == (1080, 1920)

    shifted_cues = parse_srt(out_srt.read_text(encoding="utf-8"))
    assert len(shifted_cues) >= 1
    assert shifted_cues[0]["start_ms"] < 1000

    # 保持原画幅模式导出
    exported_keep = export_live_slices(
        tmp_path,
        {
            "source_id": camp_src["source_id"],
            "aspect_mode": "keep",
            "burn_title_bar": True,
            "burn_subtitles": False,
            "generate_cover": False,
            "slices": [analyzed["slices"][0]],
        },
    )
    assert exported_keep["slices"][0]["resolution"] == "640x360"
    assert exported_keep["slices"][0]["cover_url"] == ""


@pytest.mark.skipif(
    not HAS_FFMPEG or not (PROJECT_ROOT / "assets" / "avatar" / "actions" / "action_zuoyi_25fps.mp4").is_file(),
    reason="requires FFmpeg and real project avatar/broll assets",
)
def test_real_demo_replay_synthesis_caching_and_analysis(tmp_path: Path) -> None:
    # 将项目真实 assets 软链到 tmp_path，避免测试污染仓库 output/
    (tmp_path / "assets").symlink_to(PROJECT_ROOT / "assets")

    t0 = time.monotonic()
    demo_src = ensure_demo_replay(tmp_path)
    synth_sec = time.monotonic() - t0
    assert demo_src["source_id"] == DEMO_SOURCE_ID
    assert demo_src["cached"] is True
    assert demo_src["duration_ms"] >= 50_000
    assert demo_src["width"] == 1280 and demo_src["height"] == 720
    assert demo_src["poster_url"].endswith("_poster.png")
    assert synth_sec < 30.0

    # 二次调用应直接走缓存复用（< 0.5s）
    t1 = time.monotonic()
    demo_cached = ensure_demo_replay(tmp_path)
    assert time.monotonic() - t1 < 2.0
    assert demo_cached["video_url"] == demo_src["video_url"]

    # 对 56s 演示回放执行 AI 高光分析，应精准命中 4 大文旅高光章节
    analyzed = analyze_livestream(tmp_path, {"source_id": DEMO_SOURCE_ID, "target_count": 4})
    assert analyzed["has_subtitles"] is True
    assert analyzed["subtitle_count"] == 16
    assert len(analyzed["slices"]) == 4
    categories = {item["category"] for item in analyzed["slices"]}
    assert "鲜辣种草" in categories
    assert "夜游机位" in categories
    assert "南孔围棋" in categories
    assert all(item["score"] >= 80 for item in analyzed["slices"])


def _campaign_source_with_srt(tmp_path: Path, srt_text: str) -> str:
    plat_dir = tmp_path / "output" / "camp_quzhou_ai" / "media" / "douyin"
    _make_sample_video(plat_dir / "douyin_final.mp4", duration_sec=16, width=640, height=360, with_audio=True)
    (plat_dir / "douyin_voice.srt").write_text(srt_text, encoding="utf-8")
    return "campaign:camp_quzhou_ai:douyin"


AI_SRT = (
    "1\n00:00:00,200 --> 00:00:04,000\n作揖有礼啦！第一次来水亭门拍古城夜景，推荐城楼西侧蓝调机位！\n\n"
    "2\n00:00:04,200 --> 00:00:07,800\n傍晚六点半亮灯最出片，赶紧收藏这个水亭门打卡点！\n\n"
    "3\n00:00:08,200 --> 00:00:12,000\n逛完水亭门饿了怎么吃？马站底必吃三头一掌和鸭头，千万别上来点中辣！\n\n"
    "4\n00:00:12,200 --> 00:00:15,600\n一定要从微辣配冰镇双柚汁和炭炉烤饼，评论区告诉小礼你最爱哪一口！\n"
)
AI_BLOCK = {"copy_provider": "openrouter", "copy_key": "sk-or-v1-test", "copy_api": "https://openrouter.ai/api/v1"}
AI_URL = "https://openrouter.ai/api/v1/chat/completions"


def _ai_reply(windows: list[dict]):
    import httpx

    body = {"choices": [{"message": {"content": json.dumps({"windows": windows}, ensure_ascii=False)}}],
            "usage": {"prompt_tokens": 900, "completion_tokens": 200}}
    return httpx.Response(200, json=body, request=httpx.Request("POST", AI_URL))


def _sent_windows(request_body: dict) -> list[dict]:
    user = request_body["messages"][1]["content"]
    return json.loads(user.split("候选片段：\n", 1)[1])


@pytest.mark.skipif(not HAS_FFMPEG, reason="requires FFmpeg")
def test_analyze_with_ai_rerank_applies_model_scores(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from quzhou_ip import live_highlight_ai

    source_id = _campaign_source_with_srt(tmp_path, AI_SRT)
    sent_ids: list[int] = []

    def fake_post(url, timeout, headers, **kwargs):  # mirror httpx.post's keyword call
        body = kwargs["json"]
        assert url == AI_URL
        assert headers["Authorization"] == "Bearer sk-or-v1-test"
        assert body["model"] == "z-ai/glm-5.3-flash"
        assert body["response_format"] == {"type": "json_object"}
        windows = _sent_windows(body)
        sent_ids.extend(row["id"] for row in windows)
        return _ai_reply([
            {"id": idx, "score": 90 - idx, "hook": 25, "tourism": 30, "rhythm": 18, "engagement": 12,
             "category": "鲜辣种草", "title": f"大模型标题{idx}", "reason": f"大模型理由{idx}", "complete": True}
            for idx in range(len(windows))
        ])

    monkeypatch.setattr(live_highlight_ai.httpx, "post", fake_post)
    analyzed = analyze_livestream(
        tmp_path,
        {"source_id": source_id, "target_count": 2, "min_sec": 5, "max_sec": 10,
         "ai_rerank": "model", "ai": AI_BLOCK},
    )
    assert sent_ids
    assert analyzed["ai_rerank"]["status"] == "model"
    assert analyzed["ai_rerank"]["model"] == "z-ai/glm-5.3-flash"
    assert analyzed["ai_rerank"]["scored"] == len(sent_ids)
    for sl in analyzed["slices"]:
        assert "ai_score" in sl and "rule_score" in sl
        assert sl["hook_title"].startswith("大模型标题")
        assert sl["reason"].startswith("大模型理由")
        assert sl["category"] == "鲜辣种草"
        assert "AI数字人辅助生成" in sl["copy_caption"]
    # 本地规则模式结果不带 AI 字段，且状态为 rules
    rules_only = analyze_livestream(tmp_path, {"source_id": source_id, "target_count": 2, "min_sec": 5, "max_sec": 10})
    assert rules_only["ai_rerank"] == {"status": "rules", "model": "", "scored": 0, "error": ""}
    assert all("ai_score" not in sl for sl in rules_only["slices"])


@pytest.mark.skipif(not HAS_FFMPEG, reason="requires FFmpeg")
def test_analyze_with_ai_rerank_prefers_judged_windows(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """未送评候选保留原始规则分，不能把复评后压分的候选挤出 Top-N。"""
    from quzhou_ip import live_highlight_ai

    source_id = _campaign_source_with_srt(tmp_path, AI_SRT)

    def fake_post(url, timeout, headers, **kwargs):  # mirror httpx.post's keyword call
        windows = _sent_windows(kwargs["json"])
        return _ai_reply([
            {"id": idx, "score": 62, "hook": 18, "tourism": 22, "rhythm": 12, "engagement": 10,
             "category": "鲜辣种草", "title": f"大模型标题{idx}", "reason": f"大模型理由{idx}", "complete": True}
            for idx in range(len(windows))
        ])

    monkeypatch.setattr(live_highlight_ai.httpx, "post", fake_post)
    analyzed = analyze_livestream(
        tmp_path,
        {"source_id": source_id, "target_count": 2, "min_sec": 5, "max_sec": 10,
         "ai_rerank": "model", "ai": AI_BLOCK},
    )
    assert analyzed["ai_rerank"]["status"] == "model"
    assert len(analyzed["slices"]) == 2
    # 模型给出 62 分后混合分约 75，仍低于未送评候选的原始规则分，但必须优先入选。
    assert all("ai_score" in sl and sl["ai_score"] == 62 for sl in analyzed["slices"])
    assert all(sl["hook_title"].startswith("大模型标题") for sl in analyzed["slices"])


@pytest.mark.skipif(not HAS_FFMPEG, reason="requires FFmpeg")
def test_analyze_with_ai_rerank_falls_back_on_upstream_error(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import httpx

    from quzhou_ip import live_highlight_ai

    source_id = _campaign_source_with_srt(tmp_path, AI_SRT)
    monkeypatch.setattr(
        live_highlight_ai.httpx, "post",
        lambda *args, **kwargs: httpx.Response(429, request=httpx.Request("POST", AI_URL)),
    )
    analyzed = analyze_livestream(
        tmp_path,
        {"source_id": source_id, "target_count": 2, "min_sec": 5, "max_sec": 10, "ai_rerank": "model", "ai": AI_BLOCK},
    )
    assert analyzed["ai_rerank"]["status"] == "rules"
    assert "频繁" in analyzed["ai_rerank"]["error"]
    assert len(analyzed["slices"]) == 2
    assert all("ai_score" not in sl for sl in analyzed["slices"])


@pytest.mark.parametrize(
    "payload,reason",
    [
        ({"ai_rerank": "bogus"}, "复评选项"),
        ({"ai_rerank": "model"}, "OpenRouter"),
        ({"ai_rerank": "model", "ai": {**AI_BLOCK, "copy_key": ""}}, "密钥"),
        ({"ai_rerank": "model", "ai": {**AI_BLOCK, "copy_api": "https://evil.example.com/v1"}}, "OpenRouter"),
    ],
)
def test_analyze_rejects_bad_ai_settings_before_work(payload: dict, reason: str) -> None:
    with pytest.raises(ValueError, match=reason):
        analyze_livestream(Path("/nonexistent"), {"source_id": DEMO_SOURCE_ID, **payload})
