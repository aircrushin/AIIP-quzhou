from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from quzhou_ip.config_loader import PROJECT_ROOT

_SRT_TIME_RE = re.compile(
    r"(?P<h1>\d{1,2}):(?P<m1>\d{2}):(?P<s1>\d{2})[,.](?P<ms1>\d{3})\s*-->\s*"
    r"(?P<h2>\d{1,2}):(?P<m2>\d{2}):(?P<s2>\d{2})[,.](?P<ms2>\d{3})"
)


@dataclass
class SubtitleCue:
    index: int
    start_sec: float
    end_sec: float
    text: str

    @property
    def duration_sec(self) -> float:
        return max(0.0, self.end_sec - self.start_sec)


@dataclass
class CameraBeat:
    start_sec: float
    end_sec: float
    shot_type: str
    zoom_start: float
    zoom_end: float
    pan_x_start: float
    pan_x_end: float
    focus_y: float


@dataclass
class BrollInsert:
    item_id: str
    title: str
    badge: str
    subtitle: str
    tip: str
    accent: str
    media_path: Path | None
    motion: str
    start_sec: float
    end_sec: float
    matched_keyword: str

    @property
    def duration_sec(self) -> float:
        return max(0.0, self.end_sec - self.start_sec)

    def to_dict(self) -> dict[str, Any]:
        return {
            "item_id": self.item_id,
            "title": self.title,
            "badge": self.badge,
            "subtitle": self.subtitle,
            "tip": self.tip,
            "accent": self.accent,
            "media_path": str(self.media_path) if self.media_path else "",
            "motion": self.motion,
            "start_sec": round(self.start_sec, 3),
            "end_sec": round(self.end_sec, 3),
            "duration_sec": round(self.duration_sec, 3),
            "matched_keyword": self.matched_keyword,
        }


@dataclass
class DirectorPlan:
    duration_sec: float
    fps: int
    camera_beats: list[CameraBeat] = field(default_factory=list)
    broll_inserts: list[BrollInsert] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "duration_sec": round(self.duration_sec, 3),
            "fps": self.fps,
            "camera_beats": [asdict(beat) for beat in self.camera_beats],
            "broll_inserts": [ins.to_dict() for ins in self.broll_inserts],
        }


def _ts_to_seconds(hours: str, mins: str, secs: str, millis: str) -> float:
    return int(hours) * 3600 + int(mins) * 60 + int(secs) + int(millis) / 1000.0


def parse_srt(srt_path: Path) -> list[SubtitleCue]:
    if not srt_path.exists():
        return []
    raw = srt_path.read_text(encoding="utf-8-sig")
    blocks = re.split(r"\r?\n\s*\r?\n", raw.strip())
    cues: list[SubtitleCue] = []
    for block in blocks:
        lines = [line.strip() for line in block.splitlines() if line.strip()]
        if len(lines) < 2:
            continue
        time_line_idx = 1 if _SRT_TIME_RE.search(lines[1]) else 0
        match = _SRT_TIME_RE.search(lines[time_line_idx])
        if not match:
            continue
        start_sec = _ts_to_seconds(
            match.group("h1"), match.group("m1"), match.group("s1"), match.group("ms1")
        )
        end_sec = _ts_to_seconds(
            match.group("h2"), match.group("m2"), match.group("s2"), match.group("ms2")
        )
        text = " ".join(lines[time_line_idx + 1 :]).strip()
        if not text:
            continue
        cues.append(
            SubtitleCue(
                index=len(cues) + 1,
                start_sec=start_sec,
                end_sec=max(end_sec, start_sec + 0.2),
                text=text,
            )
        )
    return cues


def _resolve_media_path(raw_media: str | None, root: Path = PROJECT_ROOT) -> Path | None:
    cleaned = str(raw_media or "").strip()
    if not cleaned:
        return None
    path = Path(cleaned)
    resolved = path if path.is_absolute() else (root / path)
    return resolved if resolved.exists() else None


def plan_broll_inserts(
    cues: list[SubtitleCue],
    duration_sec: float,
    broll_items: list[dict[str, Any]],
    root: Path = PROJECT_ROOT,
    protect_start_sec: float = 4.5,
    protect_end_sec: float = 5.0,
    min_duration_sec: float = 3.6,
    max_duration_sec: float = 5.5,
) -> list[BrollInsert]:
    """根据 SRT 字幕时间戳与关键词，规划文旅实景 B-Roll 切镜清单。"""
    hard_end = duration_sec - protect_end_sec
    if not broll_items or hard_end - protect_start_sec < min_duration_sec:
        return []

    max_inserts = max(2, min(6, int(round(duration_sec / 13.0))))
    min_gap_sec = 2.6 if duration_sec < 52.0 else 4.2

    resolved_items: list[tuple[dict[str, Any], Path | None, list[str]]] = []
    for item in broll_items:
        keywords = [str(kw).strip() for kw in (item.get("keywords") or []) if str(kw).strip()]
        if not keywords:
            continue
        media_path = _resolve_media_path(item.get("media"), root=root)
        resolved_items.append((item, media_path, keywords))

    inserts: list[BrollInsert] = []
    used_ids: set[str] = set()
    last_end = 0.0

    for cue_idx, cue in enumerate(cues):
        if len(inserts) >= max_inserts:
            break
        earliest_start = protect_start_sec if not inserts else max(protect_start_sec, last_end + min_gap_sec)
        if earliest_start >= hard_end - 2.8:
            break
        if cue.end_sec <= earliest_start:
            continue

        if cue.start_sec < earliest_start:
            if cue.end_sec - earliest_start < 3.0:
                continue
            win_start = earliest_start
        else:
            win_start = cue.start_sec

        best_choice: tuple[int, dict[str, Any], Path | None, str] | None = None
        for item, media_path, keywords in resolved_items:
            item_id = str(item.get("id", ""))
            if not item_id or item_id in used_ids:
                continue
            matched_kws = [kw for kw in keywords if kw in cue.text]
            if not matched_kws:
                continue
            longest_kw = max(matched_kws, key=len)
            score = len(longest_kw) * 10 + (15 if media_path is not None else 0)
            if best_choice is None or score > best_choice[0]:
                best_choice = (score, item, media_path, longest_kw)

        if best_choice is None:
            continue

        _, item, media_path, matched_kw = best_choice
        win_end = cue.end_sec
        look_idx = cue_idx + 1
        while win_end - win_start < min_duration_sec and look_idx < len(cues):
            candidate_end = cues[look_idx].end_sec
            if candidate_end > hard_end:
                break
            win_end = min(candidate_end, win_start + max_duration_sec)
            look_idx += 1

        if win_end - win_start < min_duration_sec:
            win_end = min(hard_end, win_start + min_duration_sec)
        win_end = min(win_end, win_start + max_duration_sec, hard_end)
        if win_end - win_start < 2.8:
            continue

        item_id = str(item["id"])
        used_ids.add(item_id)
        inserts.append(
            BrollInsert(
                item_id=item_id,
                title=str(item.get("title", item_id)),
                badge=str(item.get("badge", "衢州文旅实景")),
                subtitle=str(item.get("subtitle", "")),
                tip=str(item.get("tip", "")),
                accent=str(item.get("accent", "#E2B466")),
                media_path=media_path,
                motion=str(item.get("motion", "zoom_in")),
                start_sec=round(win_start, 3),
                end_sec=round(win_end, 3),
                matched_keyword=matched_kw,
            )
        )
        last_end = win_end

    # 自定义 brief 若未命中具体景点词，保底插入 1-2 张衢州城市实景画卡避免全程单调
    if not inserts and duration_sec >= 18.0:
        fallback_pool = [(it, mp) for it, mp, _ in resolved_items if mp is not None][:2]
        if fallback_pool:
            span = hard_end - protect_start_sec
            step = span / (len(fallback_pool) + 1)
            for idx, (item, media_path) in enumerate(fallback_pool, start=1):
                center = protect_start_sec + step * idx
                win_start = max(protect_start_sec, center - min_duration_sec / 2)
                win_end = min(hard_end, win_start + min_duration_sec)
                if win_end - win_start < 2.8:
                    continue
                inserts.append(
                    BrollInsert(
                        item_id=str(item["id"]),
                        title=str(item.get("title", "衢州古城")),
                        badge=str(item.get("badge", "衢州文旅实景")),
                        subtitle=str(item.get("subtitle", "")),
                        tip=str(item.get("tip", "")),
                        accent=str(item.get("accent", "#E2B466")),
                        media_path=media_path,
                        motion=str(item.get("motion", "zoom_in")),
                        start_sec=round(win_start, 3),
                        end_sec=round(win_end, 3),
                        matched_keyword="default_city_showcase",
                    )
                )

    return inserts


_MIDDLE_SHOT_PRESETS: list[tuple[str, float, float, float, float, float]] = [
    # (shot_type, zoom_start, zoom_end, pan_x_start, pan_x_end, focus_y)
    ("close_up", 1.15, 1.19, 0.58, 0.42, 0.16),
    ("medium_pull", 1.06, 1.00, 0.40, 0.54, 0.20),
    ("close_up_ease", 1.18, 1.13, 0.44, 0.56, 0.16),
    ("medium_push_mid", 1.01, 1.07, 0.46, 0.58, 0.19),
]


def plan_camera_beats(
    cues: list[SubtitleCue],
    duration_sec: float,
    broll_inserts: list[BrollInsert] | None = None,
    target_beat_sec: float = 4.8,
    max_beat_sec: float = 6.8,
) -> list[CameraBeat]:
    """规划节奏化数字人景别切换（中景/微近景/呼吸推进），尽量对齐字幕停顿与 B-Roll 回归切点。"""
    if duration_sec <= 0.1:
        return [
            CameraBeat(
                start_sec=0.0,
                end_sec=max(duration_sec, 0.1),
                shot_type="medium_push",
                zoom_start=1.0,
                zoom_end=1.03,
                pan_x_start=0.5,
                pan_x_end=0.5,
                focus_y=0.20,
            )
        ]

    candidate_cuts: set[float] = {0.0, round(duration_sec, 3)}
    for ins in broll_inserts or []:
        if 1.5 < ins.end_sec < duration_sec - 1.5:
            candidate_cuts.add(round(ins.end_sec, 3))

    cue_boundaries = sorted(
        {
            round(boundary, 3)
            for cue in cues
            for boundary in (cue.start_sec, cue.end_sec)
            if 2.2 < boundary < duration_sec - 2.2
        }
    )

    # 先按已有硬切点分段，再对较长段落按字幕停顿细分
    anchors = sorted(candidate_cuts)
    final_cuts: list[float] = [0.0]
    for anchor in anchors[1:]:
        cursor = final_cuts[-1]
        while anchor - cursor > max_beat_sec:
            ideal = cursor + target_beat_sec
            window_lo = cursor + 2.8
            window_hi = min(anchor - 2.4, cursor + max_beat_sec)
            in_window = [pt for pt in cue_boundaries if window_lo <= pt <= window_hi]
            next_cut = min(in_window, key=lambda pt: abs(pt - ideal)) if in_window else round(ideal, 3)
            if next_cut <= cursor + 1.5 or next_cut >= anchor - 1.5:
                break
            final_cuts.append(round(next_cut, 3))
            cursor = next_cut
        if anchor - final_cuts[-1] >= 1.5:
            final_cuts.append(anchor)
        else:
            final_cuts[-1] = anchor

    if final_cuts[-1] < duration_sec:
        final_cuts[-1] = round(duration_sec, 3)

    beats: list[CameraBeat] = []
    total_beats = max(1, len(final_cuts) - 1)
    for idx in range(total_beats):
        start_sec = final_cuts[idx]
        end_sec = final_cuts[idx + 1]
        if idx == 0:
            shot_type, z0, z1, px0, px1, fy = ("medium_push", 1.00, 1.045, 0.48, 0.54, 0.20)
        elif idx == total_beats - 1:
            shot_type, z0, z1, px0, px1, fy = ("medium_pull", 1.06, 1.00, 0.46, 0.50, 0.20)
        else:
            shot_type, z0, z1, px0, px1, fy = _MIDDLE_SHOT_PRESETS[(idx - 1) % len(_MIDDLE_SHOT_PRESETS)]
        beats.append(
            CameraBeat(
                start_sec=start_sec,
                end_sec=end_sec,
                shot_type=shot_type,
                zoom_start=z0,
                zoom_end=z1,
                pan_x_start=px0,
                pan_x_end=px1,
                focus_y=fy,
            )
        )
    return beats


def _build_piecewise_expr(segments: list[tuple[int, int, float, float]]) -> str:
    """将按帧分段的线性插值序列编译为 FFmpeg zoompan 表达式（基于输出帧索引 on）。"""
    if not segments:
        return "1.0"

    def _seg_expr(f0: int, f1: int, v0: float, v1: float) -> str:
        span = max(1, f1 - f0)
        dv = v1 - v0
        if abs(dv) < 1e-5:
            return f"{v0:.4f}"
        return f"({v0:.4f}+({dv:.4f})*min(max(on-{f0},0)/{span},1))"

    expr = _seg_expr(*segments[-1])
    for seg in reversed(segments[:-1]):
        f0, f1, v0, v1 = seg
        expr = f"if(lt(on,{f1}),{_seg_expr(f0, f1, v0, v1)},{expr})"
    return expr


def build_zoompan_expressions(beats: list[CameraBeat], fps: int = 25) -> tuple[str, str, str]:
    """返回 FFmpeg zoompan 所需的 (z_expr, x_expr, y_expr)。"""
    if not beats:
        return "1.0", "(iw-iw/zoom)*0.5", "(ih-ih/zoom)*0.20"

    z_segs: list[tuple[int, int, float, float]] = []
    px_segs: list[tuple[int, int, float, float]] = []
    fy_segs: list[tuple[int, int, float, float]] = []
    for beat in beats:
        f0 = max(0, int(round(beat.start_sec * fps)))
        f1 = max(f0 + 1, int(round(beat.end_sec * fps)))
        z_segs.append((f0, f1, max(1.0, beat.zoom_start), max(1.0, beat.zoom_end)))
        px_segs.append((f0, f1, beat.pan_x_start, beat.pan_x_end))
        fy_segs.append((f0, f1, beat.focus_y, beat.focus_y))

    z_expr = _build_piecewise_expr(z_segs)
    px_expr = _build_piecewise_expr(px_segs)
    fy_expr = _build_piecewise_expr(fy_segs)
    x_expr = f"(iw-iw/zoom)*({px_expr})"
    y_expr = f"(ih-ih/zoom)*({fy_expr})"
    return z_expr, x_expr, y_expr


def build_director_plan(
    srt_path: Path,
    duration_sec: float,
    broll_items: list[dict[str, Any]],
    fps: int = 25,
    cinematic_cfg: dict[str, Any] | None = None,
    root: Path = PROJECT_ROOT,
) -> DirectorPlan:
    cfg = cinematic_cfg or {}
    cues = parse_srt(srt_path)
    broll_enabled = bool(cfg.get("broll_enabled", True))
    dynamic_camera = bool(cfg.get("dynamic_camera", True))

    broll_inserts = (
        plan_broll_inserts(
            cues=cues,
            duration_sec=duration_sec,
            broll_items=broll_items,
            root=root,
            protect_start_sec=float(cfg.get("protect_start_sec", 4.5)),
            protect_end_sec=float(cfg.get("protect_end_sec", 5.0)),
            min_duration_sec=float(cfg.get("min_broll_duration_sec", 3.6)),
            max_duration_sec=float(cfg.get("max_broll_duration_sec", 5.5)),
        )
        if broll_enabled
        else []
    )

    camera_beats = (
        plan_camera_beats(
            cues=cues,
            duration_sec=duration_sec,
            broll_inserts=broll_inserts,
        )
        if dynamic_camera
        else []
    )
    return DirectorPlan(
        duration_sec=duration_sec,
        fps=fps,
        camera_beats=camera_beats,
        broll_inserts=broll_inserts,
    )
