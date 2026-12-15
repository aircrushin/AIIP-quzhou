from __future__ import annotations

from pathlib import Path

from quzhou_ip.config_loader import PROJECT_ROOT, load_action_library, load_broll_library
from quzhou_ip.finals_showcase import (
    load_finals_showcase,
    load_ip_profile,
    load_rich_persona,
    parse_dialogue_lines,
    parse_srt,
)


def test_load_finals_showcase_parses_real_script_and_subtitles() -> None:
    data = load_finals_showcase(PROJECT_ROOT)

    assert data["title"] == "《这一手，你先》"
    assert "衢有礼" in data["subtitle"]
    assert data["specs"]["duration_sec"] == 60.0
    assert data["specs"]["shot_count"] == 17
    assert data["specs"]["act_count"] == 3
    assert data["specs"]["subtitle_count"] == 19
    assert data["specs"]["fps"] == 25
    assert data["specs"]["aspect_ratio"] == "16:9"
    assert "一年前" in data["logline"]
    assert "见面礼" in data["director_note"]
    assert "25 fps" in data["recording_note"]

    acts = data["acts"]
    assert [(a["act_number"], a["start_sec"], a["end_sec"]) for a in acts] == [
        (1, 0.0, 18.0),
        (2, 18.0, 35.6),
        (3, 35.6, 60.0),
    ]
    assert [len(a["shot_numbers"]) for a in acts] == [4, 5, 8]

    shots = data["shots"]
    assert len(shots) == 17
    assert shots[0]["number"] == "01"
    assert shots[-1]["number"] == "17"
    assert shots[0]["start_sec"] == 0.0
    assert shots[-1]["end_sec"] == 60.0
    for prev, nxt in zip(shots, shots[1:]):
        assert prev["end_sec"] == nxt["start_sec"]
        assert prev["duration_sec"] > 0

    # Check iconic shots & on-camera roster from 现场拍摄单
    on_cam = {s["number"] for s in shots if s["on_camera_quyouli"]}
    assert on_cam == {"02", "04", "07", "12", "13", "15", "17"}

    shot02 = shots[1]
    assert shot02["recommended_action"] == "action_zuoyi"
    assert [line["text"] for line in shot02["lines"]] == ["那是烂柯山的传说。", "我叫衢有礼。来一局？"]
    assert len(shot02["subtitles"]) == 2

    shot08 = shots[7]
    assert shot08["speakers"] == ["礼", "客"]
    assert len(shot08["lines"]) == 2

    shot14 = shots[13]
    assert shot14["speakers"] == ["客"]
    assert [line["text"] for line in shot14["lines"]] == ["小礼，让你等了一年。"]

    shot15 = shots[14]
    assert shot15["speakers"] == ["礼"]
    assert [line["text"] for line in shot15["lines"]] == ["还好，没到一千年。", "这一手，你先。"]

    shot16 = shots[15]
    assert shot16["lines"] == []
    assert "56.00" in shot16["visual"]
    assert "落子" in shot16["key_moment"]

    # Every recommended scene & action must exist in project config libraries
    valid_scenes = {item["id"] for item in load_broll_library(root=PROJECT_ROOT)}
    valid_actions = {item["id"] for item in load_action_library(root=PROJECT_ROOT)}
    for shot in shots:
        assert shot["recommended_scene"] in valid_scenes
        assert shot["recommended_action"] in valid_actions

    # Production notes
    assert len(data["production_notes"]) == 4
    assert [n["title"] for n in data["production_notes"]] == [
        "一张棋桌",
        "一个衢州烤饼摊",
        "小礼出镜",
        "水亭门日暮两景",
    ]
    assert data["production_notes"][0]["shot_refs"] == ["01", "03", "09", "10", "14", "16"]


def test_parse_srt_handles_crlf_multiline_and_malformed() -> None:
    raw = "1\r\n00:00:01,500 --> 00:00:03,250\r\n第一行\r\n第二行\r\n\r\nbad block\r\n\r\n2\n00:00:53,080 --> 00:00:54,880\n这一手，你先。\n"
    entries = parse_srt(raw)
    assert len(entries) == 2
    assert entries[0]["start_sec"] == 1.5
    assert entries[0]["end_sec"] == 3.25
    assert entries[0]["text"] == "第一行 第二行"
    assert entries[1]["index"] == 2
    assert entries[1]["start_sec"] == 53.08
    assert entries[1]["text"] == "这一手，你先。"
    assert parse_srt("   ") == []


def test_parse_dialogue_lines_handles_silent_and_stage_notes() -> None:
    assert parse_dialogue_lines("无。") == []
    lines = parse_dialogue_lines("礼：「等一下！」（停一拍）「你能吃辣吗？」")
    assert lines == [
        {"speaker": "礼", "stage_note": "", "text": "等一下！"},
        {"speaker": "礼", "stage_note": "停一拍", "text": "你能吃辣吗？"},
    ]


def test_load_finals_showcase_missing_files_graceful(tmp_path: Path) -> None:
    data = load_finals_showcase(tmp_path)
    assert data["acts"] == []
    assert data["shots"] == []
    assert data["subtitles"] == []
    assert data["specs"]["shot_count"] == 0


def test_load_rich_persona_returns_complete_quyouli_identity() -> None:
    persona = load_rich_persona(PROJECT_ROOT)
    assert persona["name"] == "衢有礼"
    assert persona["english_name"] == "QuYouli"
    assert persona["brand_slogan"] == "南孔圣地·衢州有礼"
    assert persona["portrait_url"].endswith("/assets/avatar/quyouli_real.png")

    palette = persona["appearance"]["palette"]
    assert [(p["name"], p["hex"]) for p in palette] == [
        ("南孔青瓷黛", "#1C3D3A"),
        ("有礼朱砂红", "#B83B2A"),
        ("烂柯流金", "#C99A4E"),
        ("宣纸暖白", "#F7F3EA"),
    ]
    assert len(persona["appearance"]["signature_elements"]) >= 4
    assert "作揖" in persona["voice"]["sample_script"]
    assert len(persona["personality"]["traits"]) >= 4
    assert len(persona["personality"]["catchphrases"]["opening"]) >= 3
    assert len(persona["personality"]["catchphrases"]["closing"]) >= 3
    assert len(persona["compliance_guardrails"]) >= 4
    assert any(m["current"] and m["name"] == "衢有礼" for m in persona["ip_matrix"])


def test_default_none_root_and_load_ip_profile_alias() -> None:
    assert load_ip_profile(None) == load_rich_persona(PROJECT_ROOT)
    assert load_finals_showcase(None)["specs"]["shot_count"] == 17
