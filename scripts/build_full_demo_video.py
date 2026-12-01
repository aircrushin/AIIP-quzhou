from __future__ import annotations

import shutil
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from build_award_showcase import (
    FPS,
    HEIGHT,
    WIDTH,
    _base_css,
    _build_closing_segment,
    _build_omnichannel_segment,
    _build_phone_composite_segment,
    _build_static_motion_segment,
    _concat_with_xfade,
    _render_act2_backdrop,
    _render_act3_backdrop,
    _render_act4_backdrop,
    _render_act5_png,
    _render_act6_backdrop,
    _render_opening_png,
    _run,
)
from quzhou_ip.config_loader import PROJECT_ROOT, load_runtime
from quzhou_ip.engines.audio_designer import ensure_audio_assets
from quzhou_ip.engines.visual_renderer import _render_html_to_png, render_rounded_mask


def _render_studio_demo_backdrop(out_png: Path, edge_path: str) -> Path:
    html = f"""<!DOCTYPE html><html><head><meta charset="UTF-8"><style>
    {_base_css()}
    .topbar {{
      position: absolute; left: 56px; right: 56px; top: 34px; height: 64px;
      display: flex; align-items: center; justify-content: space-between; z-index: 2;
    }}
    .top-left {{ display: flex; align-items: center; gap: 18px; }}
    .top-title {{ font-size: 30px; font-weight: 800; color: #fff6e4; letter-spacing: 1px; }}
    .top-pills {{ display: flex; gap: 10px; }}
    .top-pills .pill {{ font-size: 16px; padding: 7px 14px; }}
    .screen-frame {{
      position: absolute; left: 156px; top: 108px; width: 1608px; height: 908px;
      border-radius: 22px; border: 2px solid rgba(226, 180, 102, 0.72);
      background: #071315;
      box-shadow: 0 26px 76px rgba(0, 0, 0, 0.72), 0 0 42px rgba(226, 180, 102, 0.16);
      z-index: 2;
    }}
    .footer-bar {{
      position: absolute; left: 56px; right: 56px; bottom: 24px;
      text-align: center; font-size: 18px; color: #d9e6e4; letter-spacing: 1px; z-index: 2;
    }}
    .footer-bar strong {{ color: #f3d79e; font-weight: 700; }}
    </style></head><body>
      <div class="gold-frame"></div>
      <div class="topbar">
        <div class="top-left">
          <div class="chapter-tag">04 · Web 运营工坊实操演示</div>
          <div class="top-title">quzhou-ip studio · 本地 GPU + 云端 API 一站式工作台</div>
        </div>
        <div class="top-pills">
          <span class="pill">多轨时间轴直达</span>
          <span class="pill">六端审片切换</span>
          <span class="pill">一句话热点简报</span>
          <span class="pill">深浅双主题</span>
        </div>
      </div>
      <div class="screen-frame"></div>
      <div class="footer-bar">
        <strong>真实录屏演示：</strong>点击多轨导演时间轴跳转实景画卡 · 抖音 / 小红书 / B站多端审片与文案复制 · 历史批次切换 · 自定义热点简报与双外观切换
      </div>
    </body></html>"""
    return _render_html_to_png(html, out_png, WIDTH, HEIGHT, edge_path)


def _build_studio_recording_segment(
    backdrop_png: Path,
    studio_video: Path,
    mask_png: Path,
    bgm_path: Path,
    chime_path: Path,
    duration_sec: float,
    out_mp4: Path,
) -> Path:
    fade_out_st = max(0.3, duration_sec - 0.8)
    fc = (
        f"[0:v]fps={FPS},format=rgba[bg];"
        f"[1:v]fps={FPS},scale=1600:900:flags=lanczos,setsar=1,format=rgba[vid];"
        f"[2:v]fps={FPS},format=gray[msk];"
        f"[vid][msk]alphamerge[vrnd];"
        f"[bg][vrnd]overlay=160:112:shortest=1,format=yuv420p[vout];"
        f"[3:a]atrim=start=4.0:duration={duration_sec:.2f},asetpts=PTS-STARTPTS,"
        f"aresample=44100,aformat=channel_layouts=stereo,volume=0.78,"
        f"afade=t=in:st=0:d=0.45,afade=t=out:st={fade_out_st:.2f}:d=0.75[bgm];"
        f"[4:a]aresample=44100,aformat=channel_layouts=stereo,volume=0.32,adelay=200|200[sfx];"
        f"[bgm][sfx]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.95[aout]"
    )
    _run([
        "ffmpeg", "-y", "-v", "error",
        "-loop", "1", "-t", f"{duration_sec:.3f}", "-i", str(backdrop_png),
        "-t", f"{duration_sec:.3f}", "-i", str(studio_video),
        "-loop", "1", "-t", f"{duration_sec:.3f}", "-i", str(mask_png),
        "-stream_loop", "-1", "-i", str(bgm_path),
        "-i", str(chime_path),
        "-filter_complex", fc,
        "-map", "[vout]", "-map", "[aout]",
        "-c:v", "libx264", "-preset", "fast", "-crf", "18", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k", "-ar", "44100", "-ac", "2",
        "-t", f"{duration_sec:.3f}",
        str(out_mp4),
    ])
    return out_mp4


def _build_qa_contact_sheet(video_mp4: Path, out_png: Path) -> Path:
    timestamps = [2.5, 11.0, 21.5, 32.0, 44.0, 56.0, 69.0, 79.0]
    work_frames = out_png.parent / "_qa_frames"
    work_frames.mkdir(parents=True, exist_ok=True)
    try:
        frame_paths: list[Path] = []
        for idx, ts in enumerate(timestamps, start=1):
            fp = work_frames / f"f{idx}.png"
            _run([
                "ffmpeg", "-y", "-v", "error",
                "-ss", f"{ts:.2f}", "-i", str(video_mp4),
                "-frames:v", "1", "-vf", "scale=640:360",
                str(fp),
            ])
            frame_paths.append(fp)
        inputs: list[str] = []
        for fp in frame_paths:
            inputs.extend(["-i", str(fp)])
        _run([
            "ffmpeg", "-y", "-v", "error",
            *inputs,
            "-filter_complex", "xstack=inputs=8:layout=0_0|w0_0|w0+w1_0|w0+w1+w2_0|0_h0|w0_h0|w0+w1_h0|w0+w1+w2_h0",
            str(out_png),
        ])
    finally:
        shutil.rmtree(work_frames, ignore_errors=True)
    return out_png


def build_full_demo_video(
    ancient_dir: Path,
    xianla_dir: Path,
    studio_recording: Path,
    output_mp4: Path,
    root: Path = PROJECT_ROOT,
) -> Path:
    runtime = load_runtime(root=root)
    edge_path = str(
        runtime.get("video", {}).get(
            "edge_browser_path",
            "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe",
        )
    )
    audio_elegant = ensure_audio_assets({"bgm_mood": "elegant"}, root=root)
    bgm_elegant: Path = audio_elegant["bgm_path"]
    chime_wav: Path = audio_elegant["sfx_path"]

    portrait = root / "assets" / "avatar" / "quyouli_real.png"
    broll_dir = root / "assets" / "broll"
    bg_night = broll_dir / "shuitingmen_night.jpg"

    work_dir = output_mp4.parent / "_work_full"
    work_dir.mkdir(parents=True, exist_ok=True)

    try:
        p1 = _render_opening_png(work_dir / "s1_opening.png", portrait, bg_night, edge_path)
        p2 = _render_act2_backdrop(work_dir / "s2_bg.png", edge_path)
        p3 = _render_act3_backdrop(work_dir / "s3_bg.png", broll_dir, edge_path)
        p4 = _render_act4_backdrop(work_dir / "s4_bg.png", edge_path)
        p_studio = _render_studio_demo_backdrop(work_dir / "s_studio_bg.png", edge_path)
        p5 = _render_act5_png(work_dir / "s5_arch.png", edge_path)
        p6 = _render_act6_backdrop(work_dir / "s6_closing_bg.png", bg_night, edge_path)

        m_phone = render_rounded_mask(506, 900, 24, work_dir / "m_phone.png")
        m_close = render_rounded_mask(472, 840, 24, work_dir / "m_close.png")
        m_xhs = render_rounded_mask(450, 600, 18, work_dir / "m_xhs.png")
        m_bili = render_rounded_mask(840, 472, 18, work_dir / "m_bili.png")
        m_sp = render_rounded_mask(360, 640, 18, work_dir / "m_sp.png")
        m_studio = render_rounded_mask(1600, 900, 18, work_dir / "m_studio.png")

        s1 = _build_static_motion_segment(p1, bgm_elegant, chime_wav, 5.50, 0.04, 0.0, work_dir / "01.mp4")
        s2 = _build_phone_composite_segment(
            p2,
            ancient_dir / "media" / "douyin" / "douyin_final.mp4",
            m_phone,
            ss_sec=0.00,
            duration_sec=12.00,
            pos_x=110,
            pos_y=90,
            vid_w=506,
            vid_h=900,
            out_mp4=work_dir / "02.mp4",
        )
        s3 = _build_phone_composite_segment(
            p3,
            xianla_dir / "media" / "douyin" / "douyin_final.mp4",
            m_phone,
            ss_sec=5.40,
            duration_sec=8.60,
            pos_x=1304,
            pos_y=90,
            vid_w=506,
            vid_h=900,
            out_mp4=work_dir / "03.mp4",
        )
        s4 = _build_omnichannel_segment(
            p4,
            xhs_video=ancient_dir / "media" / "xiaohongshu" / "xiaohongshu_final.mp4",
            bili_video=ancient_dir / "media" / "bilibili" / "bilibili_final.mp4",
            sp_video=ancient_dir / "media" / "shipinhao" / "shipinhao_final.mp4",
            mask_xhs=m_xhs,
            mask_bili=m_bili,
            mask_sp=m_sp,
            duration_sec=13.60,
            out_mp4=work_dir / "04.mp4",
        )
        s_studio = _build_studio_recording_segment(
            p_studio,
            studio_recording,
            m_studio,
            bgm_elegant,
            chime_wav,
            duration_sec=26.00,
            out_mp4=work_dir / "05_studio.mp4",
        )
        s5 = _build_static_motion_segment(p5, bgm_elegant, chime_wav, 10.50, 0.032, 12.0, work_dir / "06_arch.mp4")
        s6 = _build_closing_segment(
            p6,
            ancient_dir / "media" / "douyin" / "douyin_final.mp4",
            m_close,
            bgm_elegant,
            ss_sec=33.50,
            clip_dur=7.10,
            hold_dur=3.40,
            out_mp4=work_dir / "07_close.mp4",
        )

        output_mp4.parent.mkdir(parents=True, exist_ok=True)
        _concat_with_xfade(
            [
                (s1, 5.50),
                (s2, 12.00),
                (s3, 8.60),
                (s4, 13.60),
                (s_studio, 26.00),
                (s5, 10.50),
                (s6, 10.50),
            ],
            output_mp4,
        )
        _build_qa_contact_sheet(output_mp4, output_mp4.parent / "_qa_full_demo_8frames.png")
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)
    return output_mp4


if __name__ == "__main__":
    out = build_full_demo_video(
        ancient_dir=PROJECT_ROOT / "output" / "20261129_012431_ancient_city_night_cinematic",
        xianla_dir=PROJECT_ROOT / "output" / "20261129_012358_xianla_food_tour_cinematic",
        studio_recording=PROJECT_ROOT / "output" / "full_demo" / "studio_walkthrough_1080p.webm",
        output_mp4=PROJECT_ROOT / "output" / "full_demo" / "quyouli_full_demo.mp4",
    )
    sub_dir = PROJECT_ROOT / "submission_pack" / "01_60秒路演总宣传片"
    if sub_dir.exists():
        shutil.copy2(out, sub_dir / "衢有礼_AI文旅数字人_完整演示视频.mp4")
    print(f"FULL_DEMO_READY: {out}")
