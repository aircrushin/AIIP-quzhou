from __future__ import annotations

import json
import logging
import os
import re
import threading
import time
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any

from quzhou_ip.config_loader import PROJECT_ROOT

logger = logging.getLogger(__name__)

HARNESS_HISTORY_DIR_NAME = "harness_history"
HARNESS_HISTORY_ROOT = PROJECT_ROOT / HARNESS_HISTORY_DIR_NAME
ONLINE_PROVIDERS = ("claude", "codex")
HARNESS_PROVIDERS = (*ONLINE_PROVIDERS, "local")
DEFAULT_AGENT_MODE = "sandbox"
VALID_AGENT_MODES = ("sandbox", "workspace-ro", "workspace-write")
RECORD_ID_RE = re.compile(r"^[A-Za-z0-9_-]{4,80}$")
MAX_TITLE_CHARS = 60
MAX_SNIPPET_CHARS = 120


class HarnessHistoryError(ValueError):
    def __init__(self, message: str, status: int = 400) -> None:
        super().__init__(message)
        self.status = status


def normalize_agent_mode(mode: Any) -> str:
    cleaned = str(mode or "").strip().lower()
    if cleaned in VALID_AGENT_MODES:
        return cleaned
    return DEFAULT_AGENT_MODE


def validate_harness_provider(provider: Any) -> str:
    cleaned = str(provider or "").strip().lower()
    if cleaned not in HARNESS_PROVIDERS:
        raise HarnessHistoryError(f"不支持的 harness 类型: {provider}", status=400)
    return cleaned


def is_valid_record_id(record_id: Any) -> bool:
    return isinstance(record_id, str) and bool(RECORD_ID_RE.fullmatch(record_id.strip()))


def validate_record_id(record_id: Any) -> str:
    cleaned = str(record_id or "").strip()
    if not cleaned or not RECORD_ID_RE.fullmatch(cleaned):
        raise HarnessHistoryError("历史记录 ID 格式无效。", status=400)
    return cleaned


def generate_record_id() -> str:
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    suffix = uuid.uuid4().hex[:8]
    return f"{stamp}_{suffix}"


def _derive_title(draft: dict[str, Any] | None, prompt: str, fallback: str = "未命名会话") -> str:
    if isinstance(draft, dict):
        title = str(draft.get("title") or "").strip()
        if title:
            return title[:MAX_TITLE_CHARS]
    cleaned_prompt = " ".join(str(prompt or "").split()).strip()
    if cleaned_prompt:
        return cleaned_prompt[:MAX_TITLE_CHARS]
    return fallback


def _truncate(text: Any, limit: int = MAX_SNIPPET_CHARS) -> str:
    cleaned = " ".join(str(text or "").split()).strip()
    if len(cleaned) <= limit:
        return cleaned
    return cleaned[: limit - 1] + "…"


class HarnessHistoryStore:
    """File-based per-harness session history store inside the project folder."""

    def __init__(
        self,
        root: Path = HARNESS_HISTORY_ROOT,
        project_root: Path | None = None,
    ) -> None:
        self.root = Path(root)
        self.project_root = Path(project_root) if project_root is not None else PROJECT_ROOT
        self._lock = threading.Lock()
        self.ensure_layout()

    def ensure_layout(self) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        for provider in HARNESS_PROVIDERS:
            (self.root / provider).mkdir(parents=True, exist_ok=True)

    def relative_root(self) -> str:
        try:
            return self.root.resolve().relative_to(self.project_root.resolve()).as_posix()
        except ValueError:
            return self.root.name

    def _record_path(self, provider: str, record_id: str) -> Path:
        clean_provider = validate_harness_provider(provider)
        clean_id = validate_record_id(record_id)
        provider_dir = (self.root / clean_provider).resolve()
        target = (provider_dir / f"{clean_id}.json").resolve()
        if target.parent != provider_dir:
            raise HarnessHistoryError("历史记录路径非法。", status=400)
        return target

    def _relative_file_path(self, path: Path) -> str:
        for base in (self.project_root, self.root):
            try:
                return path.resolve().relative_to(base.resolve()).as_posix()
            except ValueError:
                continue
        return path.name

    def _read_json(self, path: Path) -> dict[str, Any] | None:
        if not path.is_file():
            return None
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                return raw
        except Exception as exc:
            logger.warning("Skip unreadable harness history file %s: %s", path, exc)
        return None

    def _write_json(self, path: Path, payload: dict[str, Any]) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = path.with_suffix(f".{uuid.uuid4().hex[:8]}.tmp")
        tmp_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp_path, path)

    def _summarize(self, record: dict[str, Any], path: Path) -> dict[str, Any]:
        turns = record.get("turns") if isinstance(record.get("turns"), list) else []
        draft = record.get("draft") if isinstance(record.get("draft"), dict) else None
        shots = draft.get("shots") if draft and isinstance(draft.get("shots"), list) else []
        last_turn = turns[-1] if turns and isinstance(turns[-1], dict) else {}
        provider = str(record.get("provider") or path.parent.name)
        record_id = str(record.get("record_id") or path.stem)
        created_at = float(record.get("created_at") or path.stat().st_mtime)
        updated_at = float(record.get("updated_at") or created_at)
        platform = str(record.get("platform") or (draft.get("platform") if draft else "") or "douyin")
        return {
            "record_id": record_id,
            "provider": provider,
            "title": str(record.get("title") or _derive_title(draft, str(last_turn.get("prompt") or last_turn.get("message") or ""))),
            "mode": normalize_agent_mode(record.get("mode") or DEFAULT_AGENT_MODE),
            "model": str(record.get("model") or last_turn.get("model") or ""),
            "cli_session_id": str(record.get("cli_session_id") or ""),
            "turn_count": len(turns),
            "shot_count": len(shots),
            "platform": platform,
            "last_prompt": _truncate(last_turn.get("prompt") or last_turn.get("message") or ""),
            "last_reply": _truncate(last_turn.get("reply") or ""),
            "created_at": created_at,
            "updated_at": updated_at,
            "file_path": self._relative_file_path(path),
        }

    def list_records(self, provider: str | None = None) -> dict[str, Any]:
        self.ensure_layout()
        selected_provider = validate_harness_provider(provider) if provider else None
        counts: dict[str, int] = {item: 0 for item in HARNESS_PROVIDERS}
        records: list[dict[str, Any]] = []

        with self._lock:
            for harness in HARNESS_PROVIDERS:
                folder = self.root / harness
                if not folder.is_dir():
                    continue
                for path in folder.glob("*.json"):
                    data = self._read_json(path)
                    if data is None:
                        continue
                    counts[harness] += 1
                    if selected_provider and harness != selected_provider:
                        continue
                    records.append(self._summarize(data, path))

        records.sort(key=lambda item: (item["updated_at"], item["record_id"]), reverse=True)
        return {
            "history_dir": self.relative_root(),
            "absolute_dir": str(self.root.resolve()),
            "providers": list(HARNESS_PROVIDERS),
            "counts": counts,
            "records": records,
        }

    def get_record(self, provider: str, record_id: str) -> dict[str, Any]:
        clean_provider = validate_harness_provider(provider)
        clean_id = validate_record_id(record_id)
        path = self._record_path(clean_provider, clean_id)
        with self._lock:
            data = self._read_json(path)
        if data is None:
            raise HarnessHistoryError(f"未找到历史会话记录: {clean_provider}/{clean_id}", status=404)
        data = dict(data)
        data.setdefault("record_id", clean_id)
        data.setdefault("provider", clean_provider)
        data.setdefault("platform", "douyin")
        data["file_path"] = self._relative_file_path(path)
        return data

    def append_turn(
        self,
        *,
        provider: str,
        prompt: str,
        reply: str,
        draft: dict[str, Any] | None,
        fallback_draft: dict[str, Any] | None = None,
        platform: str = "douyin",
        skill: str = "",
        updated_draft: bool | None = None,
        model: str = "",
        mode: str = DEFAULT_AGENT_MODE,
        cli_session_id: str = "",
        trace: dict[str, Any] | None = None,
        record_id: str = "",
    ) -> dict[str, Any]:
        clean_provider = validate_harness_provider(provider)
        clean_mode = normalize_agent_mode(mode) if clean_provider != "local" else DEFAULT_AGENT_MODE
        clean_platform = str(platform or "douyin").strip() or "douyin"
        now = time.time()
        now_ms = int(now * 1000)
        resolved_model = str(model or (trace.get("model") if isinstance(trace, dict) else "") or "").strip()
        resolved_cli_session = ""
        if clean_provider != "local" and clean_mode != DEFAULT_AGENT_MODE:
            resolved_cli_session = str(
                cli_session_id or (trace.get("session_id") if isinstance(trace, dict) else "") or ""
            ).strip()

        turn_entry: dict[str, Any] = {
            "id": f"turn-{now_ms}-{uuid.uuid4().hex[:6]}",
            "prompt": str(prompt or ""),
            "reply": str(reply or ""),
            "provider": clean_provider,
            "createdAt": now_ms,
        }
        if resolved_model:
            turn_entry["model"] = resolved_model
        if clean_mode != DEFAULT_AGENT_MODE:
            turn_entry["mode"] = clean_mode
        if resolved_cli_session:
            turn_entry["sessionId"] = resolved_cli_session
        if skill:
            turn_entry["skill"] = str(skill)
        if updated_draft is not None:
            turn_entry["updatedDraft"] = bool(updated_draft)
        if isinstance(trace, dict):
            turn_entry["trace"] = trace

        with self._lock:
            self.ensure_layout()
            if record_id:
                clean_id = validate_record_id(record_id)
                path = self._record_path(clean_provider, clean_id)
                existing = self._read_json(path)
            else:
                clean_id = generate_record_id()
                path = self._record_path(clean_provider, clean_id)
                existing = None

            if existing is None:
                effective_draft = draft if draft is not None else fallback_draft
                record: dict[str, Any] = {
                    "record_id": clean_id,
                    "provider": clean_provider,
                    "title": _derive_title(effective_draft, prompt),
                    "platform": clean_platform,
                    "mode": clean_mode,
                    "model": resolved_model,
                    "cli_session_id": resolved_cli_session,
                    "created_at": now,
                    "updated_at": now,
                    "draft": effective_draft,
                    "turns": [turn_entry],
                }
            else:
                turns = existing.get("turns") if isinstance(existing.get("turns"), list) else []
                turns.append(turn_entry)
                effective_draft = draft if draft is not None else existing.get("draft")
                if effective_draft is None and fallback_draft is not None:
                    effective_draft = fallback_draft
                record = {
                    "record_id": clean_id,
                    "provider": clean_provider,
                    "title": str(existing.get("title") or _derive_title(effective_draft, prompt)),
                    "platform": clean_platform or str(existing.get("platform") or "douyin"),
                    "mode": clean_mode,
                    "model": resolved_model or str(existing.get("model") or ""),
                    "cli_session_id": resolved_cli_session or str(existing.get("cli_session_id") or ""),
                    "created_at": float(existing.get("created_at") or now),
                    "updated_at": now,
                    "draft": effective_draft,
                    "turns": turns,
                }
                if isinstance(draft, dict) and str(draft.get("title") or "").strip():
                    record["title"] = str(draft["title"]).strip()[:MAX_TITLE_CHARS]

            self._write_json(path, record)
            summary = self._summarize(record, path)

        return {
            "record_id": clean_id,
            "provider": clean_provider,
            "file_path": summary["file_path"],
            "summary": summary,
            "turn": turn_entry,
        }

    def update_record(
        self,
        provider: str,
        record_id: str,
        *,
        draft: dict[str, Any] | None = None,
        title: str | None = None,
        platform: str | None = None,
        cli_session_id: str | None = None,
    ) -> dict[str, Any]:
        clean_provider = validate_harness_provider(provider)
        clean_id = validate_record_id(record_id)
        path = self._record_path(clean_provider, clean_id)
        with self._lock:
            existing = self._read_json(path)
            if existing is None:
                raise HarnessHistoryError(f"未找到历史会话记录: {clean_provider}/{clean_id}", status=404)
            record = dict(existing)
            if draft is not None:
                record["draft"] = draft
                if title is None and isinstance(draft, dict) and str(draft.get("title") or "").strip():
                    record["title"] = str(draft["title"]).strip()[:MAX_TITLE_CHARS]
            if title is not None:
                cleaned_title = " ".join(str(title).split()).strip()[:MAX_TITLE_CHARS]
                if cleaned_title:
                    record["title"] = cleaned_title
            if platform is not None:
                cleaned_platform = str(platform).strip()
                if cleaned_platform:
                    record["platform"] = cleaned_platform
            if cli_session_id is not None:
                record["cli_session_id"] = str(cli_session_id).strip()
            record["updated_at"] = time.time()
            self._write_json(path, record)
            summary = self._summarize(record, path)
        return {
            "record_id": clean_id,
            "provider": clean_provider,
            "file_path": summary["file_path"],
            "summary": summary,
        }

    def delete_record(self, provider: str, record_id: str) -> dict[str, Any]:
        clean_provider = validate_harness_provider(provider)
        clean_id = validate_record_id(record_id)
        path = self._record_path(clean_provider, clean_id)
        with self._lock:
            if not path.is_file():
                raise HarnessHistoryError(f"未找到历史会话记录: {clean_provider}/{clean_id}", status=404)
            path.unlink()
        return {"deleted": True, "provider": clean_provider, "record_id": clean_id}
