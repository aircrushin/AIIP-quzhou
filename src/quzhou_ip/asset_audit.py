from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from PIL import Image

from quzhou_ip.config_loader import (  # noqa: E402
    PROJECT_ROOT,
    load_action_library,
    load_broll_library,
    load_knowledge,
    load_persona,
    load_platforms,
    load_runtime,
    load_yaml,
)

QUZHOU_COUNTIES: tuple[str, ...] = ("柯城", "衢江", "龙游", "江山", "常山", "开化")
VALID_BROLL_MOTIONS: frozenset[str] = frozenset({"zoom_in", "zoom_out", "pan_left", "pan_right"})
CORE_ACTION_IDS: tuple[str, ...] = ("action_zuoyi", "action_explain", "action_recommend", "action_idle")
REQUIRED_AUDIO_FILES: tuple[str, ...] = (
    "guofeng_elegant.wav",
    "guofeng_upbeat.wav",
    "sfx_broll_chime.wav",
)
REQUIRED_PLATFORMS: tuple[str, ...] = ("douyin", "xiaohongshu", "shipinhao", "bilibili", "wechat_mp", "weibo")
BROLL_MEDIA_EXTENSIONS: frozenset[str] = frozenset({"jpg", "jpeg", "png", "webp", "mp4", "mov"})
IMAGE_EXTENSIONS: frozenset[str] = frozenset({"jpg", "jpeg", "png", "webp"})

_HEX_COLOR_RE = re.compile(r"^#[0-9A-Fa-f]{6}$")
_RESOLUTION_RE = re.compile(r"^(\d+)x(\d+)$")
_ASPECT_RATIO_RE = re.compile(r"^\d+:\d+$")
_CREDIT_LINE_RE = re.compile(r"^\s*-\s*`([^`]+)`\s*:\s*(.+)$")
_LICENSE_RE = re.compile(
    r"(CC0(?:\s+1\.0)?|CC\s+BY(?:-SA)?\s+[0-9.]+|Public\s+Domain|MIT|Apache|官方授权)",
    re.IGNORECASE,
)
_FREE_TOUR_TRIGGERS: tuple[str, ...] = ("全球免费游衢州", "免费游", "免费开放", "免门票")
_SPICY_FOOD_TRIGGERS: tuple[str, ...] = ("鸭头", "三头一掌", "鲜辣", "特辣")
_SPICY_MITIGATION_TOKENS: tuple[str, ...] = ("微辣", "双柚汁", "水晶糕", "解辣")
_HARDCODED_PRICE_RE = re.compile(r"(?:¥\s*\d+|门票\s*\d+\s*元|\d+\s*元门票)")
_ASSET_PATH_RE = re.compile(r"assets/broll/([A-Za-z0-9_.-]+)")
_MD_LINK_RE = re.compile(r"\[[^\]]+\]\(([^)]+)\)")


@dataclass(frozen=True)
class AuditFinding:
    severity: str  # "error" | "warning"
    category: str
    subject: str
    message: str

    def to_dict(self) -> dict[str, str]:
        return {
            "severity": self.severity,
            "category": self.category,
            "subject": self.subject,
            "message": self.message,
        }


@dataclass(frozen=True)
class CreditEntry:
    filename: str
    description: str
    license: str | None
    line_number: int


@dataclass
class AuditReport:
    root: Path
    findings: list[AuditFinding] = field(default_factory=list)
    stats: dict[str, Any] = field(default_factory=dict)

    @property
    def errors(self) -> list[AuditFinding]:
        return [item for item in self.findings if item.severity == "error"]

    @property
    def warnings(self) -> list[AuditFinding]:
        return [item for item in self.findings if item.severity == "warning"]

    @property
    def ok(self) -> bool:
        return len(self.errors) == 0

    def add_error(self, category: str, subject: str, message: str) -> None:
        self.findings.append(AuditFinding("error", category, subject, message))

    def add_warning(self, category: str, subject: str, message: str) -> None:
        self.findings.append(AuditFinding("warning", category, subject, message))

    def to_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "root": str(self.root),
            "error_count": len(self.errors),
            "warning_count": len(self.warnings),
            "stats": self.stats,
            "findings": [item.to_dict() for item in self.findings],
        }

    def format_summary(self) -> str:
        status = "PASS" if self.ok else "FAIL"
        lines = [
            f"[{status}] Quzhou IP Asset & Knowledge Audit ({self.root})",
            f"  Errors: {len(self.errors)} | Warnings: {len(self.warnings)}",
        ]
        if self.stats:
            summary_bits = [
                f"broll={self.stats.get('broll_items', 0)}",
                f"counties={len(self.stats.get('counties_covered', []))}/{len(QUZHOU_COUNTIES)}",
                f"credits={self.stats.get('credited_files', 0)}",
                f"actions={self.stats.get('action_items', 0)}",
                f"topics={self.stats.get('knowledge_topics', 0)}",
            ]
            lines.append("  Stats: " + ", ".join(summary_bits))
        for finding in self.findings:
            lines.append(
                f"  - [{finding.severity.upper()}] ({finding.category}) "
                f"{finding.subject}: {finding.message}"
            )
        return "\n".join(lines)


def parse_credits_md(credits_path: Path) -> tuple[dict[str, CreditEntry], list[str]]:
    """Parse `assets/broll/CREDITS.md` into a filename -> CreditEntry mapping and duplicate list."""
    entries: dict[str, CreditEntry] = {}
    duplicates: list[str] = []
    text = credits_path.read_text(encoding="utf-8")
    for idx, line in enumerate(text.splitlines(), start=1):
        match = _CREDIT_LINE_RE.match(line)
        if not match:
            continue
        filename = match.group(1).strip()
        description = match.group(2).strip()
        lic_match = _LICENSE_RE.search(description)
        license_tag = lic_match.group(1) if lic_match else None
        if filename in entries:
            duplicates.append(filename)
        else:
            entries[filename] = CreditEntry(
                filename=filename,
                description=description,
                license=license_tag,
                line_number=idx,
            )
    return entries, duplicates


def _check_non_empty_file(path: Path) -> tuple[bool, str]:
    if not path.exists():
        return False, f"missing file: {path}"
    if not path.is_file():
        return False, f"not a regular file: {path}"
    size = path.stat().st_size
    if size <= 0:
        return False, f"file is empty (0 bytes): {path}"
    return True, ""


def _verify_image_file(path: Path, min_width: int = 320, min_height: int = 240) -> tuple[bool, str]:
    ok, reason = _check_non_empty_file(path)
    if not ok:
        return False, reason
    try:
        with Image.open(path) as img:
            width, height = img.size
            img.verify()
    except Exception as exc:
        return False, f"unreadable image ({exc}): {path}"
    if width < min_width or height < min_height:
        return False, f"image resolution too small ({width}x{height} < {min_width}x{min_height}): {path}"
    return True, ""


def _audit_persona_and_avatar(root: Path, report: AuditReport) -> None:
    persona_path = root / "config/ip_persona.yaml"
    if not persona_path.exists():
        report.add_error("persona", "config/ip_persona.yaml", "missing persona configuration")
        return

    persona = load_persona(root=root)
    for key in ("ip_id", "brand_slogan", "name", "english_name", "role"):
        if not str(persona.get(key, "")).strip():
            report.add_error("persona", key, "missing required persona field")

    palette = persona.get("appearance", {}).get("palette", {})
    for color_key in ("primary_hex", "accent_hex", "gold_hex", "paper_hex"):
        value = str(palette.get(color_key, "")).strip()
        if not _HEX_COLOR_RE.match(value):
            report.add_error("persona", f"appearance.palette.{color_key}", f"invalid hex color: {value!r}")

    catchphrases = persona.get("personality", {}).get("catchphrases", {})
    for section in ("opening", "closing"):
        phrases = catchphrases.get(section, [])
        if not isinstance(phrases, list) or not phrases:
            report.add_error("persona", f"personality.catchphrases.{section}", "must contain at least one phrase")

    guardrails = persona.get("compliance_guardrails", [])
    if not isinstance(guardrails, list) or len(guardrails) < 2:
        report.add_error("persona", "compliance_guardrails", "expected at least 2 compliance guardrails")

    runtime_path = root / "config/runtime.yaml"
    if not runtime_path.exists():
        report.add_error("runtime", "config/runtime.yaml", "missing runtime configuration")
        return

    runtime = load_runtime(root=root)
    avatar_cfg = runtime.get("avatar", {}) if isinstance(runtime.get("avatar"), dict) else {}
    portraits = avatar_cfg.get("portraits", {}) if isinstance(avatar_cfg.get("portraits"), dict) else {}
    verified_avatar_images: set[str] = set()
    for label, raw_rel in (
        ("avatar.base_image", avatar_cfg.get("base_image", "")),
        ("avatar.portraits.realistic", portraits.get("realistic", "")),
        ("avatar.portraits.virtual_3d", portraits.get("virtual_3d", "")),
    ):
        rel = str(raw_rel).strip()
        if not rel:
            report.add_error("avatar", label, "missing avatar image path in runtime.yaml")
            continue
        ok, reason = _verify_image_file(root / rel, min_width=256, min_height=256)
        if not ok:
            report.add_error("avatar", rel, reason)
        else:
            verified_avatar_images.add(rel)
    report.stats["avatar_images"] = len(verified_avatar_images)

    base_video_rel = str(avatar_cfg.get("base_video", "")).strip()
    if not base_video_rel:
        report.add_error("avatar", "avatar.base_video", "missing base_video path in runtime.yaml")
    else:
        ok, reason = _check_non_empty_file(root / base_video_rel)
        if not ok:
            report.add_error("avatar", base_video_rel, reason)

    base_videos = avatar_cfg.get("base_videos", {}) if isinstance(avatar_cfg.get("base_videos"), dict) else {}
    for style_key, raw_video in base_videos.items():
        rel = str(raw_video or "").strip()
        if not rel:
            continue
        ok, reason = _check_non_empty_file(root / rel)
        if not ok:
            report.add_error("avatar", rel, f"avatar.base_videos.{style_key}: {reason}")

    audio_dir_rel = str(
        runtime.get("video", {}).get("cinematic_edit", {}).get("audio_design", {}).get("audio_dir", "assets/audio")
    ).strip() or "assets/audio"
    audio_dir = root / audio_dir_rel
    if not audio_dir.is_dir():
        report.add_error("audio", audio_dir_rel, "audio directory does not exist")
    else:
        for req_name in REQUIRED_AUDIO_FILES:
            req_path = audio_dir / req_name
            ok, reason = _check_non_empty_file(req_path)
            if not ok:
                report.add_error("audio", f"{audio_dir_rel}/{req_name}", reason)
        wav_files = sorted(p for p in audio_dir.iterdir() if p.is_file() and p.suffix.lower() in {".wav", ".mp3"})
        report.stats["audio_files"] = len(wav_files)
        for wav_path in wav_files:
            if wav_path.name in REQUIRED_AUDIO_FILES:
                continue
            ok, reason = _check_non_empty_file(wav_path)
            if not ok:
                report.add_error("audio", str(wav_path.relative_to(root)), reason)


def _audit_action_library(root: Path, report: AuditReport) -> None:
    action_path = root / "config/action_library.yaml"
    if not action_path.exists():
        report.add_error("actions", "config/action_library.yaml", "missing action library configuration")
        return

    raw_action_cfg = load_yaml(action_path, root=root)
    anchor_frame = str(raw_action_cfg.get("anchor_frame", "")).strip()
    if anchor_frame:
        ok, err = _verify_image_file(root / anchor_frame, min_width=256, min_height=256)
        if not ok:
            report.add_error("actions", anchor_frame, f"invalid anchor_frame: {err}")

    actions = load_action_library(root=root)
    report.stats["action_items"] = len(actions)
    if not actions:
        report.add_error("actions", "config/action_library.yaml", "action library is empty")
        return

    seen_ids: set[str] = set()
    for idx, item in enumerate(actions):
        action_id = str(item.get("id", "")).strip()
        label = str(item.get("label", "")).strip()
        role = str(item.get("role", "")).strip()
        video_rel = str(item.get("path", item.get("video", ""))).strip()
        duration_sec = item.get("duration_sec")
        keywords = item.get("keywords", [])

        subject = action_id or f"action[{idx}]"
        if not action_id:
            report.add_error("actions", subject, "missing action id")
        elif action_id in seen_ids:
            report.add_error("actions", action_id, "duplicate action id")
        else:
            seen_ids.add(action_id)

        if not label:
            report.add_error("actions", subject, "missing action label")
        if not role:
            report.add_error("actions", subject, "missing action role")
        if not isinstance(duration_sec, (int, float)) or duration_sec <= 0:
            report.add_error("actions", subject, f"invalid duration_sec: {duration_sec!r}")
        if role != "idle" and action_id != "action_idle":
            if not isinstance(keywords, list) or not any(str(k).strip() for k in keywords):
                report.add_error("actions", subject, "non-idle action must define non-empty keywords")

        if not video_rel:
            report.add_error("actions", subject, "missing action video path")
        else:
            ok, err = _check_non_empty_file(root / video_rel)
            if not ok:
                report.add_error("actions", video_rel, err)

    missing_core = [cid for cid in CORE_ACTION_IDS if cid not in seen_ids]
    if missing_core:
        report.add_error(
            "actions",
            "config/action_library.yaml",
            f"missing core action ids: {', '.join(missing_core)}",
        )

    actions_dir = root / "assets/avatar/actions"
    if actions_dir.is_dir():
        referenced_clips = {
            Path(str(item.get("path", item.get("video", item.get("clip", "")))).strip()).name
            for item in actions
            if str(item.get("path", item.get("video", item.get("clip", "")))).strip()
        }
        disk_action_clips = sorted(
            p.name
            for p in actions_dir.iterdir()
            if p.is_file() and not p.name.startswith(".") and p.suffix.lower() in {".mp4", ".mov"}
        )
        orphan_actions = [name for name in disk_action_clips if name not in referenced_clips]
        report.stats["unreferenced_action_clips"] = orphan_actions
        for fname in orphan_actions:
            report.add_warning(
                "actions",
                f"assets/avatar/actions/{fname}",
                "orphan action clip in assets/avatar/actions not referenced by config/action_library.yaml",
            )

    runtime_path = root / "config/runtime.yaml"
    if runtime_path.exists():
        runtime = load_runtime(root=root)
        action_cfg = runtime.get("avatar", {}).get("action_library", {}) if isinstance(runtime.get("avatar"), dict) else {}
        if isinstance(action_cfg, dict):
            for ref_key in ("opening_action", "closing_action"):
                ref_id = str(action_cfg.get(ref_key, "")).strip()
                if ref_id and ref_id not in seen_ids:
                    report.add_error(
                        "actions",
                        f"runtime.avatar.action_library.{ref_key}",
                        f"referenced action id '{ref_id}' not found in action_library.yaml",
                    )


def _collect_extra_broll_references(root: Path) -> set[str]:
    """Collect B-roll filenames referenced in Python source modules (e.g. finals_showcase.py)."""
    referenced: set[str] = set()
    showcase = root / "src/quzhou_ip/finals_showcase.py"
    if showcase.is_file():
        text = showcase.read_text(encoding="utf-8")
        referenced.update(_ASSET_PATH_RE.findall(text))
    return referenced


def _audit_broll_and_credits(root: Path, report: AuditReport) -> None:
    broll_yaml = root / "config/broll_library.yaml"
    if not broll_yaml.exists():
        report.add_error("broll", "config/broll_library.yaml", "missing broll library configuration")
        return

    items = load_broll_library(root=root)
    report.stats["broll_items"] = len(items)
    if not items:
        report.add_error("broll", "config/broll_library.yaml", "broll library is empty")
        return

    seen_ids: set[str] = set()
    counties_covered: set[str] = set()
    referenced_files: set[str] = set()

    for idx, item in enumerate(items):
        item_id = str(item.get("id", "")).strip()
        subject = item_id or f"broll[{idx}]"
        if not item_id:
            report.add_error("broll", subject, "missing broll item id")
        elif item_id in seen_ids:
            report.add_error("broll", item_id, "duplicate broll item id")
        else:
            seen_ids.add(item_id)

        for req in ("title", "category", "badge", "subtitle"):
            if not str(item.get(req, "")).strip():
                report.add_error("broll", subject, f"missing required field '{req}'")

        region = str(item.get("region", "")).strip()
        if region not in QUZHOU_COUNTIES:
            report.add_error(
                "broll",
                subject,
                f"invalid region '{region}' (expected one of {', '.join(QUZHOU_COUNTIES)})",
            )
        else:
            counties_covered.add(region)

        motion = str(item.get("motion", "")).strip()
        if motion not in VALID_BROLL_MOTIONS:
            report.add_error(
                "broll",
                subject,
                f"invalid motion '{motion}' (expected one of {', '.join(sorted(VALID_BROLL_MOTIONS))})",
            )

        accent = str(item.get("accent", "")).strip()
        if not _HEX_COLOR_RE.match(accent):
            report.add_error("broll", subject, f"invalid hex accent color '{accent}'")

        keywords = item.get("keywords", [])
        if not isinstance(keywords, list) or not any(str(k).strip() for k in keywords):
            report.add_error("broll", subject, "broll item must define non-empty keywords")
        elif region in QUZHOU_COUNTIES:
            other_counties = [c for c in QUZHOU_COUNTIES if c != region]
            for kw in keywords:
                kw_str = str(kw).strip()
                if kw_str in other_counties:
                    report.add_error(
                        "broll",
                        subject,
                        f"cross-county keyword '{kw_str}' conflicts with item region '{region}'",
                    )

        media_rel = str(item.get("media", "")).strip()
        if not media_rel:
            report.add_error("broll", subject, "missing media path")
            continue

        media_path = root / media_rel
        referenced_files.add(media_path.name)
        ext = media_path.suffix.lstrip(".").lower()
        if ext in IMAGE_EXTENSIONS:
            ok, err = _verify_image_file(media_path, min_width=640, min_height=480)
        else:
            ok, err = _check_non_empty_file(media_path)
        if not ok:
            report.add_error("broll", media_rel, err)

    report.stats["counties_covered"] = sorted(counties_covered)
    missing_counties = [c for c in QUZHOU_COUNTIES if c not in counties_covered]
    if missing_counties:
        report.add_error(
            "broll",
            "config/broll_library.yaml",
            f"missing Quzhou county coverage: {', '.join(missing_counties)}",
        )

    # Audit assets/broll directory and CREDITS.md
    broll_dir = root / "assets/broll"
    credits_path = broll_dir / "CREDITS.md"
    disk_media_files: set[str] = set()
    if broll_dir.is_dir():
        for p in sorted(broll_dir.iterdir()):
            if p.is_file() and p.suffix.lstrip(".").lower() in BROLL_MEDIA_EXTENSIONS:
                disk_media_files.add(p.name)
                ok, err = _check_non_empty_file(p)
                if not ok:
                    report.add_error("broll", f"assets/broll/{p.name}", err)
    else:
        report.add_error("broll", "assets/broll", "missing assets/broll directory")

    report.stats["broll_files_on_disk"] = len(disk_media_files)

    if not credits_path.is_file():
        report.add_error("credits", "assets/broll/CREDITS.md", "missing CREDITS.md attribution file")
        return

    credit_entries, duplicates = parse_credits_md(credits_path)
    report.stats["credited_files"] = len(credit_entries)
    for dup in duplicates:
        report.add_error("credits", dup, "duplicate attribution entry in CREDITS.md")

    for filename in sorted(disk_media_files):
        if filename not in credit_entries:
            report.add_error(
                "credits",
                filename,
                "media file in assets/broll/ is missing attribution in CREDITS.md",
            )
        else:
            entry = credit_entries[filename]
            if not entry.license:
                report.add_error(
                    "credits",
                    filename,
                    f"CREDITS.md line {entry.line_number} is missing a recognized license tag",
                )

    for filename in sorted(credit_entries):
        if filename not in disk_media_files:
            report.add_error(
                "credits",
                filename,
                "CREDITS.md lists a file that does not exist in assets/broll/",
            )

    extra_refs = _collect_extra_broll_references(root)
    all_refs = referenced_files | extra_refs
    unreferenced = sorted(disk_media_files - all_refs)
    report.stats["unreferenced_broll_files"] = unreferenced
    for filename in unreferenced:
        report.add_warning(
            "broll",
            filename,
            "media file in assets/broll/ is not referenced by broll_library.yaml or finals_showcase.py",
        )


def _audit_platforms(root: Path, report: AuditReport) -> None:
    platforms_path = root / "config/platforms.yaml"
    if not platforms_path.exists():
        report.add_error("platforms", "config/platforms.yaml", "missing platforms configuration")
        return

    platforms = load_platforms(root=root)
    report.stats["platforms"] = sorted(platforms.keys())
    for key in REQUIRED_PLATFORMS:
        if key not in platforms:
            report.add_error("platforms", key, "missing required platform profile")

    for key, cfg in platforms.items():
        if not isinstance(cfg, dict):
            report.add_error("platforms", key, "platform profile must be a mapping")
            continue
        if not str(cfg.get("label", "")).strip():
            report.add_error("platforms", f"{key}.label", "missing platform label")
        aspect = str(cfg.get("aspect_ratio", "")).strip()
        if not _ASPECT_RATIO_RE.match(aspect):
            report.add_error("platforms", f"{key}.aspect_ratio", f"invalid aspect_ratio: {aspect!r}")

        res = str(cfg.get("resolution", "")).strip()
        res_match = _RESOLUTION_RE.match(res)
        if not res_match or int(res_match.group(1)) <= 0 or int(res_match.group(2)) <= 0:
            report.add_error("platforms", f"{key}.resolution", f"invalid resolution: {res!r}")

        dur = cfg.get("duration_sec")
        is_valid_dur = (
            isinstance(dur, list)
            and len(dur) == 2
            and all(isinstance(v, (int, float)) for v in dur)
            and (
                (key == "wechat_mp" and dur[0] >= 0 and dur[1] >= dur[0])
                or (key != "wechat_mp" and 0 < dur[0] < dur[1])
            )
        )
        if not is_valid_dur:
            report.add_error("platforms", f"{key}.duration_sec", f"invalid duration_sec: {dur!r}")

        for int_key in ("title_max_len", "hashtag_count"):
            val = cfg.get(int_key)
            if not isinstance(val, int) or val <= 0:
                report.add_error("platforms", f"{key}.{int_key}", f"must be a positive integer, got {val!r}")

        if not str(cfg.get("cta", "")).strip():
            report.add_error("platforms", f"{key}.cta", "missing platform CTA")


def _audit_knowledge(root: Path, report: AuditReport) -> None:
    knowledge_path = root / "knowledge/quzhou_knowledge.yaml"
    if not knowledge_path.exists():
        report.add_error("knowledge", "knowledge/quzhou_knowledge.yaml", "missing knowledge base")
        return

    data = load_knowledge(root=root)
    if not isinstance(data, dict):
        report.add_error("knowledge", "knowledge/quzhou_knowledge.yaml", "knowledge base must be a mapping")
        return

    city = str(data.get("city", ""))
    if "衢州" not in city or "浙江" not in city:
        report.add_error("knowledge", "city", f"expected city containing 浙江 and 衢州, got {city!r}")

    brand = str(data.get("brand", ""))
    if "南孔圣地" not in brand or "衢州有礼" not in brand:
        report.add_error("knowledge", "brand", "brand must include 南孔圣地 and 衢州有礼")

    if not str(data.get("transport_highlight", "")).strip():
        report.add_error("knowledge", "transport_highlight", "missing transport_highlight")

    policy = data.get("policy_highlight", {})
    if not isinstance(policy, dict) or not str(policy.get("name", "")).strip():
        report.add_error("compliance", "policy_highlight", "missing policy_highlight section")
    else:
        disclaimer = str(policy.get("disclaimer", ""))
        if not ("官方" in disclaimer and "公告" in disclaimer):
            report.add_error(
                "compliance",
                "policy_highlight.disclaimer",
                "policy_highlight.disclaimer must include official announcement disclaimer (官方 + 公告)",
            )

    topics = data.get("topics", [])
    report.stats["knowledge_topics"] = len(topics) if isinstance(topics, list) else 0
    if not isinstance(topics, list) or not topics:
        report.add_error("knowledge", "topics", "knowledge base defines no topics")
        return

    seen_ids: set[str] = set()
    for idx, topic in enumerate(topics):
        topic_id = str(topic.get("id", "")).strip()
        subject = topic_id or f"topic[{idx}]"
        if not topic_id:
            report.add_error("knowledge", subject, "missing topic id")
        elif topic_id in seen_ids:
            report.add_error("knowledge", topic_id, "duplicate topic id")
        else:
            seen_ids.add(topic_id)

        for req in ("title", "category", "hook"):
            if not str(topic.get(req, "")).strip():
                report.add_error("knowledge", subject, f"missing required topic field '{req}'")

        for list_req in ("key_spots", "food_pairings", "practical_tips", "hashtags"):
            val = topic.get(list_req)
            if not isinstance(val, list) or len(val) == 0:
                report.add_error("knowledge", subject, f"topic '{list_req}' must be a non-empty list")

        for spot in topic.get("key_spots", []) or []:
            if not isinstance(spot, dict) or not str(spot.get("name", "")).strip() or not str(spot.get("highlight", "")).strip():
                report.add_error("knowledge", subject, "each key_spots entry must define name and highlight")
                break

        tips_text = " ".join(str(t) for t in topic.get("practical_tips", []))
        food_text = " ".join(str(f) for f in topic.get("food_pairings", []))
        hashtags_text = " ".join(str(h) for h in topic.get("hashtags", []))
        combined_text = " ".join(
            [
                str(topic.get("title", "")),
                str(topic.get("hook", "")),
                tips_text,
                food_text,
                hashtags_text,
            ]
        )

        # Compliance check 1: free tour references require official announcement disclaimer.
        if any(trigger in combined_text for trigger in _FREE_TOUR_TRIGGERS):
            if not ("官方" in tips_text and "公告" in tips_text):
                report.add_error(
                    "compliance",
                    subject,
                    "topic mentions free-tour policy without official announcement disclaimer in practical_tips",
                )

        # Compliance check 2: spicy food topics require spice-level or cooling-drink tip.
        spicy_context = " ".join([str(topic.get("title", "")), str(topic.get("hook", "")), food_text])
        if any(trigger in spicy_context for trigger in _SPICY_FOOD_TRIGGERS):
            mitigation_context = f"{tips_text} {food_text}"
            if not any(token in mitigation_context for token in _SPICY_MITIGATION_TOKENS):
                report.add_error(
                    "compliance",
                    subject,
                    "spicy food topic must include mild-spice or cooling-drink guidance",
                )

        # Compliance check 3: avoid unverified hardcoded ticket prices.
        if _HARDCODED_PRICE_RE.search(combined_text) and "官方" not in tips_text:
            report.add_error(
                "compliance",
                subject,
                "topic contains hardcoded ticket price without official-source caveat",
            )


def _audit_finals_script(root: Path, report: AuditReport) -> None:
    script_path = root / "docs/finals/quyouli_60s.md"
    if not script_path.is_file():
        return

    text = script_path.read_text(encoding="utf-8")
    shot_numbers = re.findall(r"^\|\s*(\d{2})\s*\|", text, flags=re.MULTILINE)
    report.stats["finals_script_shots"] = len(shot_numbers)
    expected_shots = [f"{i:02d}" for i in range(1, 18)]
    if shot_numbers != expected_shots:
        report.add_error(
            "finals_script",
            "docs/finals/quyouli_60s.md",
            f"expected sequential shots 01..17, found {shot_numbers}",
        )
    if "60.00" not in text:
        report.add_error("finals_script", "docs/finals/quyouli_60s.md", "missing 60.00s duration marker")

    for anchor, label in (
        ("水亭门", "Shuitingmen landmark"),
        ("烂柯山", "Lanke Mountain Go legend"),
        ("衢有礼", "IP name QuYouli"),
        ("南孔圣地", "city brand slogan"),
        ("不辣", "spice-preference awareness"),
        ("AI 标识", "AIGC disclosure compliance note"),
        ("影像授权和署名", "media license and attribution note"),
    ):
        if anchor not in text:
            report.add_error(
                "finals_script",
                "docs/finals/quyouli_60s.md",
                f"missing factual/compliance anchor: {label} ({anchor})",
            )

    # Verify every relative Markdown asset link resolves to a non-empty file.
    # Links under gitignored output/ are verified when present but allowed to be absent on a clean checkout.
    output_dir = (root / "output").resolve()
    links_checked = 0
    generated_outputs_present = 0
    for raw_target in _MD_LINK_RE.findall(text):
        target = raw_target.strip()
        if not target or target.startswith(("http://", "https://", "#", "mailto:")):
            continue
        resolved = (script_path.parent / target).resolve()
        is_generated_output = resolved == output_dir or output_dir in resolved.parents
        if is_generated_output:
            if resolved.exists():
                generated_outputs_present += 1
                ok, err = _check_non_empty_file(resolved)
                if not ok:
                    report.add_error("finals_script", target, f"broken generated output: {err}")
            continue
        links_checked += 1
        ok, err = _check_non_empty_file(resolved)
        if not ok:
            report.add_error("finals_script", target, f"broken linked asset: {err}")
    report.stats["finals_script_links_checked"] = links_checked
    report.stats["finals_script_generated_outputs_present"] = generated_outputs_present


def audit_project_assets(root: Path = PROJECT_ROOT) -> AuditReport:
    """Run full verification across avatar, action, B-roll, credits, platform, and cultural knowledge assets."""
    resolved_root = Path(root).resolve()
    report = AuditReport(root=resolved_root)
    _audit_persona_and_avatar(resolved_root, report)
    _audit_action_library(resolved_root, report)
    _audit_broll_and_credits(resolved_root, report)
    _audit_platforms(resolved_root, report)
    _audit_knowledge(resolved_root, report)
    _audit_finals_script(resolved_root, report)
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Audit Quzhou IP cultural assets, credits, and knowledge base.")
    parser.add_argument("--root", type=Path, default=PROJECT_ROOT, help="Project root directory")
    parser.add_argument("--json", action="store_true", help="Output audit report as JSON")
    parser.add_argument("--strict", action="store_true", help="Fail on warnings as well as errors")
    args = parser.parse_args(argv)

    report = audit_project_assets(args.root)
    if args.json:
        print(json.dumps(report.to_dict(), ensure_ascii=False, indent=2))
    else:
        print(report.format_summary())

    if not report.ok:
        return 1
    if args.strict and report.warnings:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
