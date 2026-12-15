"""Tests for per-harness local session history storage and Studio HTTP endpoints."""
from __future__ import annotations

import json
import threading
from pathlib import Path

import httpx
import pytest

from quzhou_ip import local_harness
from quzhou_ip.config_loader import PROJECT_ROOT
from quzhou_ip.harness_history import (  # noqa: E501
    HARNESS_PROVIDERS,
    HarnessHistoryError,
    HarnessHistoryStore,
)
from quzhou_ip.studio_server import create_studio_server


@pytest.fixture
def isolated_history_dir(tmp_path: Path) -> Path:
    return tmp_path / "harness_history"


@pytest.fixture
def history_server(monkeypatch, isolated_history_dir: Path):
    monkeypatch.setenv("QUZHOU_STUDIO_TOKEN", "hist-token")
    monkeypatch.setenv("QUZHOU_LOCAL_CHAT", "1")
    srv = create_studio_server("127.0.0.1", 0, root=PROJECT_ROOT, history_dir=isolated_history_dir)
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()
    url = f"http://127.0.0.1:{srv.server_port}"
    try:
        with httpx.Client(
            base_url=url,
            trust_env=False,
            headers={"Origin": url, "X-Studio-Token": "hist-token"},
        ) as client:
            yield client, isolated_history_dir
    finally:
        srv.shutdown()
        srv.server_close()
        thread.join(timeout=2)


def test_store_layout_persistence_and_validation(tmp_path: Path):
    store = HarnessHistoryStore(tmp_path / "harness_history", project_root=tmp_path)
    for provider in HARNESS_PROVIDERS:
        assert (tmp_path / "harness_history" / provider).is_dir()

    saved_claude = store.append_turn(
        provider="claude",
        prompt="夜游水亭门",
        reply="已规划三镜",
        draft={"title": "夜游水亭门", "shots": [{"text": "看灯", "scene": "shuitingmen_gate", "action": "action_idle"}]},
        platform="xiaohongshu",
        skill="storyboard",
        updated_draft=True,
        model="sonnet",
        mode="workspace-ro",
        cli_session_id="sess-claude-01",
        trace={"provider": "claude", "mode": "workspace-ro", "sandbox": "workspace-read-only", "command": ["claude"], "duration_ms": 120, "session_id": "sess-claude-01", "events": []},
    )
    record_id = saved_claude["record_id"]
    file_path = tmp_path / "harness_history" / "claude" / f"{record_id}.json"
    assert file_path.is_file()
    assert saved_claude["file_path"] == f"harness_history/claude/{record_id}.json"

    # Append second turn to the same Claude record
    store.append_turn(
        provider="claude",
        prompt="第二镜改活泼一点",
        reply="已微调第二镜",
        draft=None,
        platform="xiaohongshu",
        model="sonnet",
        mode="workspace-ro",
        cli_session_id="sess-claude-01",
        record_id=record_id,
    )

    # Save a separate Codex record and corrupt file to ensure resilience
    store.append_turn(
        provider="codex",
        prompt="介绍江郎山",
        reply="三爿石奇峰",
        draft=None,
        model="gpt-5.4",
        mode="sandbox",
        cli_session_id="should-not-persist-in-sandbox",
    )
    (tmp_path / "harness_history" / "local" / "corrupt.json").write_text("{broken", encoding="utf-8")

    listing_all = store.list_records()
    assert listing_all["history_dir"] == "harness_history"
    assert listing_all["counts"] == {"claude": 1, "codex": 1, "local": 0}
    assert len(listing_all["records"]) == 2

    listing_claude = store.list_records("claude")
    assert len(listing_claude["records"]) == 1
    assert listing_claude["records"][0]["turn_count"] == 2
    assert listing_claude["records"][0]["platform"] == "xiaohongshu"
    assert listing_claude["records"][0]["cli_session_id"] == "sess-claude-01"

    # Sandbox records must never persist cli_session_id
    listing_codex = store.list_records("codex")
    assert listing_codex["records"][0]["cli_session_id"] == ""

    detail = store.get_record("claude", record_id)
    assert len(detail["turns"]) == 2
    assert detail["draft"]["title"] == "夜游水亭门"

    # Update title and clear cli_session_id
    updated = store.update_record("claude", record_id, title="水亭门夜景精剪", cli_session_id="")
    assert updated["summary"]["title"] == "水亭门夜景精剪"
    assert updated["summary"]["cli_session_id"] == ""

    # Reject invalid providers and path traversal record IDs
    with pytest.raises(HarnessHistoryError) as bad_prov:
        store.list_records("shell")
    assert bad_prov.value.status == 400
    for bad_id in ("../secret", "a/b", "ab", "bad id", "..\\etc"):
        with pytest.raises(HarnessHistoryError) as bad_rec:
            store.get_record("claude", bad_id)
        assert bad_rec.value.status == 400

    # Delete record
    deleted = store.delete_record("claude", record_id)
    assert deleted["deleted"] is True
    assert not file_path.exists()
    with pytest.raises(HarnessHistoryError) as missing:
        store.get_record("claude", record_id)
    assert missing.value.status == 404


def test_studio_server_auto_persists_and_reads_per_harness_history(history_server, monkeypatch):
    client, history_dir = history_server

    # Overview advertises chat_history capability
    overview = client.get("/api/overview").raise_for_status().json()
    assert overview["capabilities"]["chat_history"] is True

    # Security checks on history routes
    assert client.post("/local/chat/history/list", headers={"Origin": "https://evil.example"}, json={}).status_code == 403
    assert client.post("/local/chat/history/list", headers={"X-Studio-Token": ""}, json={}).status_code == 401

    # 1) Local plan auto-saves under harness_history/local/
    r1 = client.post(
        "/local/chat/plan",
        json={"platform": "douyin", "provider": "local", "message": "夜游水亭门"},
    ).raise_for_status().json()
    assert "history" in r1
    local_id = r1["history"]["record_id"]
    assert r1["history"]["provider"] == "local"
    assert (history_dir / "local" / f"{local_id}.json").is_file()

    # Follow-up turn appends to the same local record
    r2 = client.post(
        "/local/chat/plan",
        json={
            "platform": "douyin",
            "provider": "local",
            "message": "再短一点",
            "draft": r1["draft"],
            "record_id": local_id,
        },
    ).raise_for_status().json()
    assert r2["history"]["record_id"] == local_id
    local_detail = client.post(
        "/local/chat/history/get",
        json={"provider": "local", "record_id": local_id},
    ).raise_for_status().json()
    assert len(local_detail["turns"]) == 2

    # 2) Mocked Claude streaming call auto-saves under harness_history/claude/ with trace & session_id
    def fake_stream(provider, prompt, schema, **kwargs):
        trace = {
            "provider": provider,
            "mode": kwargs.get("mode", "sandbox"),
            "sandbox": "workspace-read-only",
            "workspace": PROJECT_ROOT.name,
            "command": [provider, "-p"],
            "duration_ms": 88,
            "model": kwargs.get("model") or "sonnet",
            "session_id": "claude-native-sid-42",
            "events": [],
        }
        return {"reply": "已用 Claude 编排完成", "title": "", "shots": []}, trace

    monkeypatch.setattr(local_harness, "stream", fake_stream)
    claude_payload = {
        "platform": "xiaohongshu",
        "provider": "claude",
        "model": "sonnet",
        "mode": "workspace-ro",
        "message": "帮我分析水亭门卖点",
        "draft": None,
        "history": [],
    }
    preview = client.post("/local/chat/preview", json=claude_payload).raise_for_status().json()
    done_payload = None
    with client.stream(
        "POST",
        "/local/chat/stream",
        json=claude_payload,
        headers={"X-Studio-Reviewed": preview["fingerprint"]},
    ) as resp:
        assert resp.status_code == 200
        event_name = ""
        for line in resp.iter_lines():
            if line.startswith("event:"):
                event_name = line.split(":", 1)[1].strip()
            elif line.startswith("data:") and event_name == "done":
                done_payload = json.loads(line.split(":", 1)[1].strip())

    assert done_payload is not None
    claude_id = done_payload["history"]["record_id"]
    assert (history_dir / "claude" / f"{claude_id}.json").is_file()

    # List all and list filtered by harness
    listed = client.post("/local/chat/history/list", json={}).raise_for_status().json()
    assert listed["counts"] == {"claude": 1, "codex": 0, "local": 1}
    claude_only = client.post("/local/chat/history/list", json={"provider": "claude"}).raise_for_status().json()
    assert len(claude_only["records"]) == 1
    assert claude_only["records"][0]["cli_session_id"] == "claude-native-sid-42"

    # Update & delete via HTTP
    upd = client.post(
        "/local/chat/history/update",
        json={"provider": "claude", "record_id": claude_id, "title": "水亭门卖点复盘"},
    ).raise_for_status().json()
    assert upd["summary"]["title"] == "水亭门卖点复盘"

    # Simulate app restart: a brand-new server pointing to the same folder reads existing files
    srv2 = create_studio_server("127.0.0.1", 0, root=PROJECT_ROOT, history_dir=history_dir)
    t2 = threading.Thread(target=srv2.serve_forever, daemon=True)
    t2.start()
    url2 = f"http://127.0.0.1:{srv2.server_port}"
    try:
        with httpx.Client(base_url=url2, trust_env=False, headers={"Origin": url2, "X-Studio-Token": "hist-token"}) as c2:
            reloaded = c2.post("/local/chat/history/list", json={}).raise_for_status().json()
            assert reloaded["counts"] == {"claude": 1, "codex": 0, "local": 1}
            titles = {rec["record_id"]: rec["title"] for rec in reloaded["records"]}
            assert titles[claude_id] == "水亭门卖点复盘"
    finally:
        srv2.shutdown()
        srv2.server_close()
        t2.join(timeout=2)

    # Delete record
    client.post(
        "/local/chat/history/delete",
        json={"provider": "local", "record_id": local_id},
    ).raise_for_status()
    after_delete = client.post("/local/chat/history/list", json={}).raise_for_status().json()
    assert after_delete["counts"] == {"claude": 1, "codex": 0, "local": 0}
