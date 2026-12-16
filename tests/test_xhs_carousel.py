from __future__ import annotations

import io
import json
import threading
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

import pytest

from quzhou_ip.config_loader import PROJECT_ROOT
from quzhou_ip.content_generator import generate_campaign_pack
from quzhou_ip.engines.xhs_carousel import (
    CAROUSEL_HEIGHT,
    CAROUSEL_WIDTH,
    SLIDE_SPECS,
    build_carousel_plan,
    load_carousel_slides,
    render_slide_html,
    render_xhs_carousel,
)
from quzhou_ip.pipeline import generate_campaign_xhs_carousel
from quzhou_ip.studio_server import create_studio_server, load_campaign_detail


def test_build_carousel_plan_uses_real_scenes_and_compliance_for_builtin_topic():
    pack = generate_campaign_pack(topic_id="ancient_city_night", selected_platforms=["xiaohongshu"])
    script = pack.scripts["xiaohongshu"]
    plan = build_carousel_plan(pack, script, root=PROJECT_ROOT)

    assert plan["hero_scene"] is not None
    assert plan["hero_scene"]["_media_path"].is_file()
    assert len(plan["route_stops"]) == 3
    assert all(stop["media_path"] and stop["media_path"].is_file() for stop in plan["route_stops"])
    assert len(plan["spot_cards"]) == 2
    assert len(plan["food_cards"]) == 3
    assert len(plan["food_photos"]) == 3
    assert len(plan["tips"]) == 4
    assert any("全球免费游衢州" in tip["text"] for tip in plan["tips"])


def test_build_carousel_plan_handles_custom_brief_without_builtin_topic():
    pack = generate_campaign_pack(
        custom_brief="带家人周末来江郎山和廿八都古镇玩，晚上吃炭炉烤饼配双柚汁",
        selected_platforms=["xiaohongshu"],
    )
    script = pack.scripts["xiaohongshu"]
    plan = build_carousel_plan(pack, script, root=PROJECT_ROOT)

    assert plan["hero_scene"] is not None
    assert plan["hero_scene"]["id"] in {"jianglang_mountain", "nianbadu_town"}
    assert len(plan["route_stops"]) == 3
    assert len(plan["tips"]) == 4


def test_render_slide_html_covers_all_five_roles():
    pack = generate_campaign_pack(topic_id="xianla_food_tour", selected_platforms=["xiaohongshu"])
    script = pack.scripts["xiaohongshu"]
    plan = build_carousel_plan(pack, script, root=PROJECT_ROOT)

    for idx, (role, _label, _filename) in enumerate(SLIDE_SPECS, start=1):
        doc = render_slide_html(role, plan, portrait_uri="data:image/png;base64,AA==")
        assert f"0{idx} / 05" in doc
        assert f"width: {CAROUSEL_WIDTH}px" in doc
        assert f"height: {CAROUSEL_HEIGHT}px" in doc


def test_render_xhs_carousel_writes_manifest_and_five_slides(tmp_path, monkeypatch):
    pack = generate_campaign_pack(topic_id="lanke_go_mountain", selected_platforms=["xiaohongshu"])
    script = pack.scripts["xiaohongshu"]

    def fake_render_html(html_content, output_png, width, height, edge_browser_path, transparent=False):
        assert width == CAROUSEL_WIDTH
        assert height == CAROUSEL_HEIGHT
        output_png.parent.mkdir(parents=True, exist_ok=True)
        output_png.write_bytes(b"\x89PNG\r\n\x1a\nfake-slide")
        return output_png

    monkeypatch.setattr("quzhou_ip.engines.xhs_carousel._render_html_to_png", fake_render_html)
    out_dir = tmp_path / "carousel"
    res = render_xhs_carousel(
        pack=pack,
        script=script,
        output_dir=out_dir,
        edge_browser_path="chrome",
        root=PROJECT_ROOT,
    )
    assert len(res["slides"]) == 5
    manifest_path = Path(res["manifest_path"])
    assert manifest_path.is_file()
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert manifest["aspect_ratio"] == "3:4"
    assert len(manifest["slides"]) == 5

    loaded = load_carousel_slides(out_dir)
    assert [s["role"] for s in loaded] == ["cover", "route", "spots", "food", "tips"]
    assert all(s["file_path"].is_file() for s in loaded)


def test_studio_server_carousel_generate_and_zip_download(tmp_path, monkeypatch):
    # 创建最小项目根目录结构以隔离测试输出
    for rel in ("config", "knowledge", "assets"):
        (tmp_path / rel).symlink_to(PROJECT_ROOT / rel)
    cid = "20261216_000001_ancient_city_night"
    cdir = tmp_path / "output" / cid
    cdir.mkdir(parents=True, exist_ok=True)

    pack = generate_campaign_pack(topic_id="ancient_city_night", selected_platforms=["xiaohongshu"])
    pack = pack.model_copy(update={"campaign_id": cid})
    (cdir / "campaign_pack.json").write_text(pack.model_dump_json(indent=2), encoding="utf-8")
    pub_dir = cdir / "publish_bundle" / "xiaohongshu"
    pub_dir.mkdir(parents=True, exist_ok=True)
    (pub_dir / "copywriting.md").write_text("# 小红书测试文案\n", encoding="utf-8")

    def fake_render_html(html_content, output_png, width, height, edge_browser_path, transparent=False):
        output_png.parent.mkdir(parents=True, exist_ok=True)
        output_png.write_bytes(b"\x89PNG\r\n\x1a\n" + output_png.name.encode("utf-8"))
        return output_png

    monkeypatch.setattr("quzhou_ip.engines.xhs_carousel._render_html_to_png", fake_render_html)
    monkeypatch.delenv("QUZHOU_STUDIO_TOKEN", raising=False)

    server = create_studio_server(host="127.0.0.1", port=0, root=tmp_path)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        base = f"http://127.0.0.1:{port}"
        # POST /api/xiaohongshu-cards 生成 5 图
        req = urllib.request.Request(
            f"{base}/api/xiaohongshu-cards",
            data=json.dumps({"campaign_id": cid}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=10) as resp:
            assert resp.status == 200
            payload = json.loads(resp.read().decode("utf-8"))
        assert len(payload["slides"]) == 5
        assert payload["zip_url"].startswith(f"/api/campaigns/{cid}/carousel.zip")

        # load_campaign_detail 暴露 carousel_slides 和 carousel_zip_url
        detail = load_campaign_detail(cid, root=tmp_path)
        assert detail is not None
        xhs = detail["platforms"]["xiaohongshu"]
        assert len(xhs["carousel_slides"]) == 5
        assert xhs["carousel_zip_url"] == payload["zip_url"]

        # GET /api/campaigns/<cid>/carousel.zip 返回包含 5 图 + 文案的 ZIP
        with urllib.request.urlopen(f"{base}{payload['zip_url']}", timeout=10) as zresp:
            assert zresp.status == 200
            assert zresp.headers.get("Content-Type") == "application/zip"
            raw_zip = zresp.read()
        with zipfile.ZipFile(io.BytesIO(raw_zip)) as zf:
            names = zf.namelist()
            assert len([n for n in names if n.endswith(".png")]) == 5
            assert "小红书发布文案.md" in names

        # 路径穿越防护
        bad_req = urllib.request.Request(
            f"{base}/api/xiaohongshu-cards",
            data=json.dumps({"campaign_id": "../etc"}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with pytest.raises(urllib.error.HTTPError) as exc_info:
            urllib.request.urlopen(bad_req, timeout=10)
        assert exc_info.value.code == 400
    finally:
        server.shutdown()
        server.server_close()


def test_generate_campaign_xhs_carousel_rejects_invalid_id(tmp_path):
    with pytest.raises(ValueError):
        generate_campaign_xhs_carousel("../bad", root=tmp_path)
