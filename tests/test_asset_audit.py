from __future__ import annotations

import json
from pathlib import Path

import yaml
from PIL import Image

from quzhou_ip.asset_audit import (
    CORE_ACTION_IDS,
    QUZHOU_COUNTIES,
    REQUIRED_PLATFORMS,
    audit_project_assets,
    main,
    parse_credits_md,
)
from quzhou_ip.config_loader import PROJECT_ROOT, load_broll_library
from quzhou_ip.engines.director import SubtitleCue, plan_broll_inserts


def _write_png(path: Path, size: tuple[int, int] = (800, 600)) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", size, (44, 94, 90)).save(path, format="PNG")


def _write_jpg(path: Path, size: tuple[int, int] = (800, 600)) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", size, (44, 94, 90)).save(path, format="JPEG")


def _write_bytes(path: Path, data: bytes = b"demo-media-payload") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def _build_minimal_project(root: Path) -> None:
    (root / "config").mkdir(parents=True, exist_ok=True)
    (root / "knowledge").mkdir(parents=True, exist_ok=True)
    (root / "assets/broll").mkdir(parents=True, exist_ok=True)
    (root / "assets/avatar/actions").mkdir(parents=True, exist_ok=True)
    (root / "assets/audio").mkdir(parents=True, exist_ok=True)

    _write_png(root / "assets/avatar/quyouli_real.png", (512, 512))
    _write_png(root / "assets/avatar/quyouli_virtual_3d.png", (512, 512))
    _write_bytes(root / "assets/avatar/quyouli_action_master_25fps.mp4")
    _write_bytes(root / "assets/audio/guofeng_elegant.wav")
    _write_bytes(root / "assets/audio/guofeng_upbeat.wav")
    _write_bytes(root / "assets/audio/sfx_broll_chime.wav")

    for action_id in CORE_ACTION_IDS:
        _write_bytes(root / f"assets/avatar/actions/{action_id}_25fps.mp4")

    (root / "config/ip_persona.yaml").write_text(
        yaml.safe_dump(
            {
                "ip_id": "quzhou-nan-kong-quliyou",
                "brand_slogan": "南孔圣地·衢州有礼",
                "name": "衢有礼",
                "english_name": "QuYouli",
                "role": "衢州文旅 AI 数字人首席礼遇官",
                "appearance": {
                    "palette": {
                        "primary_hex": "#1C3D3A",
                        "accent_hex": "#B83B2A",
                        "gold_hex": "#C99A4E",
                        "paper_hex": "#F7F3EA",
                    }
                },
                "personality": {
                    "catchphrases": {
                        "opening": ["作揖有礼啦！"],
                        "closing": ["南孔圣地，衢州有礼！"],
                    }
                },
                "compliance_guardrails": [
                    "具体开放日期与预约规则以衢州文旅官方最新公告为准",
                    "推荐鲜辣美食时标注微辣提示与双柚汁解辣",
                ],
            },
            allow_unicode=True,
        ),
        encoding="utf-8",
    )
    (root / "config/runtime.yaml").write_text(
        yaml.safe_dump(
            {
                "avatar": {
                    "base_image": "assets/avatar/quyouli_real.png",
                    "portraits": {
                        "realistic": "assets/avatar/quyouli_real.png",
                        "virtual_3d": "assets/avatar/quyouli_virtual_3d.png",
                    },
                    "base_video": "assets/avatar/quyouli_action_master_25fps.mp4",
                },
                "video": {"cinematic_edit": {"audio_design": {"audio_dir": "assets/audio"}}},
            },
            allow_unicode=True,
        ),
        encoding="utf-8",
    )
    (root / "config/action_library.yaml").write_text(
        yaml.safe_dump(
            {
                "anchor_frame": "assets/avatar/quyouli_real.png",
                "actions": [
                    {
                        "id": aid,
                        "label": f"动作_{aid}",
                        "role": "demo",
                        "path": f"assets/avatar/actions/{aid}_25fps.mp4",
                        "duration_sec": 4.5,
                        "keywords": [aid],
                    }
                    for aid in CORE_ACTION_IDS
                ],
            },
            allow_unicode=True,
        ),
        encoding="utf-8",
    )
    (root / "config/platforms.yaml").write_text(
        yaml.safe_dump(
            {
                "platforms": {
                    key: {
                        "label": key,
                        "aspect_ratio": "9:16",
                        "resolution": "1080x1920",
                        "duration_sec": [0, 0] if key == "wechat_mp" else [30, 60],
                        "title_max_len": 30,
                        "hashtag_count": 5,
                        "cta": "关注小礼",
                    }
                    for key in REQUIRED_PLATFORMS
                }
            },
            allow_unicode=True,
        ),
        encoding="utf-8",
    )

    broll_items = []
    credit_lines = ["# Credits", ""]
    for idx, county in enumerate(QUZHOU_COUNTIES):
        fname = f"county_{idx}.jpg"
        _write_jpg(root / "assets/broll" / fname, (800, 600))
        broll_items.append(
            {
                "id": f"spot_{idx}",
                "title": f"{county}风景",
                "category": "山水奇观",
                "region": county,
                "badge": "文旅地标",
                "subtitle": f"{county}实景",
                "accent": "#E8A838",
                "media": f"assets/broll/{fname}",
                "motion": "zoom_in",
                "keywords": [county],
            }
        )
        credit_lines.append(f"- `{fname}`: `Sample {idx}.jpg` (CC BY-SA 4.0)")

    (root / "config/broll_library.yaml").write_text(
        yaml.safe_dump({"items": broll_items}, allow_unicode=True),
        encoding="utf-8",
    )
    (root / "assets/broll/CREDITS.md").write_text("\n".join(credit_lines) + "\n", encoding="utf-8")

    (root / "knowledge/quzhou_knowledge.yaml").write_text(
        yaml.safe_dump(
            {
                "city": "浙江省衢州市",
                "brand": "南孔圣地·衢州有礼",
                "transport_highlight": "高铁直达，具体班次以12306为准",
                "policy_highlight": {
                    "name": "全球免费游衢州",
                    "disclaimer": "具体开放日期与预约方式以衢州文旅官方最新公告为准",
                },
                "topics": [
                    {
                        "id": "sample_topic",
                        "title": "水亭门鲜辣与全球免费游衢州",
                        "category": "人文美食",
                        "hook": "鲜辣鸭头与古城夜色",
                        "key_spots": [{"name": "水亭门", "highlight": "古城夜景"}],
                        "food_pairings": ["三头一掌", "冰镇双柚汁"],
                        "practical_tips": [
                            "建议从微辣起步配双柚汁解辣",
                            "免费开放规则以衢州文旅官方最新公告为准",
                        ],
                        "hashtags": ["南孔圣地衢州有礼"],
                    }
                ],
            },
            allow_unicode=True,
        ),
        encoding="utf-8",
    )


def test_project_asset_audit_passes_cleanly():
    report = audit_project_assets(PROJECT_ROOT)
    assert report.ok, report.format_summary()
    assert report.errors == []
    assert report.warnings == []
    assert report.stats["avatar_images"] >= 2
    assert report.stats["audio_files"] >= 3
    assert report.stats["broll_items"] >= 24
    assert report.stats["credited_files"] >= 25
    assert report.stats["action_items"] >= 4
    assert report.stats["knowledge_topics"] >= 4
    assert report.stats["finals_script_shots"] == 17
    assert set(report.stats["counties_covered"]) == set(QUZHOU_COUNTIES)


def test_credits_md_parses_all_25_entries():
    entries, duplicates = parse_credits_md(PROJECT_ROOT / "assets/broll/CREDITS.md")
    assert duplicates == []
    assert len(entries) >= 25
    assert all(entry.license for entry in entries.values())


def test_broll_selector_routes_kaihua_to_qianjiangyuan_not_longyou():
    cues = [
        SubtitleCue(index=1, start_sec=0.0, end_sec=4.0, text="欢迎来到衢州"),
        SubtitleCue(index=2, start_sec=5.0, end_sec=9.5, text="走进开化感受钱江源生态康养"),
        SubtitleCue(index=3, start_sec=11.0, end_sec=16.0, text="关注小礼带你玩透衢州"),
    ]
    items = load_broll_library(root=PROJECT_ROOT)
    plans = plan_broll_inserts(cues, 16.0, items, root=PROJECT_ROOT)
    assert len(plans) == 1
    assert plans[0].item_id == "qianjiangyuan_park"


def test_asset_audit_cli_json_strict(capsys):
    code = main(["--root", str(PROJECT_ROOT), "--json", "--strict"])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["ok"] is True
    assert payload["error_count"] == 0
    assert payload["warning_count"] == 0


def test_synthetic_minimal_project_passes(tmp_path: Path):
    _build_minimal_project(tmp_path)
    report = audit_project_assets(tmp_path)
    assert report.ok, report.format_summary()
    assert report.warnings == []


def test_audit_detects_missing_broll_media_and_missing_credit(tmp_path: Path):
    _build_minimal_project(tmp_path)
    (tmp_path / "assets/broll/county_0.jpg").unlink()
    _write_jpg(tmp_path / "assets/broll/uncredited.jpg")

    report = audit_project_assets(tmp_path)
    assert not report.ok
    messages = [f.message for f in report.errors]
    assert any("missing file" in msg for msg in messages)
    assert any("missing attribution in CREDITS.md" in msg for msg in messages)
    assert any("does not exist in assets/broll/" in msg for msg in messages)


def test_audit_detects_invalid_region_and_cross_county_keyword(tmp_path: Path):
    _build_minimal_project(tmp_path)
    broll_path = tmp_path / "config/broll_library.yaml"
    data = yaml.safe_load(broll_path.read_text(encoding="utf-8"))
    data["items"][0]["keywords"].append("开化")  # item 0 is 柯城
    data["items"][1]["region"] = "未知区"
    broll_path.write_text(yaml.safe_dump(data, allow_unicode=True), encoding="utf-8")

    report = audit_project_assets(tmp_path)
    assert not report.ok
    assert any("cross-county keyword" in f.message for f in report.errors)
    assert any("invalid region" in f.message for f in report.errors)
    assert any("missing Quzhou county coverage" in f.message for f in report.errors)


def test_audit_detects_missing_license_and_missing_action_video(tmp_path: Path):
    _build_minimal_project(tmp_path)
    credits_path = tmp_path / "assets/broll/CREDITS.md"
    credits_path.write_text(
        credits_path.read_text(encoding="utf-8").replace("(CC BY-SA 4.0)", "(unknown)", 1),
        encoding="utf-8",
    )
    (tmp_path / "assets/avatar/actions/action_zuoyi_25fps.mp4").write_bytes(b"")

    report = audit_project_assets(tmp_path)
    assert not report.ok
    assert any("missing a recognized license tag" in f.message for f in report.errors)
    assert any("file is empty" in f.message for f in report.errors)


def test_audit_detects_knowledge_compliance_violations(tmp_path: Path):
    _build_minimal_project(tmp_path)
    kb_path = tmp_path / "knowledge/quzhou_knowledge.yaml"
    data = yaml.safe_load(kb_path.read_text(encoding="utf-8"))
    data["policy_highlight"]["disclaimer"] = "全年免费随便去"
    data["topics"][0]["food_pairings"] = ["三头一掌"]
    data["topics"][0]["practical_tips"] = ["门票80元直接进"]
    kb_path.write_text(yaml.safe_dump(data, allow_unicode=True), encoding="utf-8")

    report = audit_project_assets(tmp_path)
    assert not report.ok
    compliance_msgs = [f.message for f in report.errors if f.category == "compliance"]
    assert any("policy_highlight.disclaimer" in f.subject for f in report.errors)
    assert any("official announcement disclaimer" in msg for msg in compliance_msgs)
    assert any("mild-spice or cooling-drink" in msg for msg in compliance_msgs)
    assert any("hardcoded ticket price" in msg for msg in compliance_msgs)


def test_audit_detects_broken_finals_script_links(tmp_path: Path):
    _build_minimal_project(tmp_path)
    finals_dir = tmp_path / "docs/finals"
    finals_dir.mkdir(parents=True, exist_ok=True)
    rows = "\n".join(f"| {i:02d} | 00.00–60.00 | 画面 | 对白 | 声音 |" for i in range(1, 18))
    (finals_dir / "quyouli_60s.md").write_text(
        f"# 衢有礼 水亭门 烂柯山 南孔圣地 不辣 AI 标识 影像授权和署名\n{rows}\n[缺失字幕](missing.srt)\n",
        encoding="utf-8",
    )
    report = audit_project_assets(tmp_path)
    assert not report.ok
    assert any(f.category == "finals_script" and "missing.srt" in f.subject for f in report.errors)


def test_audit_cli_returns_nonzero_on_failure(tmp_path: Path):
    _build_minimal_project(tmp_path)
    (tmp_path / "assets/avatar/quyouli_real.png").unlink()
    assert main(["--root", str(tmp_path)]) == 1


def test_audit_warns_on_orphan_broll_and_strict_cli_fails(tmp_path: Path):
    _build_minimal_project(tmp_path)
    _write_jpg(tmp_path / "assets/broll/orphan_photo.jpg")
    credits_path = tmp_path / "assets/broll/CREDITS.md"
    credits_path.write_text(
        credits_path.read_text(encoding="utf-8") + "- `orphan_photo.jpg`: `Orphan.jpg` (CC BY-SA 4.0)\n",
        encoding="utf-8",
    )

    report = audit_project_assets(tmp_path)
    assert report.ok
    assert report.stats["unreferenced_broll_files"] == ["orphan_photo.jpg"]
    assert any(w.subject == "orphan_photo.jpg" for w in report.warnings)
    assert main(["--root", str(tmp_path)]) == 0
    assert main(["--root", str(tmp_path), "--strict"]) == 1


def test_audit_detects_missing_avatar_portrait_and_audio_asset(tmp_path: Path):
    _build_minimal_project(tmp_path)
    (tmp_path / "assets/avatar/quyouli_virtual_3d.png").unlink()
    (tmp_path / "assets/audio/sfx_broll_chime.wav").unlink()

    report = audit_project_assets(tmp_path)
    assert not report.ok
    avatar_subjects = {f.subject for f in report.errors if f.category == "avatar"}
    audio_subjects = {f.subject for f in report.errors if f.category == "audio"}
    assert "assets/avatar/quyouli_virtual_3d.png" in avatar_subjects
    assert "assets/audio/sfx_broll_chime.wav" in audio_subjects


def test_audit_detects_invalid_platform_profile(tmp_path: Path):
    _build_minimal_project(tmp_path)
    platforms_path = tmp_path / "config/platforms.yaml"
    data = yaml.safe_load(platforms_path.read_text(encoding="utf-8"))
    data["platforms"]["douyin"]["resolution"] = "bad"
    data["platforms"]["douyin"]["duration_sec"] = [60, 30]
    del data["platforms"]["weibo"]
    platforms_path.write_text(yaml.safe_dump(data, allow_unicode=True), encoding="utf-8")

    report = audit_project_assets(tmp_path)
    assert not report.ok
    platform_errors = [(f.subject, f.message) for f in report.errors if f.category == "platforms"]
    assert any(subj == "weibo" for subj, _ in platform_errors)
    assert any(subj == "douyin.resolution" for subj, _ in platform_errors)
    assert any(subj == "douyin.duration_sec" for subj, _ in platform_errors)

