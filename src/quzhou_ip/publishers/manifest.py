from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from jinja2 import Environment, FileSystemLoader, select_autoescape

from quzhou_ip.config_loader import PROJECT_ROOT
from quzhou_ip.models import AvatarRenderResult, CampaignPack


def export_publish_bundles(
    pack: CampaignPack,
    campaign_dir: Path,
    renders: dict[str, AvatarRenderResult],
    covers: dict[str, Path],
    carousels: dict[str, list[Path]] | None = None,
) -> Path:
    """生成统一发布清单 + 兼容 dreammis/social-auto-upload 的单平台发布目录。"""
    publish_dir = campaign_dir / "publish_bundle"
    publish_dir.mkdir(parents=True, exist_ok=True)

    records: list[dict[str, Any]] = []
    for key, script in pack.scripts.items():
        plat_dir = publish_dir / key
        plat_dir.mkdir(parents=True, exist_ok=True)

        # social-auto-upload 兼容规范：同名 .txt 第一行为标题，第二行为空格分隔 #话题
        meta_txt = plat_dir / "upload_meta.txt"
        tags_str = " ".join(f"#{t}" for t in script.hashtags)
        meta_txt.write_text(f"{script.title}\n{tags_str}\n", encoding="utf-8")

        copy_md = plat_dir / "copywriting.md"
        copy_md.write_text(
            f"# {script.platform_label}发布稿｜{script.title}\n\n"
            f"- 建议发布时间：{script.scheduled_time}\n"
            f"- 画幅规格：{script.aspect_ratio} ({script.resolution})\n"
            f"- 预计时长：{script.estimated_duration_sec} 秒\n\n"
            f"## 口播脚本\n\n{script.spoken_script}\n\n"
            f"## 平台正文 / 简介\n\n{script.caption_body}\n\n"
            f"## 分镜建议\n\n"
            + "\n".join(
                f"- **{s['segment']}**：{s['visual']}｜素材建议：{s['broll']}"
                for s in script.storyboard
            )
            + "\n",
            encoding="utf-8",
        )

        render = renders.get(key)
        cover = covers.get(key)
        carousel_paths = (carousels or {}).get(key) or []
        sidecar_txt: Path | None = None
        if render and render.video_path:
            sidecar_txt = render.video_path.with_suffix(".txt")
            sidecar_txt.parent.mkdir(parents=True, exist_ok=True)
            sidecar_txt.write_text(f"{script.title}\n{tags_str}\n", encoding="utf-8")
        records.append(
            {
                "platform": key,
                "platform_label": script.platform_label,
                "title": script.title,
                "hashtags": script.hashtags,
                "scheduled_time": script.scheduled_time,
                "aspect_ratio": script.aspect_ratio,
                "resolution": script.resolution,
                "video_path": str(render.video_path) if render else None,
                "video_sidecar_txt": str(sidecar_txt) if sidecar_txt else None,
                "cover_path": str(cover) if cover else None,
                "carousel_slides": [str(p) for p in carousel_paths],
                "meta_txt_path": str(meta_txt),
                "copywriting_path": str(copy_md),
                "publish_channel": script.publish_channel,
                "avatar_provider": render.provider if render else "text_only",
            }
        )

    manifest = {
        "campaign_id": pack.campaign_id,
        "created_at": pack.created_at,
        "topic_id": pack.topic_id,
        "topic_title": pack.topic_title,
        "persona_name": pack.persona_name,
        "brand_slogan": pack.brand_slogan,
        "compliance_notes": pack.compliance_notes,
        "items": records,
    }
    manifest_path = publish_dir / "publish_manifest.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return manifest_path


def render_dashboard_html(
    pack: CampaignPack,
    campaign_dir: Path,
    renders: dict[str, AvatarRenderResult],
    covers: dict[str, Path],
    carousels: dict[str, list[Path]] | None = None,
    root: Path = PROJECT_ROOT,
) -> Path:
    tpl_dir = root / "src" / "quzhou_ip" / "templates"
    env = Environment(
        loader=FileSystemLoader(str(tpl_dir)),
        autoescape=select_autoescape(["html", "html.j2"]),
    )
    tpl = env.get_template("dashboard.html.j2")
    items = []
    for key, script in pack.scripts.items():
        render = renders.get(key)
        cover = covers.get(key)
        carousel_paths = (carousels or {}).get(key) or []
        items.append(
            {
                "script": script,
                "cover_rel": cover.relative_to(campaign_dir).as_posix() if cover and cover.exists() else "",
                "video_rel": render.video_path.relative_to(campaign_dir).as_posix() if render and render.video_path.exists() else "",
                "carousel_rels": [
                    p.relative_to(campaign_dir).as_posix() for p in carousel_paths if p.exists()
                ],
                "mode_note": render.mode_note if render else "图文/长文渠道（无需口播视频）",
                "duration_sec": round(render.duration_sec, 1) if render else 0,
                "provider": render.provider if render else "text_card",
            }
        )
    html_text = tpl.render(pack=pack, items=items)
    dashboard_path = campaign_dir / "campaign_dashboard.html"
    dashboard_path.write_text(html_text, encoding="utf-8")
    return dashboard_path
