"""Background job queue shared by the web workbench and stdio MCP server."""
from __future__ import annotations

import sys
import threading
import time
import uuid
from pathlib import Path
from typing import Any

from quzhou_ip import chat_render, studio_chat, studio_draft
from quzhou_ip.config_loader import (  # noqa: F401
    PROJECT_ROOT,
    load_platforms,
    load_runtime,
    macos_avatar_provider,
)
from quzhou_ip.asset_catalog import library
from quzhou_ip.errors import ServiceError
from quzhou_ip.pipeline import recompose_campaign, run_campaign
from quzhou_ip.storyboard import BoardRequest, update_board
from quzhou_ip.studio_ai import StudioAI


class StudioJobManager:
    def __init__(self, root: Path = PROJECT_ROOT) -> None:
        self.root = root
        self._lock = threading.Lock()
        self._gpu_lock = threading.Lock()
        self._jobs: dict[str, dict[str, Any]] = {}

    def start_generate(self, payload: dict[str, Any]) -> dict[str, Any]:
        approved = studio_draft.prepare(payload['draft'], self.root, final=True) if 'draft' in payload else None
        ai = None
        if 'ai' in payload:
            if sys.platform == 'darwin' and not payload.get('avatar_provider'):
                payload['avatar_provider'] = macos_avatar_provider(load_runtime(root=self.root)['avatar'])
            ai = StudioAI.parse_job(payload.pop('ai'), payload.get('avatar_provider'), bool(payload.get('skip_video')))
        job_id = uuid.uuid4().hex[:10]
        queued = self._gpu_lock.locked()
        job = {
            "job_id": job_id,
            "kind": "generate",
            "status": "running",
            "created_at": time.time(),
            "note": "排队中，等待当前本地 GPU 任务完成..." if queued else "正在生成全平台文案、封面、配音与数字人成片...",
            "result": None,
            "error": None,
        }
        with self._lock:
            self._jobs[job_id] = job

        def _worker() -> None:
            try:
                with self._gpu_lock:
                    with self._lock:
                        self._jobs[job_id]["note"] = "正在生成全平台文案、封面、配音与数字人成片..."
                    res = run_campaign(
                        studio_ai=ai,
                        approved_pack=approved,
                        topic_id=payload.get("topic_id") or None,
                        custom_brief=(payload.get("custom_brief") or "").strip() or None,
                        platforms=payload.get("platforms") or None,
                        video_platforms=payload.get("video_platforms") or ["douyin"],
                        avatar_provider=payload.get("avatar_provider") or None,
                        avatar_style=payload.get("avatar_style") or None,
                        tts_provider=payload.get("tts_provider") or None,
                        voice_id=payload.get("voice_id") or None,
                        skip_video=bool(payload.get("skip_video", False)),
                        cinematic_edit=payload.get("cinematic_edit"),
                        root=self.root,
                    )
                with self._lock:
                    self._jobs[job_id]["status"] = "completed"
                    self._jobs[job_id]["note"] = f"生成完成：{res['campaign_id']}"
                    self._jobs[job_id]["result"] = res
            except Exception as exc:
                with self._lock:
                    self._jobs[job_id]["status"] = "failed"
                    self._jobs[job_id]["note"] = "生成失败"
                    self._jobs[job_id]["error"] = (
                        str(exc) if ai is None or isinstance(exc, ServiceError)
                        else '生成失败，请检查本机 Chrome、FFmpeg、素材和引擎配置。'
                    )

        threading.Thread(target=_worker, daemon=True).start()
        return dict(job)

    def start_recompose(self, payload: dict[str, Any]) -> dict[str, Any]:
        job_id = uuid.uuid4().hex[:10]
        campaign_id = str(payload.get("campaign_id", "")).strip()
        redrive = bool(payload.get("redrive_avatar", False))
        queued = self._gpu_lock.locked()
        running_note = (
            "正在零额度重新混剪配乐与实景画卡..."
            if not redrive
            else "正在零额度重新驱动多动作库与混剪..."
        )
        job = {
            "job_id": job_id,
            "kind": "recompose",
            "status": "running",
            "created_at": time.time(),
            "note": "排队中，等待当前本地 GPU 任务完成..." if queued else running_note,
            "result": None,
            "error": None,
        }
        with self._lock:
            self._jobs[job_id] = job

        def _worker() -> None:
            try:
                with self._gpu_lock:
                    with self._lock:
                        self._jobs[job_id]["note"] = running_note
                    src_dir = self.root / "output" / campaign_id
                    res = recompose_campaign(
                        campaign_dir=src_dir,
                        video_platforms=payload.get("video_platforms") or None,
                        cinematic_edit=True,
                        redrive_avatar=redrive,
                        root=self.root,
                    )
                with self._lock:
                    self._jobs[job_id]["status"] = "completed"
                    self._jobs[job_id]["note"] = f"混剪完成：{res['campaign_id']}"
                    self._jobs[job_id]["result"] = res
            except Exception as exc:
                with self._lock:
                    self._jobs[job_id]["status"] = "failed"
                    self._jobs[job_id]["note"] = "混剪失败"
                    self._jobs[job_id]["error"] = str(exc)

        threading.Thread(target=_worker, daemon=True).start()
        return dict(job)

    def start_chat_render(self, req: studio_chat.RenderRequest | studio_chat.BatchRenderRequest) -> dict[str, Any]:
        req.draft.check_assets(library(self.root))
        renders = req.renders() if isinstance(req, studio_chat.BatchRenderRequest) else [req]
        multiple = len(renders) > 1
        labels = load_platforms(self.root) if multiple else {}
        job_id = uuid.uuid4().hex[:10]
        job = dict(job_id=job_id, kind='chat', status='running', created_at=time.time(),
                   note='等待本机渲染…', result=None, error=None)
        with self._lock:
            if any(j['kind'] == 'chat' and j['status'] == 'running' for j in self._jobs.values()):
                raise ServiceError('已有一份对话稿在渲染，请等它完成。')
            self._jobs[job_id] = job

        def progress(note: str) -> None:
            with self._lock:
                job['note'] = note

        def worker() -> None:
            result = None
            failures = []
            with self._gpu_lock:
                for index, render in enumerate(renders, 1):
                    label = labels.get(render.platform, {}).get('label', render.platform)
                    prefix = f'{index}/{len(renders)} · {label}：' if multiple else ''
                    progress(f'{prefix}开始渲染')
                    try:
                        output = chat_render.render(render, self.root, lambda note: progress(prefix + note))
                        if result is None:
                            result = output
                    except Exception as exc:
                        error = str(exc) if isinstance(exc, ServiceError) else '请检查本机 Chrome、FFmpeg、中文语音和素材。草稿仍可修改后重试。'
                        failures.append(f'{label}：{error}' if multiple else error)
            with self._lock:
                if failures:
                    note = (f'已导出 {len(renders) - len(failures)}/{len(renders)} 个平台，成功成片已保存到历史'
                            if multiple else '对话出片失败')
                    job.update(status='failed', note=note, result=result, error='；'.join(failures))
                else:
                    note = f'已导出 {len(renders)} 个平台' if multiple else '小礼的短片已生成'
                    job.update(status='completed', note=note, result=result)

        threading.Thread(target=worker, daemon=True).start()
        return dict(job)

    def start_board(self, request: BoardRequest) -> dict[str, Any]:
        job_id = uuid.uuid4().hex[:10]
        job = dict(job_id=job_id, kind='board', status='running', created_at=time.time(),
                   note='正在处理分镜…', result=None, error=None)
        with self._lock:
            self._jobs[job_id] = job

        def worker() -> None:
            try:
                with self._gpu_lock:
                    result = update_board(request, self.root)
                with self._lock:
                    job.update(status='completed', note='分镜已更新', result=result)
            except Exception as exc:
                with self._lock:
                    job.update(status='failed', note='分镜处理失败', error=str(exc) if isinstance(exc, ServiceError)
                               else '无法处理分镜，请检查本地素材、FFmpeg 和中文字体。')

        threading.Thread(target=worker, daemon=True).start()
        return dict(job)

    def get_job(self, job_id: str) -> dict[str, Any] | None:
        with self._lock:
            job = self._jobs.get(job_id)
            if job is None:
                return None
            out = dict(job)
            out["elapsed_sec"] = round(time.time() - float(job["created_at"]), 1)
            return out

    def active_count(self) -> int:
        with self._lock:
            return sum(1 for item in self._jobs.values() if item.get("status") == "running")
