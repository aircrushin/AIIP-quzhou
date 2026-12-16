from __future__ import annotations

import json
import threading
import wave
from pathlib import Path

import httpx

from quzhou_ip.config_loader import PROJECT_ROOT, list_topics, load_action_library, load_broll_library
from quzhou_ip.content_generator import build_custom_topic, generate_campaign_pack
from quzhou_ip.engines.action_choreographer import plan_action_sequence, resolve_action_clips
from quzhou_ip.engines.audio_designer import ensure_audio_assets, select_bgm_mood
from quzhou_ip.engines.avatar_engines import compute_subtitle_style
from quzhou_ip.engines.director import (
    SubtitleCue,
    build_director_plan,
    build_zoompan_expressions,
    parse_srt,
    plan_broll_inserts,
    plan_camera_beats,
)
from quzhou_ip.engines.film_layers import caption_track, location_overlay, location_title, portrait_overlay
from quzhou_ip.engines.tts_engine import (
    build_proportional_srt,
    build_srt_from_minimax_segments,
    resolve_minimax_voice_id,
    split_chinese_clauses,
)
from quzhou_ip.models import AvatarRenderResult
from quzhou_ip.pipeline import resolve_base_video_path, resolve_portrait_path
from quzhou_ip.publishers.manifest import export_publish_bundles
from quzhou_ip.studio_server import (
    build_overview_payload,
    create_studio_server,
    list_campaigns_summary,
    load_campaign_detail,
)


def test_knowledge_topics_loaded():
    topics = list_topics(root=PROJECT_ROOT)
    ids = {t.id for t in topics}
    assert "ancient_city_night" in ids
    assert "xianla_food_tour" in ids
    assert "lanke_go_mountain" in ids


def test_generate_campaign_pack_all_platforms():
    pack = generate_campaign_pack(topic_id="ancient_city_night", root=PROJECT_ROOT)
    assert pack.persona_name == "衢有礼"
    assert pack.brand_slogan == "南孔圣地·衢州有礼"
    assert set(pack.scripts.keys()) == {
        "douyin",
        "xiaohongshu",
        "shipinhao",
        "bilibili",
        "wechat_mp",
        "weibo",
    }
    assert "水亭门" in pack.scripts["douyin"].spoken_script
    assert len(pack.scripts["xiaohongshu"].title) <= 20


def test_generate_custom_brief():
    pack = generate_campaign_pack(
        custom_brief="五一衢州古城夜游与常山双柚汁品鉴季",
        selected_platforms=["douyin", "xiaohongshu"],
        root=PROJECT_ROOT,
    )
    assert list(pack.scripts.keys()) == ["douyin", "xiaohongshu"]
    assert "双柚汁" in pack.scripts["douyin"].spoken_script


def test_srt_splitting_and_timestamps():
    text = "作揖有礼啦！我是衢州文旅推荐官衢有礼，今天带你看水亭门夜景，再吃鲜辣鸭头。"
    clauses = split_chinese_clauses(text, max_chars=16)
    assert len(clauses) >= 3
    srt = build_proportional_srt(text, total_duration=10.0)
    assert "00:00:00,000 -->" in srt
    assert "00:00:10,000" in srt


def test_export_publish_bundles(tmp_path: Path):
    pack = generate_campaign_pack(
        topic_id="xianla_food_tour",
        selected_platforms=["douyin", "wechat_mp"],
        root=PROJECT_ROOT,
    )
    manifest_path = export_publish_bundles(pack, tmp_path, renders={}, covers={})
    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert data["topic_id"] == "xianla_food_tour"
    assert len(data["items"]) == 2
    assert (tmp_path / "publish_bundle" / "douyin" / "upload_meta.txt").exists()


def test_subtitle_style_scales_by_resolution():
    vertical = compute_subtitle_style(1080, 1920)
    horizontal = compute_subtitle_style(1920, 1080)
    assert "FontSize=8," in vertical
    assert "MarginV=20" in vertical
    assert "FontSize=15," in horizontal
    assert "MarginV=15" in horizontal


def test_social_auto_upload_sidecar_written(tmp_path: Path):
    pack = generate_campaign_pack(
        topic_id="ancient_city_night",
        selected_platforms=["douyin"],
        root=PROJECT_ROOT,
    )
    fake_video = tmp_path / "media" / "douyin" / "douyin_final.mp4"
    fake_cover = tmp_path / "media" / "douyin" / "douyin_cover.png"
    fake_video.parent.mkdir(parents=True, exist_ok=True)
    fake_video.write_bytes(b"mp4")
    fake_cover.write_bytes(b"png")
    renders = {
        "douyin": AvatarRenderResult(
            provider="local_preview",
            video_path=fake_video,
            cover_path=fake_cover,
            resolution="1080x1920",
            duration_sec=38.0,
            mode_note="test",
        )
    }
    export_publish_bundles(pack, tmp_path, renders=renders, covers={"douyin": fake_cover})
    sidecar = fake_video.with_suffix(".txt")
    assert sidecar.exists()
    lines = sidecar.read_text(encoding="utf-8").strip().splitlines()
    assert len(lines) == 2 and lines[1].startswith("#")


def test_resolve_portrait_style_switching():
    avatar_cfg = {
        "style": "realistic",
        "portraits": {
            "realistic": "assets/avatar/quyouli_real.png",
            "virtual_3d": "assets/avatar/quyouli_virtual_3d.png",
        },
    }
    real = resolve_portrait_path(avatar_cfg, avatar_style="realistic", root=PROJECT_ROOT)
    v3d = resolve_portrait_path(avatar_cfg, avatar_style="virtual_3d", root=PROJECT_ROOT)
    assert real is not None and real.name == "quyouli_real.png"
    assert v3d is not None and v3d.name == "quyouli_virtual_3d.png"


def test_resolve_base_video_by_style():
    avatar_cfg = {
        "style": "realistic",
        "base_video": "assets/avatar/quyouli_base_25fps.mp4",
        "base_videos": {
            "realistic": "assets/avatar/quyouli_base_25fps.mp4",
            "virtual_3d": "",
        },
    }
    real_vid = resolve_base_video_path(avatar_cfg, avatar_style="realistic", root=PROJECT_ROOT)
    v3d_vid = resolve_base_video_path(avatar_cfg, avatar_style="virtual_3d", root=PROJECT_ROOT)
    assert real_vid is not None and real_vid.name == "quyouli_base_25fps.mp4"
    assert v3d_vid is None


def test_minimax_voice_preset_and_subtitle_segments():
    cfg = {
        "voice_id": "Chinese (Mandarin)_Gentle_Senior",
        "voice_presets": {
            "gentle_senior": "Chinese (Mandarin)_Gentle_Senior",
            "warm_bestie": "Chinese (Mandarin)_Warm_Bestie",
        },
    }
    assert resolve_minimax_voice_id(cfg, "warm_bestie") == "Chinese (Mandarin)_Warm_Bestie"
    assert resolve_minimax_voice_id(cfg, None) == "Chinese (Mandarin)_Gentle_Senior"
    srt = build_srt_from_minimax_segments(
        [
            {"text": "作揖有礼啦！我是衢州文旅推荐官衢有礼。", "time_begin": 0.0, "time_end": 4000.0},
            {"text": "晚上去水亭门看灯火。", "time_begin": 4200.0, "time_end": 7000.0},
        ],
        fallback_text="fallback",
        total_duration=7.0,
    )
    assert "00:00:00,000 -->" in srt
    assert "00:00:04,200 --> 00:00:07,000" in srt


def test_broll_library_and_director_plan(tmp_path: Path):
    items = load_broll_library(root=PROJECT_ROOT)
    assert len(items) >= 8
    ids = {item["id"] for item in items}
    assert {"confucius_temple", "shuitingmen_gate", "xianla_braised", "changshan_huyou"} <= ids

    srt_file = tmp_path / "sample.srt"
    srt_file.write_text(
        "1\n00:00:00,000 --> 00:00:03,800\n作揖有礼啦！我是衢有礼。\n\n"
        "2\n00:00:03,800 --> 00:00:07,000\n杭州高铁一小时直达千年古城。\n\n"
        "3\n00:00:07,000 --> 00:00:11,600\n白天先逛孔氏南宗家庙感受儒风。\n\n"
        "4\n00:00:11,600 --> 00:00:15,200\n傍晚蓝调时刻漫步老街。\n\n"
        "5\n00:00:15,200 --> 00:00:19,800\n再冲水亭门历史文化街区拍夜景。\n\n"
        "6\n00:00:19,800 --> 00:00:23,500\n逛饿了去吃地道小吃。\n\n"
        "7\n00:00:23,500 --> 00:00:28,200\n来一份现卤三头一掌配常山双柚汁。\n\n"
        "8\n00:00:28,200 --> 00:00:35,000\n南孔圣地，衢州有礼，点赞收藏！\n",
        encoding="utf-8",
    )
    cues = parse_srt(srt_file)
    assert len(cues) == 8
    plan = build_director_plan(srt_file, duration_sec=35.0, broll_items=items, fps=25, root=PROJECT_ROOT)
    assert len(plan.broll_inserts) == 3
    matched_ids = [ins.item_id for ins in plan.broll_inserts]
    assert matched_ids == ["confucius_temple", "shuitingmen_gate", "changshan_huyou"]
    for ins in plan.broll_inserts:
        assert ins.start_sec >= 4.5
        assert ins.end_sec <= 30.0
        assert ins.media_path is not None and ins.media_path.exists()

    assert len(plan.camera_beats) >= 5
    assert plan.camera_beats[0].start_sec == 0.0
    assert abs(plan.camera_beats[-1].end_sec - 35.0) < 0.01
    z_expr, x_expr, y_expr = build_zoompan_expressions(plan.camera_beats, fps=25)
    assert "if(lt(on," in z_expr
    assert "(iw-iw/zoom)" in x_expr
    assert "(ih-ih/zoom)" in y_expr


def test_broll_fallback_and_layout_safe_zones():
    items = load_broll_library(root=PROJECT_ROOT)
    cues = []
    inserts = plan_broll_inserts(cues=cues, duration_sec=30.0, broll_items=items, root=PROJECT_ROOT)
    assert len(inserts) >= 1
    beats = plan_camera_beats(cues=[], duration_sec=30.0, broll_inserts=inserts)
    assert len(beats) >= 3


def test_film_layers_keep_picture_and_caption_area_clear(tmp_path: Path):
    from PIL import Image

    assert location_title('lanke_mountain', '烂柯山 · 世界围棋圣地') == '烂柯棋韵'
    assert location_title('other', '江郎山 · 世界自然遗产') == '江郎山'
    for w, h in [(540, 960), (540, 720), (540, 540), (960, 540)]:
        size = w, h
        title = portrait_overlay(size, '衢有礼').getbbox()
        manifest, y = caption_track([SubtitleCue(1, .4, 1.2, '衢州有礼' * 6)], size, 25, tmp_path)
        assert title and title[3] < y
        if w > h:
            assert title[2] < w / 2
        assert 'duration 0.40000000' in manifest.read_text()
        with Image.open(tmp_path / 'cap_0.png') as gap, Image.open(tmp_path / 'cap_1.png') as line:
            assert gap.getbbox() is None and line.getbbox()
            assert y + line.height <= h * .93
        layer = location_overlay(size, '烂柯棋韵')
        assert layer.getpixel((w//2, h//2))[3] < 10
        assert layer.getpixel((w//2, h-1))[3] > 180


def test_action_library_and_choreographer(tmp_path: Path):
    raw_actions = load_action_library(root=PROJECT_ROOT)
    clips = resolve_action_clips(raw_actions, root=PROJECT_ROOT)
    assert {"action_zuoyi", "action_explain", "action_recommend", "action_idle"} <= set(clips.keys())

    srt_file = tmp_path / "choreo.srt"
    srt_file.write_text(
        "1\n00:00:00,000 --> 00:00:04,500\n各位贵客安好，作揖有礼啦！\n\n"
        "2\n00:00:04,500 --> 00:00:11,000\n水亭门古城夜景藏着千年儒风。\n\n"
        "3\n00:00:11,000 --> 00:00:18,000\n第一站推荐打卡孔氏南宗家庙攻略路线。\n\n"
        "4\n00:00:18,000 --> 00:00:26,000\n逛完去尝地道鲜辣鸭头配常山双柚汁。\n\n"
        "5\n00:00:26,000 --> 00:00:34,000\n记得收藏点赞，期待在有礼衢州相见！\n",
        encoding="utf-8",
    )
    cues = parse_srt(srt_file)
    broll_items = load_broll_library(root=PROJECT_ROOT)
    broll_inserts = plan_broll_inserts(cues, duration_sec=34.0, broll_items=broll_items, root=PROJECT_ROOT)
    plan = plan_action_sequence(
        cues=cues,
        duration_sec=34.0,
        clips=clips,
        broll_inserts=broll_inserts,
        fps=25,
        crossfade_sec=0.20,
    )
    assert plan.beats[0].action_id == "action_zuoyi"
    assert plan.beats[-1].action_id == "action_zuoyi"
    assert plan.total_duration_sec >= 34.0
    assert plan.beats[-1].start_sec >= 28.0
    assert plan.beats[-1].start_sec <= 31.2
    assert "action_recommend" in [b.action_id for b in plan.beats]
    assert len(plan.sequence_hash) == 10

    for dur in (14.5, 27.3, 38.8, 49.2, 63.6):
        p = plan_action_sequence(cues=cues, duration_sec=dur, clips=clips, fps=25, crossfade_sec=0.20)
        assert p.beats[0].action_id == "action_zuoyi"
        assert p.beats[-1].action_id == "action_zuoyi"
        assert p.total_duration_sec >= dur
        assert dur - 5.4 <= p.beats[-1].start_sec <= dur - 3.6


def test_interaction_actions_match_spoken_cues():
    clips = resolve_action_clips(load_action_library(root=PROJECT_ROOT), root=PROJECT_ROOT)
    for text, expected in [
        ("你说得对。", "action_nod"),
        ("听你说说看。", "action_listen"),
        ("向老街坊致意。", "action_bow"),
        ("下一站，邀你来烂柯山落子。", "action_stone"),
    ]:
        plan = plan_action_sequence([SubtitleCue(1, 5.3, 9.0, text)], 20.0, clips)
        assert plan.beats[1].action_id == expected
        assert plan.beats[0].action_id == plan.beats[-1].action_id == "action_zuoyi"


def test_broll_library_all_media_files_exist():
    items = load_broll_library(root=PROJECT_ROOT)
    assert len(items) >= 24
    ids = {item["id"] for item in items}
    assert {
        "quzhou_kaobing",
        "lanke_mountain",
        "shuitingmen_lanterns",
        "lixian_gate",
        "quzhou_bell_tower",
        "zhouxuanlingwang_temple",
        "quzhou_museum",
        "qujiang_dusk",
        "longyou_minjuyuan",
        "sanmenyuan_village",
        "longyou_longzhou_pagoda",
        "qingyang_village",
        "changshan_tangxi_bridge",
        "qianjiangyuan_park",
    } <= ids
    regions = {item.get("region") for item in items}
    assert {"柯城", "衢江", "龙游", "江山", "常山", "开化"} <= regions
    for item in items:
        assert item.get("category"), f"B-Roll item {item['id']} missing category"
        assert item.get("region"), f"B-Roll item {item['id']} missing region"
        media_rel = str(item.get("media") or "").strip()
        assert media_rel, f"B-Roll item {item['id']} missing media path"
        media_path = PROJECT_ROOT / media_rel
        assert media_path.exists(), f"Missing B-Roll media file: {media_path}"


def test_audio_designer_mood_and_wav_generation(tmp_path: Path):
    assert select_bgm_mood("xianla_food_tour 鲜辣鸭头") == "upbeat"
    assert select_bgm_mood("ancient_city_night 水亭门夜游") == "elegant"
    assert select_bgm_mood("xianla_food_tour", configured_mood="elegant") == "elegant"
    assert ensure_audio_assets({"enabled": False}, root=tmp_path) == {"enabled": False}

    info = ensure_audio_assets(
        {"enabled": True, "audio_dir": str(tmp_path), "bgm_mood": "auto", "sfx_enabled": True},
        topic_hint="xianla_food_tour 炭炉烤饼",
        root=tmp_path,
    )
    assert info["enabled"] is True
    assert info["mood"] == "upbeat"
    bgm_wav: Path = info["bgm_path"]
    sfx_wav: Path = info["sfx_path"]
    assert bgm_wav.exists() and sfx_wav.exists()
    with wave.open(str(bgm_wav), "rb") as wf:
        assert wf.getnchannels() == 2
        assert wf.getframerate() == 44100
        assert wf.getnframes() > 44100 * 10
    with wave.open(str(sfx_wav), "rb") as wf:
        assert wf.getnchannels() == 2
        assert wf.getframerate() == 44100
        assert wf.getnframes() > 10000


def test_topic_differentiated_scripts_and_custom_classification():
    food_topic = build_custom_topic("五一去衢州吃鸭头和炭炉烤饼夜宵")
    scenic_topic = build_custom_topic("周末去烂柯山看围棋再登江郎山")
    general_topic = build_custom_topic("秋日衢州周末慢游打卡")
    assert food_topic.category == "美食种草"
    assert scenic_topic.category == "自然山水与围棋文化"
    assert general_topic.category == "定制专题"

    p_night = generate_campaign_pack(topic_id="ancient_city_night", selected_platforms=["douyin", "xiaohongshu"])
    p_food = generate_campaign_pack(topic_id="xianla_food_tour", selected_platforms=["douyin", "xiaohongshu"])
    p_go = generate_campaign_pack(topic_id="lanke_go_mountain", selected_platforms=["douyin", "xiaohongshu"])
    p_art = generate_campaign_pack(topic_id="longyou_kaihua_art", selected_platforms=["douyin", "xiaohongshu"])

    scripts = [p.scripts["douyin"].spoken_script for p in (p_night, p_food, p_go, p_art)]
    assert len(set(scripts)) == 4
    assert "烤饼" in p_food.scripts["douyin"].spoken_script and "马站底" in p_food.scripts["douyin"].spoken_script
    assert "烂柯" in p_go.scripts["douyin"].spoken_script and "江郎山" in p_go.scripts["douyin"].spoken_script
    assert "龙游石窟" in p_art.scripts["douyin"].spoken_script and "开化" in p_art.scripts["douyin"].spoken_script
    assert "水亭门" in p_night.scripts["douyin"].spoken_script


def test_studio_server_overview_and_http_range():
    ov = build_overview_payload(root=PROJECT_ROOT)
    assert ov["persona"]["name"] == "衢有礼"
    assert "ditto_ready" in ov["capabilities"]
    assert ov["capabilities"]["action_count"] == len(ov["library"]["actions"]) >= 8
    assert ov["capabilities"]["broll_count"] >= 13
    assert ov["capabilities"]["audio_design_enabled"] is True
    assert load_campaign_detail("../evil", root=PROJECT_ROOT) is None

    campaigns = list_campaigns_summary(root=PROJECT_ROOT)
    assert len(campaigns) >= 1

    srv = create_studio_server("127.0.0.1", 0, root=PROJECT_ROOT)
    port = srv.server_address[1]
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{port}"
    try:
        r_home = httpx.get(f"{base}/", timeout=5)
        assert r_home.status_code == 200 and "衢有礼" in r_home.text

        r_ov = httpx.get(f"{base}/api/overview", timeout=5)
        assert r_ov.status_code == 200
        ov_json = r_ov.json()
        assert ov_json["capabilities"]["action_count"] == len(ov["library"]["actions"])

        first_cid = campaigns[0]["campaign_id"]
        r_det = httpx.get(f"{base}/api/campaigns/{first_cid}", timeout=5)
        assert r_det.status_code == 200
        assert "platforms" in r_det.json()

        portrait_url = ov_json["persona"]["portrait_url"]
        assert portrait_url
        r_rng = httpx.get(f"{base}{portrait_url}", headers={"Range": "bytes=0-511"}, timeout=5)
        assert r_rng.status_code == 206
        assert len(r_rng.content) == 512
        assert r_rng.headers.get("content-range", "").startswith("bytes 0-511/")

        r_trav = httpx.get(f"{base}/files/..%2F..%2FWindows%2Fwin.ini", timeout=5)
        assert r_trav.status_code == 404
    finally:
        srv.shutdown()
        srv.server_close()
