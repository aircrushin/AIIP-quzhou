from __future__ import annotations

import json
import os
import signal
import socket
import subprocess
import sys
import threading
import time

import httpx
import pytest

from quzhou_ip.config_loader import PROJECT_ROOT
from quzhou_ip.studio_server import create_studio_server


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def test_desktop_app_flag_exposed_on_health_and_overview(monkeypatch):
    monkeypatch.setenv("QUZHOU_DESKTOP_APP", "1")
    port = _free_port()
    srv = create_studio_server(host="127.0.0.1", port=port, root=PROJECT_ROOT)
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()
    try:
        health = httpx.get(f"http://127.0.0.1:{port}/api/health", timeout=3.0).raise_for_status().json()
        assert health["status"] == "ok"
        assert health["desktop_app"] is True

        overview = httpx.get(f"http://127.0.0.1:{port}/api/overview", timeout=3.0).raise_for_status().json()
        assert overview["capabilities"]["desktop_app"] is True
        assert overview["capabilities"]["chat_workspace"] is True
    finally:
        srv.shutdown()
        srv.server_close()
        thread.join(timeout=2)


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX SIGTERM test")
def test_studio_server_handles_sigterm_cleanly():
    port = _free_port()
    env = {**os.environ, "QUZHOU_DESKTOP_APP": "1", "PYTHONUNBUFFERED": "1"}
    proc = subprocess.Popen(
        [sys.executable, "-m", "quzhou_ip.cli", "studio", "--host", "127.0.0.1", "--port", str(port)],
        cwd=str(PROJECT_ROOT),
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        deadline = time.time() + 10.0
        ready = False
        while time.time() < deadline:
            try:
                resp = httpx.get(f"http://127.0.0.1:{port}/api/health", timeout=0.5)
                if resp.status_code == 200 and resp.json().get("desktop_app") is True:
                    ready = True
                    break
            except Exception:
                time.sleep(0.1)
        assert ready, "studio server failed to become healthy"

        proc.send_signal(signal.SIGTERM)
        rc = proc.wait(timeout=5.0)
        assert rc == 0
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait(timeout=3.0)


@pytest.mark.skipif(sys.platform != "darwin", reason="macOS native desktop bundle test")
def test_macos_desktop_app_smoke():
    app_bin = PROJECT_ROOT / "衢有礼内容工坊.app/Contents/MacOS/QuYouliStudio"
    if not app_bin.is_file():
        pytest.skip("macOS app bundle not built yet (run scripts/build_macos_app.sh)")
    res = subprocess.run(
        [str(app_bin), "--smoke-test", "--project-root", str(PROJECT_ROOT)],
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert res.returncode == 0, f"smoke test failed: stdout={res.stdout!r} stderr={res.stderr!r}"
    report = json.loads(res.stdout)
    assert report["ok"] is True
    assert report["backend_stopped"] is True
    assert report["chatStatusOk"] is True
    assert report["isDesktopBridge"] is True
    assert report["desktopCapability"] is True
    assert report["chatWorkspace"] is True
    assert report["workspaceName"] == PROJECT_ROOT.name
    assert "衢有礼" in report["title"]


def test_macos_swift_sources_enforce_demo_reliability_invariants():
    sources_dir = PROJECT_ROOT / "desktop/macos/Sources"
    expected_files = [
        "WorkspaceResolver.swift",
        "BackendSupervisor.swift",
        "StudioWindowController.swift",
        "AppDelegate.swift",
        "main.swift",
    ]
    for name in expected_files:
        assert (sources_dir / name).is_file(), f"missing Swift source: {name}"

    window_src = (sources_dir / "StudioWindowController.swift").read_text(encoding="utf-8")
    assert "QuYouliStudioMainWindow" in window_src
    assert "setFrameAutosaveName" in window_src
    assert "shouldCascadeWindows = false" in window_src
    assert "ensureWindowVisibleOnScreen" in window_src
    assert "minimumWindowSize" in window_src
    assert "targetFrame == nil" in window_src
    assert "isExternalOpenableURL" in window_src
    assert "NSWorkspace.shared.open(url)" in window_src
    assert "webViewWebContentProcessDidTerminate" in window_src
    assert "WeakScriptMessageHandler" in window_src
    assert "isInsideRoot" in window_src

    supervisor_src = (sources_dir / "BackendSupervisor.swift").read_text(encoding="utf-8")
    assert "onUnexpectedTermination" in supervisor_src
    assert "stoppingIntentionally" in supervisor_src
    assert "\"status\"" in supervisor_src
    assert "SO_REUSEADDR" not in supervisor_src
    assert "CFNetworkCopySystemProxySettings" in supervisor_src
    assert "applySystemProxyEnvironment" in supervisor_src

    delegate_src = (sources_dir / "AppDelegate.swift").read_text(encoding="utf-8")
    assert "bootGeneration" in delegate_src
    assert "onUnexpectedTermination" in delegate_src
    assert 'keyEquivalent: "="' in delegate_src
    assert "copyStudioURL" in delegate_src
    assert "windowController?.cleanup()" in delegate_src


def test_build_macos_app_script_invariants():
    script = PROJECT_ROOT / "scripts/build_macos_app.sh"
    assert script.is_file()
    text = script.read_text(encoding="utf-8")
    assert "STAGED_BUNDLE" in text
    assert "NSMicrophoneUsageDescription" in text
    assert "NSAllowsLocalNetworking" in text
    assert "NSSupportsAutomaticGraphicsSwitching" in text
    assert "QuYouliProjectRoot" in text

    help_res = subprocess.run(
        ["zsh", str(script), "--help"],
        capture_output=True,
        text=True,
        timeout=10,
        check=False,
    )
    assert help_res.returncode == 0
    assert "build_macos_app.sh" in help_res.stdout

    syntax_res = subprocess.run(
        ["zsh", "-n", str(script)],
        capture_output=True,
        text=True,
        timeout=10,
        check=False,
    )
    assert syntax_res.returncode == 0, syntax_res.stderr


@pytest.mark.skipif(sys.platform != "darwin", reason="Swift compiler typecheck only runs on macOS")
def test_macos_swift_sources_typecheck():
    sources_dir = PROJECT_ROOT / "desktop/macos/Sources"
    sources = [
        str(sources_dir / "WorkspaceResolver.swift"),
        str(sources_dir / "BackendSupervisor.swift"),
        str(sources_dir / "StudioWindowController.swift"),
        str(sources_dir / "AppDelegate.swift"),
        str(sources_dir / "main.swift"),
    ]
    arch = os.uname().machine
    res = subprocess.run(
        [
            "swiftc",
            "-typecheck",
            "-swift-version",
            "5",
            "-parse-as-library",
            "-target",
            f"{arch}-apple-macosx13.0",
            "-framework",
            "AppKit",
            "-framework",
            "WebKit",
            "-framework",
            "Foundation",
            *sources,
        ],
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert res.returncode == 0, f"swiftc typecheck failed: {res.stderr}"

