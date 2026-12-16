from __future__ import annotations

import hashlib
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from quzhou_ip.config_loader import PROJECT_ROOT
from quzhou_ip.engines.director import BrollInsert, SubtitleCue


@dataclass
class ActionClipSpec:
    action_id: str
    label: str
    role: str
    path: Path
    duration_sec: float
    keywords: list[str] = field(default_factory=list)


@dataclass
class ActionBeat:
    action_id: str
    label: str
    role: str
    clip_path: Path
    start_sec: float
    end_sec: float
    duration_sec: float
    reason: str
    pingpong_half_frames: int | None = None

    def to_dict(self) -> dict[str, Any]:
        data = {
            "action_id": self.action_id,
            "label": self.label,
            "role": self.role,
            "clip_path": str(self.clip_path),
            "start_sec": round(self.start_sec, 3),
            "end_sec": round(self.end_sec, 3),
            "duration_sec": round(self.duration_sec, 3),
            "reason": self.reason,
        }
        if self.pingpong_half_frames is not None:
            data["pingpong_half_frames"] = self.pingpong_half_frames
        return data


@dataclass
class ActionChoreographyPlan:
    target_duration_sec: float
    total_duration_sec: float
    fps: int
    crossfade_sec: float
    beats: list[ActionBeat] = field(default_factory=list)
    sequence_hash: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "target_duration_sec": round(self.target_duration_sec, 3),
            "total_duration_sec": round(self.total_duration_sec, 3),
            "fps": self.fps,
            "crossfade_sec": round(self.crossfade_sec, 3),
            "sequence_hash": self.sequence_hash,
            "sequence_ids": [beat.action_id for beat in self.beats],
            "beats": [beat.to_dict() for beat in self.beats],
        }


def resolve_action_clips(
    raw_actions: list[dict[str, Any]],
    root: Path = PROJECT_ROOT,
) -> dict[str, ActionClipSpec]:
    clips: dict[str, ActionClipSpec] = {}
    for item in raw_actions:
        action_id = str(item.get("id", "")).strip()
        raw_path = str(item.get("path", "")).strip()
        if not action_id or not raw_path:
            continue
        path = Path(raw_path)
        resolved = path if path.is_absolute() else (root / path)
        if not resolved.exists():
            continue
        duration = float(item.get("duration_sec", 5.16))
        keywords = [str(kw).strip() for kw in (item.get("keywords") or []) if str(kw).strip()]
        clips[action_id] = ActionClipSpec(
            action_id=action_id,
            label=str(item.get("label", action_id)),
            role=str(item.get("role", "explain")),
            path=resolved,
            duration_sec=duration,
            keywords=keywords,
        )
    return clips


def _overlap_duration(a0: float, a1: float, b0: float, b1: float) -> float:
    return max(0.0, min(a1, b1) - max(a0, b0))


def _slot_broll_coverage(start_sec: float, end_sec: float, broll_inserts: list[BrollInsert]) -> float:
    span = max(0.01, end_sec - start_sec)
    covered = sum(_overlap_duration(start_sec, end_sec, ins.start_sec, ins.end_sec) for ins in broll_inserts)
    return min(1.0, covered / span)


def _slot_text(start_sec: float, end_sec: float, cues: list[SubtitleCue]) -> str:
    parts = [
        cue.text
        for cue in cues
        if _overlap_duration(start_sec, end_sec, cue.start_sec, cue.end_sec) > 0.2
    ]
    return " ".join(parts)


def _compute_sequence_hash(
    tokens: list[str],
    fps: int,
    crossfade_sec: float,
    tail_hold_sec: float = 0.5,
) -> str:
    sig = f"{fps}|{crossfade_sec:.3f}|{tail_hold_sec:.2f}|" + ",".join(tokens)
    return hashlib.sha1(sig.encode("utf-8")).hexdigest()[:10]


def plan_action_sequence(
    cues: list[SubtitleCue],
    duration_sec: float,
    clips: dict[str, ActionClipSpec],
    broll_inserts: list[BrollInsert] | None = None,
    fps: int = 25,
    crossfade_sec: float = 0.20,
    opening_action: str = "action_zuoyi",
    closing_action: str = "action_zuoyi",
    safety_tail_sec: float = 0.45,
) -> ActionChoreographyPlan:
    """规划覆盖完整音频时长的多动作无缝编排序列，确保 MuseTalk 1.5 全程正向驱动无倒放跳帧。"""
    if not clips:
        raise ValueError("动作库为空，至少需要 1 条可用动作片段")

    broll_list = list(broll_inserts or [])
    target_total = max(duration_sec + safety_tail_sec, 5.0)
    fade = max(0.0, min(float(crossfade_sec), 0.40))

    fallback_id = next(iter(clips.keys()))
    open_id = opening_action if opening_action in clips else fallback_id
    close_id = closing_action if closing_action in clips else open_id
    explain_id = "action_explain" if "action_explain" in clips else open_id
    recommend_id = "action_recommend" if "action_recommend" in clips else explain_id
    idle_id = "action_idle" if "action_idle" in clips else explain_id

    chosen: list[tuple[ActionClipSpec, str, float, int | None]] = [
        (clips[open_id], "opening_greeting", clips[open_id].duration_sec, None)
    ]
    covered = clips[open_id].duration_sec

    close_clip = clips[close_id]
    close_gain = max(0.5, close_clip.duration_sec - fade)
    reserve_closing = target_total > (covered + close_gain * 0.65)
    # 留出收尾作揖完整区间，让最后约 5 秒恰好呈现完整作揖送客
    desired_close_start = max(covered, duration_sec - close_clip.duration_sec + 0.45)
    middle_target = desired_close_start + fade if reserve_closing else target_total

    rhythm_cycle = [explain_id, idle_id, recommend_id, explain_id, idle_id]
    cycle_idx = 0
    # 先匹配有明确语境的互动动作，再考虑通用的路线推荐。
    gestures = [clip for clip in clips.values() if clip.role == "interaction"]
    gestures.append(clips[recommend_id])
    min_full_step = min(
        clips[cid].duration_sec - fade
        for cid in (explain_id, recommend_id, idle_id)
        if cid in clips
    )

    while covered + min_full_step <= middle_target + 0.25:
        slot_start = max(0.0, covered - fade)
        prev_id = chosen[-1][0].action_id
        est_end = slot_start + clips[explain_id].duration_sec
        broll_ratio = _slot_broll_coverage(slot_start, est_end, broll_list)
        slot_txt = _slot_text(slot_start, est_end, cues)

        match = next(
            ((spec.action_id, kw) for spec in gestures if spec.action_id != prev_id
             for kw in spec.keywords if kw in slot_txt),
            None,
        )

        if broll_ratio >= 0.65 and idle_id in clips and prev_id != idle_id:
            pick_id = idle_id
            reason = "broll_calm_hold"
        elif match:
            pick_id, keyword = match
            reason = f"keyword:{keyword}"
        else:
            pick_id = rhythm_cycle[cycle_idx % len(rhythm_cycle)]
            cycle_idx += 1
            if pick_id == prev_id:
                for candidate in (explain_id, recommend_id, idle_id):
                    if candidate != prev_id and candidate in clips:
                        pick_id = candidate
                        break
            reason = "narrative_rhythm"

        clip = clips[pick_id]
        step_gain = max(0.5, clip.duration_sec - fade)
        if reserve_closing and (covered + step_gain > middle_target + 0.25):
            break
        chosen.append((clip, reason, clip.duration_sec, None))
        covered += step_gain

    # 若距收尾作揖仍有 0.4s~4.5s 空白，插入精确时长的呼吸缓冲桥（首尾仍对齐 anchor frame）
    gap_to_close = middle_target - covered
    if reserve_closing and gap_to_close >= 0.40:
        bridge_clip = clips[idle_id]
        desired_bridge_dur = gap_to_close + fade
        max_half = max(8, min(56, int(round(bridge_clip.duration_sec * fps / 2))))
        half_frames = max(8, min(max_half, int(round((desired_bridge_dur * fps + 1) / 2))))
        bridge_dur = (2 * half_frames - 1) / float(fps)
        chosen.append((bridge_clip, "closing_timing_bridge", bridge_dur, half_frames))
        covered += max(0.4, bridge_dur - fade)

    if reserve_closing:
        chosen.append((close_clip, "closing_farewell", close_clip.duration_sec, None))
        covered += close_gain
    elif covered < target_total - 0.05:
        extra_clip = clips[explain_id]
        chosen.append((extra_clip, "short_clip_extension", extra_clip.duration_sec, None))
        covered += max(0.5, extra_clip.duration_sec - fade)

    beats: list[ActionBeat] = []
    cursor = 0.0
    for idx, (clip, reason, beat_dur, half_frames) in enumerate(chosen):
        start = 0.0 if idx == 0 else max(0.0, cursor - fade)
        end = start + beat_dur
        beats.append(
            ActionBeat(
                action_id=clip.action_id,
                label=clip.label,
                role=clip.role,
                clip_path=clip.path,
                start_sec=start,
                end_sec=end,
                duration_sec=beat_dur,
                reason=reason,
                pingpong_half_frames=half_frames,
            )
        )
        cursor = end

    tokens = [
        f"{b.action_id}:{b.pingpong_half_frames}" if b.pingpong_half_frames else b.action_id
        for b in beats
    ]
    seq_hash = _compute_sequence_hash(tokens, fps=fps, crossfade_sec=fade)
    return ActionChoreographyPlan(
        target_duration_sec=duration_sec,
        total_duration_sec=cursor,
        fps=fps,
        crossfade_sec=fade,
        beats=beats,
        sequence_hash=seq_hash,
    )


def assemble_action_sequence_video(
    plan: ActionChoreographyPlan,
    output_video: Path,
    force: bool = False,
) -> Path:
    """使用 FFmpeg 静态边界微淡化无缝拼接动作序列，输出 25fps 静音母版供 MuseTalk 1.5 直接驱动。"""
    if not plan.beats:
        raise ValueError("动作编排为空，无法拼接视频")

    output_video.parent.mkdir(parents=True, exist_ok=True)
    latest_src_mtime = max(beat.clip_path.stat().st_mtime for beat in plan.beats)
    if (not force) and output_video.exists() and output_video.stat().st_mtime >= latest_src_mtime:
        return output_video

    fps = plan.fps
    fade = plan.crossfade_sec

    if len(plan.beats) == 1:
        src = plan.beats[0].clip_path
        cmd = [
            "ffmpeg",
            "-y",
            "-i",
            str(src),
            "-an",
            "-vf",
            f"fps={fps},format=yuv420p",
            "-c:v",
            "libx264",
            "-preset",
            "fast",
            "-crf",
            "16",
            "-movflags",
            "+faststart",
            str(output_video),
        ]
        subprocess.run(cmd, capture_output=True, text=True, check=True)
        return output_video

    input_args: list[str] = []
    filters: list[str] = []
    for idx, beat in enumerate(plan.beats):
        input_args.extend(["-i", str(beat.clip_path)])
        if beat.pingpong_half_frames is not None:
            half = max(2, int(beat.pingpong_half_frames))
            filters.append(f"[{idx}:v]fps={fps},setsar=1,format=yuv420p,split=2[ib_a_{idx}][ib_b_{idx}]")
            filters.append(f"[ib_a_{idx}]trim=start_frame=0:end_frame={half},setpts=PTS-STARTPTS[ib_f_{idx}]")
            filters.append(
                f"[ib_b_{idx}]trim=start_frame=0:end_frame={half - 1},reverse,setpts=PTS-STARTPTS[ib_r_{idx}]"
            )
            filters.append(
                f"[ib_f_{idx}][ib_r_{idx}]concat=n=2:v=1:a=0,fps={fps},settb=1/{fps},setpts=PTS-STARTPTS,format=yuv420p[v{idx}]"
            )
        else:
            filters.append(
                f"[{idx}:v]fps={fps},settb=1/{fps},setsar=1,setpts=PTS-STARTPTS,format=yuv420p[v{idx}]"
            )

    cur_label = "v0"
    cur_dur = plan.beats[0].duration_sec
    for idx in range(1, len(plan.beats)):
        next_label = f"xf{idx}"
        offset = max(0.0, cur_dur - fade)
        filters.append(
            f"[{cur_label}][v{idx}]xfade=transition=fade:duration={fade:.3f}:offset={offset:.3f}[{next_label}]"
        )
        cur_label = next_label
        cur_dur = offset + plan.beats[idx].duration_sec

    extra_tail = max(0.5, (plan.target_duration_sec + 0.65) - cur_dur)
    filters.append(
        f"[{cur_label}]tpad=stop_mode=clone:stop_duration={extra_tail:.3f},fps={fps},format=yuv420p[vout]"
    )
    filter_script = output_video.with_name(f"{output_video.stem}_xfade.txt")
    filter_script.write_text(";\n".join(filters), encoding="utf-8")

    cmd = [
        "ffmpeg",
        "-y",
        *input_args,
        "-filter_complex_script",
        str(filter_script),
        "-map",
        "[vout]",
        "-an",
        "-c:v",
        "libx264",
        "-pix_fmt",
        "yuv420p",
        "-preset",
        "fast",
        "-crf",
        "16",
        "-movflags",
        "+faststart",
        str(output_video),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    filter_script.unlink(missing_ok=True)
    if proc.returncode != 0:
        raise RuntimeError(
            f"FFmpeg 动作序列拼接失败 (exit={proc.returncode}):\n{proc.stderr[-1600:]}"
        )
    return output_video


def build_master_action_loop(
    clips: dict[str, ActionClipSpec],
    output_video: Path,
    order: list[str] | None = None,
    fps: int = 25,
    crossfade_sec: float = 0.20,
    force: bool = False,
) -> Path:
    """生成一条包含全部动作的通用无缝展示母版视频。"""
    seq_ids = order or ["action_zuoyi", "action_explain", "action_idle", "action_recommend"]
    selected = [clips[cid] for cid in seq_ids if cid in clips]
    if not selected:
        raise ValueError("没有可用的动作片段用于合成主循环母版")

    beats: list[ActionBeat] = []
    cursor = 0.0
    for idx, clip in enumerate(selected):
        start = 0.0 if idx == 0 else max(0.0, cursor - crossfade_sec)
        end = start + clip.duration_sec
        beats.append(
            ActionBeat(
                action_id=clip.action_id,
                label=clip.label,
                role=clip.role,
                clip_path=clip.path,
                start_sec=start,
                end_sec=end,
                duration_sec=clip.duration_sec,
                reason="master_loop",
            )
        )
        cursor = end
    plan = ActionChoreographyPlan(
        target_duration_sec=cursor,
        total_duration_sec=cursor,
        fps=fps,
        crossfade_sec=crossfade_sec,
        beats=beats,
        sequence_hash=_compute_sequence_hash([b.action_id for b in beats], fps=fps, crossfade_sec=crossfade_sec),
    )
    return assemble_action_sequence_video(plan, output_video=output_video, force=force)
