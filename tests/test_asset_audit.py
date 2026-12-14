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
    _write_bytes(root / "assets/avatar/quyouli_action_master_25fps.mp4")
    _write_bytes(root / "assets/audio/guofeng_elegant.wav")
    _write_bytes(root / "assets/audio/sfx_broll_chime.wav")

    for action_id in ("zuoyi", "explain", "recommend", "idle"):
        _write_bytes(root / f"assets/avatar/actions/action_{action_id}_25fps.mp4")

    (root / "config/ip_persona.yaml").write_text(
        yaml.safe_dump(
            {
                "ip": {
                    "id": "quyouli",
                    "name": "衢有礼",
                    "nickname": "小礼",
                    "city_slogan": "南孔圣地·衢州有礼",
                    "traits": ["熟悉柯城、衢江、龙游、江山、常山、开化六县市区"],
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
                    "source_image": "assets/avatar/quyouli_real.png",
                    "base_video": "assets/avatar/quyouli_action_master_25fps.mp4",
                },
                "render": {
                    "bgm_file": "assets/audio/guofeng_elegant.wav",
                    "broll_sfx_file": "assets/audio/sfx_broll_chime.wav",
                },
            },
            allow_unicode=True,
        ),
        encoding="utf-8",
    )
    (root / "config/action_library.yaml").write_text(
        yaml.safe_dump(
            {
                "actions": [
                    {
                        "id": aid,
                        "label": aid,
                        "role": aid,
                        "video": f"assets/avatar/actions/action_{aid}_25fps.mp4",
                        "keywords": [aid],
                    }
                    for aid in ("zuoyi", "explain", "recommend", "idle")
                ]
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
                        "name": key,
                        "resolution": [1080, 1920],
                        "duration_range_sec": [30, 60],
                        "target_chars": [150, 260],
                        "cta": "关注小礼",
                    }
                    for key in ("douyin", "xiaohongshu", "wechat_channels", "bilibili")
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
                "city_profile": {
                    "name": "衢州",
                    "province": "浙江省",
                    "slogan": "南孔圣地·衢州有礼",
                    "transportation": ["高铁直达，具体班次以12306为准"],
                    "free_tour_policy": {
                        "name": "全球免费游衢州",
                        "summary": "具体开放日期与预约方式以衢州文旅官方最新公告为准",
                    },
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
    assert report.stats["broll_items"] >= 24
    assert report.stats["credited_files"] >= 25
    assert report.stats["action_items"] >= 4
    assert report.stats["knowledge_topics"] >= 5
    assert report.stats["finals_script_shots"] == 10
    assert set(report.stats["counties_covered"]) == set(QUZHOU_COUNTIES)


def test_credits_md_parses_all_25_entries():
    entries, duplicates = parse_credits_md(PROJECT_ROOT / "assets/broll/CREDITS.md")
    assert duplicates == []
    assert len(entries) >= 25
    assert all(entry.license for entry in entries.values())


def test_broll_selector_routes_kaihua_to_qianjiangyuan_not_longyou():
    cues = [
        SubtitleCue(index=1, start=0.0, end=2.0, text="欢迎来到衢州"),
        SubtitleCue(index=2, start=2.0, end=5.0, text="走进开化根宫佛国感受生态康养"),
        SubtitleCue(index=3, start=5.0, end=7.0, text="关注小礼带你玩透衢州"),
    ]
    plans = plan_broll_overlays(cues, root=PROJECT_ROOT)
    assert len(plans) == 1
    assert plans[0].asset_id == "qianjiangyuan_park"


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
    data["city_profile"]["free_tour_policy"]["summary"] = "全年免费随便去"
    data["topics"][0]["food_pairings"] = ["三头一掌"]
    data["topics"][0]["practical_tips"] = ["门票80元直接进"]
    kb_path.write_text(yaml.safe_dump(data, allow_unicode=True), encoding="utf-8")

    report = audit_project_assets(tmp_path)
    assert not report.ok
    compliance_msgs = [f.message for f in report.errors if f.category == "compliance"]
    assert any("free_tour_policy" in f.subject for f in report.errors)
    assert any("official announcement disclaimer" in msg for msg in compliance_msgs)
    assert any("mild-spice or cooling-drink" in msg for msg in compliance_msgs)
    assert any("hardcoded ticket price" in msg for msg in compliance_msgs)


def test_audit_cli_returns_nonzero_on_failure(tmp_path: Path):
    _build_minimal_project(tmp_path)
    (tmp_path / "assets/avatar/quyouli_real.png").unlink()
    assert main(["--root", str(tmp_path)]) == 1
