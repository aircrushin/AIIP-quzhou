from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import httpx

from quzhou_ip.config_loader import PROJECT_ROOT, list_topics, load_runtime
from quzhou_ip.pipeline import push_to_livetalking, recompose_campaign, run_campaign
from quzhou_ip.studio_server import run_studio_server


def _check_http(url: str) -> str:
    try:
        resp = httpx.get(url, timeout=2.5)
        return f"ONLINE ({resp.status_code})"
    except Exception:
        return "OFFLINE"


def cmd_doctor() -> int:
    runtime = load_runtime(root=PROJECT_ROOT)
    avatar_cfg = runtime.get("avatar", {})
    duix_api = avatar_cfg.get("duix_avatar", {}).get("api_base", "http://127.0.0.1:8383")
    live_api = avatar_cfg.get("livetalking", {}).get("api_base", "http://127.0.0.1:8010")
    mt_dir = Path(avatar_cfg.get("musetalk", {}).get("repo_dir", ""))
    ditto_dir = Path(avatar_cfg.get("ditto", {}).get("repo_dir", ""))
    sau_dir = Path(runtime.get("publish", {}).get("social_auto_upload_dir", ""))
    base_video = PROJECT_ROOT / avatar_cfg.get("base_video", "assets/avatar/quyouli_base.mp4")

    report = {
        "duix_avatar_8383": _check_http(f"{duix_api.rstrip('/')}/easy/query?code=healthcheck"),
        "livetalking_8010": _check_http(live_api),
        "musetalk_installed": mt_dir.exists(),
        "ditto_installed": ditto_dir.exists(),
        "social_auto_upload_installed": sau_dir.exists(),
        "avatar_base_video_ready": base_video.exists(),
        "avatar_base_video_path": str(base_video),
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="quzhou-ip",
        description="衢州文旅 AI 数字人 IP「衢有礼」全平台营销内容生成 CLI",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("topics", help="列出内置衢州文旅选题库")
    sub.add_parser("doctor", help="检查本机成熟数字人/发布服务接入状态")

    gen = sub.add_parser("generate", help="一次输入生成全平台文案、封面、配音、数字人视频与发布清单")
    gen.add_argument("--topic", default=None, help="内置选题 ID，如 ancient_city_night / xianla_food_tour")
    gen.add_argument("--brief", default=None, help="自定义宣传主题/热点活动一句话需求")
    gen.add_argument(
        "--platforms",
        default=None,
        help="目标平台（逗号分隔），默认全部: douyin,xiaohongshu,shipinhao,bilibili,wechat_mp,weibo",
    )
    gen.add_argument(
        "--video-platforms",
        default="douyin,xiaohongshu,shipinhao,bilibili",
        help="需要合成视频的平台（逗号分隔），默认 douyin,xiaohongshu,shipinhao,bilibili",
    )
    gen.add_argument(
        "--avatar",
        default=None,
        choices=["wav2lip", "local_preview", "duix_avatar", "musetalk", "ditto", "commercial_webhook"],
        help="数字人视频引擎（Mac 默认 wav2lip 调优版，其余读取 config/runtime.yaml）",
    )
    gen.add_argument(
        "--style",
        default=None,
        choices=["realistic", "virtual_3d"],
        help="数字人视觉形象风格：realistic（真人写实版）或 virtual_3d（高颜值3D国风虚拟形象）",
    )
    gen.add_argument(
        "--tts",
        default=None,
        choices=["macos_say", "minimax_speech", "edge_tts", "duix_fish", "cosyvoice"],
        help="语音引擎（Mac 默认 macos_say，其余读取 config/runtime.yaml）",
    )
    gen.add_argument(
        "--voice",
        default=None,
        help="音色预设或音色 ID（如 gentle_senior / warm_bestie / soft_girl）",
    )
    gen.add_argument("--skip-video", action="store_true", help="只生成文案、封面与发布包，跳过视频合成")
    gen.add_argument(
        "--no-cinematic",
        action="store_true",
        help="关闭动态景别与文旅实景 B-Roll 混剪，回退为固定机位口播",
    )

    recomp = sub.add_parser(
        "recompose",
        help="复用已有批次的口型视频与配音，零额度快速重混剪动态景别与实景 B-Roll",
    )
    recomp.add_argument("--campaign-dir", required=True, help="已有宣发批次目录路径")
    recomp.add_argument("--out-dir", default=None, help="新批次输出目录（默认自动新建 sibling 目录，不覆盖旧片）")
    recomp.add_argument(
        "--video-platforms",
        default=None,
        help="指定重混剪平台（逗号分隔），默认全部已有视频平台",
    )
    recomp.add_argument("--no-cinematic", action="store_true", help="关闭动态镜语与 B-Roll")
    recomp.add_argument(
        "--redrive",
        action="store_true",
        help="复用已有配音与字幕，使用本地数字人引擎重新驱动（零 API 额度）",
    )
    recomp.add_argument(
        "--avatar",
        default=None,
        choices=["wav2lip", "local_preview", "duix_avatar", "musetalk", "ditto", "commercial_webhook"],
        help="配合 --redrive 指定重新驱动使用的数字人引擎（Mac 默认 wav2lip 调优版）",
    )

    live = sub.add_parser("live-push", help="将口播文案推送至成熟开源项目 LiveTalking 24小时直播间")
    live.add_argument("--text", required=True, help="播报文案")

    studio = sub.add_parser("studio", help="启动「衢有礼」本地 Web 交互式运营工坊（答辩/路演/日常使用）")
    studio.add_argument("--host", default="127.0.0.1", help="监听地址，默认 127.0.0.1")
    studio.add_argument("--port", type=int, default=8765, help="监听端口，默认 8765")
    studio.add_argument("--open", action="store_true", help="启动后自动在默认浏览器打开")
    sub.add_parser("mcp", help="以标准输入输出提供网页工作台同款 MCP 工具")

    args = parser.parse_args(argv)
    if args.command == "topics":
        for topic in list_topics(root=PROJECT_ROOT):
            print(f"{topic.id:20s} | {topic.category:10s} | {topic.title}")
        return 0
    if args.command == "doctor":
        return cmd_doctor()
    if args.command == "generate":
        plat_list = [p.strip() for p in args.platforms.split(",")] if args.platforms else None
        vid_list = [p.strip() for p in args.video_platforms.split(",") if p.strip()] if args.video_platforms else []
        result = run_campaign(
            topic_id=args.topic,
            custom_brief=args.brief,
            platforms=plat_list,
            video_platforms=vid_list,
            avatar_provider=args.avatar,
            avatar_style=args.style,
            tts_provider=args.tts,
            voice_id=args.voice,
            skip_video=args.skip_video,
            cinematic_edit=False if args.no_cinematic else None,
        )
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    if args.command == "recompose":
        vid_list = [p.strip() for p in args.video_platforms.split(",") if p.strip()] if args.video_platforms else None
        result = recompose_campaign(
            campaign_dir=args.campaign_dir,
            out_dir=args.out_dir,
            video_platforms=vid_list,
            cinematic_edit=not args.no_cinematic,
            redrive_avatar=args.redrive,
            avatar_provider=args.avatar,
            root=PROJECT_ROOT,
        )
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    if args.command == "live-push":
        res = push_to_livetalking(args.text, root=PROJECT_ROOT)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0
    if args.command == "studio":
        run_studio_server(host=args.host, port=args.port, open_browser=args.open, root=PROJECT_ROOT)
        return 0
    if args.command == "mcp":
        from quzhou_ip.studio_mcp import serve

        return serve(PROJECT_ROOT)
    return 1


if __name__ == "__main__":
    sys.exit(main())
