from __future__ import annotations

from http.server import ThreadingHTTPServer
import json
from pathlib import Path
import shutil
import subprocess
import threading
import urllib.error
import urllib.request

import pytest

from quzhou_ip.studio_server import create_studio_server


def _make_sample_video(path: Path, duration_sec: float = 4.0) -> None:
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            f"color=c=#1C3D3A:s=640x360:d={duration_sec}:r=25",
            "-f",
            "lavfi",
            "-i",
            f"sine=frequency=440:duration={duration_sec}",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-shortest",
            str(path),
        ],
        check=True,
    )


def _build_multipart(fields: list[tuple[str, str]], files: list[tuple[str, str, str, bytes]]) -> tuple[str, bytes]:
    boundary = "----QuzhouLiveSlicerTestBoundary7MA4YWxkTrZu0gW"
    chunks: list[bytes] = []
    for name, value in fields:
        chunks.append(f"--{boundary}\r\n".encode("utf-8"))
        chunks.append(f'Content-Disposition: form-data; name="{name}"\r\n\r\n'.encode("utf-8"))
        chunks.append(value.encode("utf-8") + b"\r\n")
    for name, filename, content_type, data in files:
        chunks.append(f"--{boundary}\r\n".encode("utf-8"))
        chunks.append(
            f'Content-Disposition: form-data; name="{name}"; filename="{filename}"\r\n'
            f"Content-Type: {content_type}\r\n\r\n".encode("utf-8")
        )
        chunks.append(data + b"\r\n")
    chunks.append(f"--{boundary}--\r\n".encode("utf-8"))
    return f"multipart/form-data; boundary={boundary}", b"".join(chunks)


def _start_server(root: Path, monkeypatch: pytest.MonkeyPatch, token: str = "secret-token") -> tuple[ThreadingHTTPServer, str]:
    monkeypatch.setenv("QUZHOU_STUDIO_TOKEN", token)
    server = create_studio_server("127.0.0.1", 0, root=root)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    host, port = server.server_address
    return server, f"http://{host}:{port}"


def test_overview_exposes_eight_structured_topics_and_live_slicer_capability(monkeypatch: pytest.MonkeyPatch):
    root = Path(__file__).resolve().parents[1]
    server, base = _start_server(root, monkeypatch, token="")
    try:
        with urllib.request.urlopen(f"{base}/api/overview", timeout=10) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        assert data["capabilities"]["live_slicer"] is True
        topics = data["topics"]
        assert len(topics) == 8
        regions = " ".join(t.get("region", "") for t in topics)
        for county in ("柯城", "衢江", "龙游", "江山", "常山", "开化"):
            assert county in regions
        assert all(t.get("duration_label") and len(t.get("itinerary", [])) >= 3 for t in topics)
    finally:
        server.shutdown()
        server.server_close()


@pytest.mark.skipif(not shutil.which("ffmpeg") or not shutil.which("ffprobe"), reason="requires FFmpeg")
def test_live_slicer_http_upload_analyze_export_roundtrip(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    server, base = _start_server(tmp_path, monkeypatch, token="tok-live")
    sample_mp4 = tmp_path / "input_live.mp4"
    _make_sample_video(sample_mp4, duration_sec=4.0)
    sample_srt = (
        "1\n00:00:00,000 --> 00:00:02,000\n"
        "欢迎来到衢州水亭门夜游直播间，先看城楼蓝调机位！\n\n"
        "2\n00:00:02,000 --> 00:00:04,000\n"
        "再去马站底分一只炭炉烤饼配常山双柚汁，评论区告诉我你想先吃啥？\n"
    )
    try:
        # 1. GET sources
        with urllib.request.urlopen(f"{base}/api/live-slicer/sources", timeout=10) as resp:
            sources_data = json.loads(resp.read().decode("utf-8"))
        assert "sources" in sources_data

        # 2. Unauthorized upload must return 401
        ct, body = _build_multipart(
            [("title", "测试直播回放"), ("srt", sample_srt)],
            [("file", "live.mp4", "video/mp4", sample_mp4.read_bytes())],
        )
        req_unauth = urllib.request.Request(
            f"{base}/api/live-slicer/upload",
            data=body,
            headers={"Content-Type": ct},
            method="POST",
        )
        with pytest.raises(urllib.error.HTTPError) as exc_info:
            urllib.request.urlopen(req_unauth, timeout=10)
        assert exc_info.value.code == 401

        # 3. Authorized multipart upload
        req_upload = urllib.request.Request(
            f"{base}/api/live-slicer/upload",
            data=body,
            headers={"Content-Type": ct, "X-Studio-Token": "tok-live"},
            method="POST",
        )
        with urllib.request.urlopen(req_upload, timeout=15) as resp:
            uploaded = json.loads(resp.read().decode("utf-8"))
        assert uploaded["source_id"].startswith("upload:")
        assert uploaded["has_subtitles"] is True

        # 4. Analyze uploaded video
        analyze_req = urllib.request.Request(
            f"{base}/api/live-slicer/analyze",
            data=json.dumps({"source_id": uploaded["source_id"], "target_count": 2, "min_sec": 2, "max_sec": 4}).encode("utf-8"),
            headers={"Content-Type": "application/json", "X-Studio-Token": "tok-live"},
            method="POST",
        )
        with urllib.request.urlopen(analyze_req, timeout=20) as resp:
            analyzed = json.loads(resp.read().decode("utf-8"))
        assert analyzed["has_subtitles"] is True
        assert len(analyzed["slices"]) >= 1

        # 5. Export first slice as 9:16 with cover
        first_slice = analyzed["slices"][0]
        export_req = urllib.request.Request(
            f"{base}/api/live-slicer/export",
            data=json.dumps(
                {
                    "source_id": uploaded["source_id"],
                    "slices": [
                        {
                            "slice_id": first_slice["slice_id"],
                            "start_ms": first_slice["start_ms"],
                            "end_ms": first_slice["end_ms"],
                            "hook_title": first_slice["hook_title"],
                            "category": first_slice["category"],
                        }
                    ],
                    "aspect_mode": "9:16",
                    "burn_title_bar": True,
                    "burn_subtitles": True,
                    "generate_cover": True,
                    "show_disclosure": True,
                }
            ).encode("utf-8"),
            headers={"Content-Type": "application/json", "X-Studio-Token": "tok-live"},
            method="POST",
        )
        with urllib.request.urlopen(export_req, timeout=60) as resp:
            exported = json.loads(resp.read().decode("utf-8"))
        assert exported["total_exported"] == 1
        out = exported["slices"][0]
        assert out["resolution"] == "1080x1920"
        assert out["video_url"].startswith("/files/")
        assert out["cover_url"].startswith("/files/")

        # 6. Verify exported MP4 and PNG are actually served over /files/
        with urllib.request.urlopen(f"{base}{out['video_url']}", timeout=10) as resp:
            assert resp.status == 200
            assert len(resp.read()) > 1000
        with urllib.request.urlopen(f"{base}{out['cover_url']}", timeout=10) as resp:
            assert resp.status == 200
            assert resp.read().startswith(b"\x89PNG")
    finally:
        server.shutdown()
        server.server_close()
