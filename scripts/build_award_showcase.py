from __future__ import annotations

import base64
import shutil
import subprocess
from pathlib import Path

from quzhou_ip.config_loader import PROJECT_ROOT, load_runtime
from quzhou_ip.engines.audio_designer import ensure_audio_assets
from quzhou_ip.engines.visual_renderer import _render_html_to_png, render_rounded_mask

WIDTH = 1920
HEIGHT = 1080
FPS = 25
XFADE = 0.45


def _data_uri(path: Path) -> str:
    ext = path.suffix.lower().lstrip(".")
    mime = "image/jpeg" if ext in {"jpg", "jpeg"} else f"image/{ext}"
    b64 = base64.b64encode(path.read_bytes()).decode("ascii")
    return f"data:{mime};base64,{b64}"


def _run(cmd: list[str]) -> None:
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if proc.returncode != 0:
        raise RuntimeError(f"Command failed ({proc.returncode}):\n{proc.stderr[-1800:]}")


def _base_css() -> str:
    return """
    * { box-sizing: border-box; margin: 0; padding: 0; }
    body {
      width: 1920px; height: 1080px; overflow: hidden;
      font-family: "Microsoft YaHei", "PingFang SC", sans-serif;
      background: radial-gradient(circle at 18% 18%, #163a3e 0%, #0a1b1d 55%, #061012 100%);
      color: #f6efe2;
      position: relative;
    }
    .gold-frame {
      position: absolute; inset: 26px;
      border: 1.5px solid rgba(226, 180, 102, 0.28);
      border-radius: 22px;
      pointer-events: none;
    }
    .seal {
      display: inline-flex; align-items: center; gap: 10px;
      padding: 8px 22px; border-radius: 999px;
      background: linear-gradient(135deg, #b83b2a, #d85838);
      color: #fff; font-size: 20px; font-weight: 700; letter-spacing: 3px;
      box-shadow: 0 8px 24px rgba(184, 59, 42, 0.35);
    }
    .chapter-tag {
      display: inline-flex; align-items: center; gap: 10px;
      padding: 7px 20px; border-radius: 999px;
      background: rgba(226, 180, 102, 0.14);
      border: 1px solid rgba(226, 180, 102, 0.45);
      color: #f3d79e; font-size: 20px; font-weight: 700; letter-spacing: 2px;
    }
    .card {
      background: rgba(16, 39, 42, 0.86);
      border: 1px solid rgba(226, 180, 102, 0.26);
      border-radius: 18px;
      box-shadow: 0 18px 42px rgba(0, 0, 0, 0.36);
    }
    .pill {
      display: inline-block; padding: 9px 18px; border-radius: 999px;
      background: rgba(226, 180, 102, 0.12);
      border: 1px solid rgba(226, 180, 102, 0.34);
      color: #f6e2b6; font-size: 19px; font-weight: 600;
    }
    """


def _render_opening_png(out_png: Path, portrait: Path, bg_night: Path, edge_path: str) -> Path:
    html = f"""<!DOCTYPE html><html><head><meta charset="UTF-8"><style>
    {_base_css()}
    .bg-photo {{
      position: absolute; inset: 0;
      background: url('{_data_uri(bg_night)}') center/cover no-repeat;
      opacity: 0.18; filter: blur(4px) saturate(1.15);
    }}
    .bg-wash {{
      position: absolute; inset: 0;
      background: linear-gradient(100deg, rgba(6,16,18,0.95) 0%, rgba(10,27,29,0.86) 54%, rgba(10,27,29,0.58) 100%);
    }}
    .wrap {{
      position: relative; z-index: 2; width: 100%; height: 100%;
      display: grid; grid-template-columns: 1.18fr 0.82fr; align-items: center;
      padding: 84px 96px;
    }}
    h1 {{
      font-size: 84px; line-height: 1.12; font-weight: 800; margin-top: 28px;
      background: linear-gradient(180deg, #fff7e6 0%, #e7be72 100%);
      -webkit-background-clip: text; -webkit-text-fill-color: transparent;
      letter-spacing: 2px;
    }}
    .sub {{
      font-size: 32px; color: #d7e4e1; margin-top: 22px; line-height: 1.5; font-weight: 500;
    }}
    .desc {{
      font-size: 23px; color: #9eb9b6; margin-top: 18px; line-height: 1.65; max-width: 860px;
    }}
    .pillars {{
      display: grid; grid-template-columns: repeat(4, 1fr); gap: 16px; margin-top: 44px; max-width: 900px;
    }}
    .pillar {{
      padding: 18px 16px; border-radius: 16px;
      background: rgba(16, 40, 44, 0.82); border: 1px solid rgba(226, 180, 102, 0.30);
    }}
    .pillar strong {{ display: block; font-size: 24px; color: #f4d69a; margin-bottom: 6px; }}
    .pillar span {{ font-size: 16px; color: #b7ccc9; }}
    .portrait-stage {{
      display: flex; justify-content: center; align-items: center;
    }}
    .arch {{
      width: 560px; height: 790px; border-radius: 280px 280px 28px 28px; overflow: hidden;
      border: 3px solid rgba(226, 180, 102, 0.72);
      box-shadow: 0 28px 80px rgba(0, 0, 0, 0.65), 0 0 60px rgba(226, 180, 102, 0.18);
      position: relative;
    }}
    .arch img {{ width: 100%; height: 100%; object-fit: cover; object-position: top center; }}
    .arch-badge {{
      position: absolute; left: 26px; right: 26px; bottom: 24px;
      padding: 14px 20px; border-radius: 14px;
      background: rgba(8, 20, 22, 0.82); border: 1px solid rgba(226, 180, 102, 0.45);
      display: flex; justify-content: space-between; align-items: center;
    }}
    .arch-badge strong {{ font-size: 22px; color: #f6e0b3; }}
    .arch-badge span {{ font-size: 16px; color: #b7ccc9; }}
    </style></head><body>
      <div class="bg-photo"></div><div class="bg-wash"></div><div class="gold-frame"></div>
      <div class="wrap">
        <div>
          <div class="seal">南孔圣地 · 衢州有礼</div>
          <h1>「衢有礼」<br/>AI 文旅数字人 IP</h1>
          <div class="sub">全平台零边际成本营销内容工业化方案</div>
          <div class="desc">融合南孔作揖礼、宋韵青瓷汉服与烂柯围棋玉簪，以开源本地 GPU 口型驱动、同图 4 动作无缝编排与 AI 导演实景混剪，实现一键生成 6 大平台宣发全案。</div>
          <div class="pillars">
            <div class="pillar"><strong>宋韵 IP</strong><span>作揖礼 × 围棋簪</span></div>
            <div class="pillar"><strong>4 动作库</strong><span>同图首尾帧无缝</span></div>
            <div class="pillar"><strong>本地 GPU</strong><span>视频驱动成本 ¥0</span></div>
            <div class="pillar"><strong>6 端分发</strong><span>3–6 分钟全案出片</span></div>
          </div>
        </div>
        <div class="portrait-stage">
          <div class="arch">
            <img src="{_data_uri(portrait)}" />
            <div class="arch-badge">
              <strong>AI 推荐官 · 衢有礼</strong>
              <span>Quzhou Culture &amp; Tourism</span>
            </div>
          </div>
        </div>
      </div>
    </body></html>"""
    return _render_html_to_png(html, out_png, WIDTH, HEIGHT, edge_path)


def _render_act2_backdrop(out_png: Path, edge_path: str) -> Path:
    html = f"""<!DOCTYPE html><html><head><meta charset="UTF-8"><style>
    {_base_css()}
    .phone-frame {{
      position: absolute; left: 102px; top: 82px; width: 522px; height: 916px;
      border-radius: 30px; border: 2px solid rgba(226, 180, 102, 0.65);
      background: #040b0c;
      box-shadow: 0 28px 70px rgba(0, 0, 0, 0.68), 0 0 42px rgba(226, 180, 102, 0.16);
    }}
    .phone-cap {{
      position: absolute; left: 102px; top: 1012px; width: 522px; text-align: center;
      font-size: 18px; color: #c7d9d6; letter-spacing: 1px;
    }}
    .right {{
      position: absolute; left: 696px; top: 102px; width: 1120px;
    }}
    h2 {{ font-size: 58px; font-weight: 800; color: #fff4de; margin-top: 24px; line-height: 1.2; }}
    .lead {{ font-size: 25px; color: #b8cecb; margin-top: 16px; line-height: 1.6; }}
    .grid {{ display: grid; grid-template-columns: 1fr 1fr; gap: 22px; margin-top: 38px; }}
    .feat {{ padding: 26px 28px; }}
    .feat .k {{ font-size: 17px; color: #e2b466; font-weight: 700; letter-spacing: 1.5px; }}
    .feat .v {{ font-size: 26px; color: #fff8ea; font-weight: 700; margin-top: 10px; }}
    .feat .d {{ font-size: 18px; color: #a7c0bd; margin-top: 10px; line-height: 1.55; }}
    .timeline-preview {{
      margin-top: 28px; padding: 22px 26px;
    }}
    .tl-title {{ font-size: 18px; color: #f2d59a; font-weight: 700; margin-bottom: 14px; }}
    .tl-chips {{ display: flex; flex-wrap: wrap; gap: 10px; }}
    .chip {{ padding: 9px 16px; border-radius: 10px; font-size: 17px; font-weight: 600; }}
    .c-zuoyi {{ background: rgba(200,75,49,0.34); border: 1px solid rgba(235,120,95,0.5); color: #ffd9cf; }}
    .c-exp {{ background: rgba(89,179,157,0.28); border: 1px solid rgba(110,210,185,0.45); color: #d9fff5; }}
    .c-rec {{ background: rgba(226,180,102,0.28); border: 1px solid rgba(226,180,102,0.5); color: #ffefc8; }}
    .c-idl {{ background: rgba(158,183,180,0.20); border: 1px solid rgba(180,205,202,0.35); color: #dcebe9; }}
    </style></head><body>
      <div class="gold-frame"></div>
      <div class="phone-frame"></div>
      <div class="phone-cap">实拍成片直出 · 抖音 9:16（水亭门古城夜游与南孔儒风）</div>
      <div class="right">
        <div class="chapter-tag">01 · 文化人格与多动作口型驱动</div>
        <h2>同图首尾帧 4 动作无缝编排<br/>打破僵硬站桩播报</h2>
        <div class="lead">所有动作以同一张宋韵青瓷形象锚定首尾帧，按字幕语义自动编排起手礼、讲解与引荐动作，衔接零跳切。</div>
        <div class="grid">
          <div class="card feat">
            <div class="k">DUAL-ENGINE AVATAR</div>
            <div class="v">双引擎分级数字人驱动</div>
            <div class="d">日常快反走本地 RTX 4060 Ti MuseTalk 1.5（¥0 边际费）；旗舰主推切商业端到端 Avatar 释放微表情与自然手势。</div>
          </div>
          <div class="card feat">
            <div class="k">NATURAL VOICE &amp; AUDIO</div>
            <div class="v">温暖闺蜜音色 + 国风闪避</div>
            <div class="d">MiniMax speech-2.8-hd 配音，本地合成五声古筝 BGM 与人声侧链闪避。</div>
          </div>
        </div>
        <div class="card timeline-preview">
          <div class="tl-title">智能动作节拍编排示例（开篇行作揖礼 → 语义轮换 → 微笑作揖收尾）</div>
          <div class="tl-chips">
            <span class="chip c-zuoyi">0.0s 作揖礼开场</span>
            <span class="chip c-exp">4.8s 摊掌讲解</span>
            <span class="chip c-rec">9.6s 侧身引荐</span>
            <span class="chip c-idl">14.4s 自然呼吸</span>
            <span class="chip c-exp">19.2s 文化讲述</span>
            <span class="chip c-rec">24.0s 美食推荐</span>
            <span class="chip c-zuoyi">36.2s 作揖收尾</span>
          </div>
        </div>
      </div>
    </body></html>"""
    return _render_html_to_png(html, out_png, WIDTH, HEIGHT, edge_path)


def _render_act3_backdrop(out_png: Path, broll_dir: Path, edge_path: str) -> Path:
    cards = [
        ("炭炉现烤衢州烤饼", "街头非遗碳水香", broll_dir / "quzhou_kaobing.jpg"),
        ("烂柯山 · 围棋圣地", "山中方一日 · 世上已千年", broll_dir / "lanke_weiqi.jpg"),
        ("水亭门夜色华灯", "蓝调古城沉浸夜游", broll_dir / "shuitingmen_night.jpg"),
        ("常山双柚汁 · 解辣搭子", "清甜胡柚抚平鲜辣", broll_dir / "changshan_huyou.jpg"),
    ]
    thumbs = "".join(
        f"""<div class="thumb">
            <img src="{_data_uri(p)}" />
            <div class="cap"><strong>{t}</strong><span>{s}</span></div>
        </div>"""
        for t, s, p in cards
    )
    html = f"""<!DOCTYPE html><html><head><meta charset="UTF-8"><style>
    {_base_css()}
    .left {{ position: absolute; left: 96px; top: 96px; width: 1128px; }}
    h2 {{ font-size: 56px; font-weight: 800; color: #fff4de; margin-top: 22px; line-height: 1.2; }}
    .lead {{ font-size: 24px; color: #b8cecb; margin-top: 14px; line-height: 1.6; }}
    .gallery {{ display: grid; grid-template-columns: 1fr 1fr; gap: 18px; margin-top: 28px; }}
    .thumb {{
      height: 228px; border-radius: 16px; overflow: hidden; position: relative;
      border: 1px solid rgba(226, 180, 102, 0.36); box-shadow: 0 14px 32px rgba(0,0,0,0.4);
    }}
    .thumb img {{ width: 100%; height: 100%; object-fit: cover; }}
    .thumb .cap {{
      position: absolute; left: 0; right: 0; bottom: 0; padding: 14px 18px;
      background: linear-gradient(180deg, rgba(6,16,18,0) 0%, rgba(6,16,18,0.92) 72%);
    }}
    .thumb .cap strong {{ display: block; font-size: 20px; color: #f6e0b3; }}
    .thumb .cap span {{ font-size: 14px; color: #c7d9d6; }}
    .pills {{ display: flex; flex-wrap: wrap; gap: 12px; margin-top: 26px; }}
    .phone-frame {{
      position: absolute; left: 1296px; top: 82px; width: 522px; height: 916px;
      border-radius: 30px; border: 2px solid rgba(226, 180, 102, 0.65);
      background: #040b0c;
      box-shadow: 0 28px 70px rgba(0, 0, 0, 0.68), 0 0 42px rgba(226, 180, 102, 0.16);
    }}
    .phone-cap {{
      position: absolute; left: 1296px; top: 1012px; width: 522px; text-align: center;
      font-size: 18px; color: #c7d9d6; letter-spacing: 1px;
    }}
    </style></head><body>
      <div class="gold-frame"></div>
      <div class="left">
        <div class="chapter-tag">02 · AI 导演引擎与实景 B-Roll 画卡</div>
        <h2>13 组衢州实景智能卡点<br/>自动切画 + 圆角数字人 PiP</h2>
        <div class="lead">解析逐句 SRT 字幕关键词，在提及景点美食瞬间触发 Ken Burns 实景画卡与玉磬轻提示音，同时右下角无缝保留口型讲解。</div>
        <div class="gallery">{thumbs}</div>
        <div class="pills">
          <span class="pill">字幕关键词精准触发</span>
          <span class="pill">动态景别缓推/近景</span>
          <span class="pill">CC 授权实景全覆盖</span>
          <span class="pill">国风轻快 BGM 自动适配</span>
        </div>
      </div>
      <div class="phone-frame"></div>
      <div class="phone-cap">实拍成片直出 · 抖音 9:16（浙西辣都寻味 24h）</div>
    </body></html>"""
    return _render_html_to_png(html, out_png, WIDTH, HEIGHT, edge_path)


def _render_act4_backdrop(out_png: Path, edge_path: str) -> Path:
    html = f"""<!DOCTYPE html><html><head><meta charset="UTF-8"><style>
    {_base_css()}
    .top {{
      position: absolute; left: 84px; right: 84px; top: 54px;
      display: flex; justify-content: space-between; align-items: center;
    }}
    .top h2 {{ font-size: 44px; font-weight: 800; color: #fff4de; margin-top: 10px; }}
    .top-right {{ text-align: right; color: #b9cfcc; font-size: 20px; line-height: 1.5; }}
    .bezel {{
      position: absolute; border-radius: 22px; background: #040b0c;
      border: 2px solid rgba(226, 180, 102, 0.58);
      box-shadow: 0 24px 64px rgba(0,0,0,0.65);
    }}
    .b-xhs {{ left: 81px; top: 212px; width: 466px; height: 616px; }}
    .b-bili {{ left: 577px; top: 276px; width: 856px; height: 488px; border-color: rgba(235, 195, 118, 0.9); box-shadow: 0 28px 72px rgba(0,0,0,0.72), 0 0 42px rgba(226,180,102,0.22); }}
    .b-dy {{ left: 1463px; top: 192px; width: 376px; height: 656px; }}
    .lbl {{
      position: absolute; text-align: center; font-size: 20px; font-weight: 700; color: #f4d89f;
    }}
    .l-xhs {{ left: 81px; top: 842px; width: 466px; }}
    .l-bili {{ left: 577px; top: 782px; width: 856px; font-size: 22px; }}
    .l-dy {{ left: 1463px; top: 862px; width: 376px; }}
    .bottom-bar {{
      position: absolute; left: 84px; right: 84px; bottom: 52px;
      padding: 18px 28px; border-radius: 16px;
      background: rgba(16, 39, 42, 0.88); border: 1px solid rgba(226, 180, 102, 0.28);
      display: flex; justify-content: space-between; align-items: center;
    }}
    .bottom-bar span {{ font-size: 19px; color: #dfeae8; font-weight: 600; }}
    .bottom-bar strong {{ color: #f5d89e; }}
    </style></head><body>
      <div class="gold-frame"></div>
      <div class="top">
        <div>
          <div class="chapter-tag">03 · 一源多端工业化适配（三画幅同屏实测）</div>
          <h2>一次选题输入 → 六大平台全套成片与发布包</h2>
        </div>
        <div class="top-right">
          <div>抖音 / 视频号 <strong>9:16</strong> · 小红书 <strong>3:4</strong> · B站 <strong>16:9</strong></div>
          <div>同步输出公众号长文 + 微博热搜帖 + 自动发布清单</div>
        </div>
      </div>
      <div class="bezel b-xhs"></div>
      <div class="bezel b-bili"></div>
      <div class="bezel b-dy"></div>
      <div class="lbl l-xhs">小红书 · 3:4 竖版种草</div>
      <div class="lbl l-bili">B站 · 16:9 横屏双栏（实时原声播报）</div>
      <div class="lbl l-dy">视频号 / 抖音 · 9:16 竖屏</div>
      <div class="bottom-bar">
        <span><strong>抖音 9:16</strong> 竖屏强钩子</span>
        <span><strong>小红书 3:4</strong> 抄作业体攻略</span>
        <span><strong>视频号 9:16</strong> 家庭慢游口吻</span>
        <span><strong>B站 16:9</strong> 左实景右人像</span>
        <span><strong>公众号 / 微博</strong> 图文与话题清单</span>
      </div>
    </body></html>"""
    return _render_html_to_png(html, out_png, WIDTH, HEIGHT, edge_path)


def _render_act5_png(out_png: Path, edge_path: str) -> Path:
    html = f"""<!DOCTYPE html><html><head><meta charset="UTF-8"><style>
    {_base_css()}
    .wrap {{ position: relative; z-index: 2; padding: 72px 88px; height: 100%; }}
    h2 {{ font-size: 54px; font-weight: 800; color: #fff4de; margin-top: 18px; }}
    .cols {{ display: grid; grid-template-columns: 1.02fr 0.98fr; gap: 36px; margin-top: 34px; }}
    .pipe {{ display: flex; flex-direction: column; gap: 14px; }}
    .step {{
      padding: 18px 22px; display: flex; align-items: center; gap: 18px;
    }}
    .num {{
      width: 46px; height: 46px; border-radius: 12px; flex-shrink: 0;
      background: linear-gradient(135deg, #c84b31, #e2954b);
      display: flex; align-items: center; justify-content: center;
      font-size: 22px; font-weight: 800; color: #fff;
    }}
    .step strong {{ display: block; font-size: 22px; color: #f6dfaf; }}
    .step span {{ font-size: 16px; color: #b2c8c5; margin-top: 3px; display: block; }}
    .kpis {{ display: grid; grid-template-columns: 1fr 1fr; gap: 18px; }}
    .kpi {{ padding: 24px 24px; }}
    .kpi .big {{
      font-size: 50px; font-weight: 800; line-height: 1.1;
      background: linear-gradient(180deg, #fff5dc 0%, #e5b762 100%);
      -webkit-background-clip: text; -webkit-text-fill-color: transparent;
    }}
    .kpi .t {{ font-size: 20px; color: #e8f0ee; font-weight: 700; margin-top: 10px; }}
    .kpi .s {{ font-size: 15px; color: #9eb9b6; margin-top: 6px; }}
    .table-card {{ margin-top: 20px; padding: 22px 24px; }}
    table {{ width: 100%; border-collapse: collapse; font-size: 17px; }}
    th {{ text-align: left; color: #e2b466; padding: 8px 6px 12px; border-bottom: 1px solid rgba(226,180,102,0.3); }}
    td {{ padding: 11px 6px; border-bottom: 1px solid rgba(255,255,255,0.07); color: #d8e5e3; }}
    td.hi {{ color: #7ae2c6; font-weight: 700; }}
    </style></head><body>
      <div class="gold-frame"></div>
      <div class="wrap">
        <div class="chapter-tag">04 · 技术架构、成熟开源复用与降本增效实测</div>
        <h2>零重造轮子，把每一分算力花在文旅传播效率上</h2>
        <div class="cols">
          <div class="pipe">
            <div class="card step"><div class="num">1</div><div><strong>衢州文旅知识库 + 多平台差异化脚本</strong><span>覆盖古城夜游 / 浙西辣都 / 烂柯围棋 / 龙游奇观，自动附带官方惠民政策合规提示</span></div></div>
            <div class="card step"><div class="num">2</div><div><strong>超自然配音 + 4 动作无缝编排</strong><span>MiniMax speech-2.8-hd 温暖闺蜜音色，精准词级字幕驱动作揖/讲解/引荐节拍</span></div></div>
            <div class="card step"><div class="num">3</div><div><strong>双引擎分级驱动（本地 ¥0 + 商业旗舰）</strong><span>日常热点走本地 MuseTalk 1.5 零接口费出片；重点宣发切即梦 Avatar 1.5 高表现力母版，预留 LiveTalking 24h 直播</span></div></div>
            <div class="card step"><div class="num">4</div><div><strong>AI 导演混剪 + 国风闪避声学设计</strong><span>13 组 CC 实景画卡 Ken Burns 运镜 + 玉磬轻音 + 五声古筝侧链闪避 + -18 dB 广电响度</span></div></div>
            <div class="card step"><div class="num">5</div><div><strong>本地 Web 运营工坊 + 自动发布清单</strong><span>quzhou-ip studio 可视化点播/多轨跳转/零额度重混剪，直连 social-auto-upload</span></div></div>
          </div>
          <div>
            <div class="kpis">
              <div class="card kpi"><div class="big">99%+</div><div class="t">单条制作成本降幅</div><div class="s">传统外拍 ¥5k–15k → 边际成本 &lt; ¥1</div></div>
              <div class="card kpi"><div class="big">30×+</div><div class="t">全平台交付提速</div><div class="s">3–5 天多团队协作 → 3–6 分钟 6 端交付</div></div>
              <div class="card kpi"><div class="big">双轨</div><div class="t">分层算力降本策略</div><div class="s">日常本地 ¥0 快反，旗舰片几元级升级表情手势</div></div>
              <div class="card kpi"><div class="big">100%</div><div class="t">合规与可复现保障</div><div class="s">CC 授权实景 + 官方公告兜底 + 全自动单测</div></div>
            </div>
            <div class="card table-card">
              <table>
                <thead><tr><th>关键维度</th><th>传统文旅宣发</th><th>「衢有礼」AI 工坊</th></tr></thead>
                <tbody>
                  <tr><td>响应热点速度</td><td>策划+拍摄+剪辑 3–5 天</td><td class="hi">一句话简报 3–6 分钟全案</td></tr>
                  <tr><td>画幅与文案适配</td><td>人工二次重剪重配</td><td class="hi">9:16 / 3:4 / 16:9 同步生成</td></tr>
                  <tr><td>改 BGM / 换实景</td><td>返工重渲染耗时长</td><td class="hi">recompose 零额度 20 秒出片</td></tr>
                </tbody>
              </table>
            </div>
          </div>
        </div>
      </div>
    </body></html>"""
    return _render_html_to_png(html, out_png, WIDTH, HEIGHT, edge_path)


def _render_act6_backdrop(out_png: Path, bg_night: Path, edge_path: str) -> Path:
    html = f"""<!DOCTYPE html><html><head><meta charset="UTF-8"><style>
    {_base_css()}
    .bg-photo {{
      position: absolute; inset: 0;
      background: url('{_data_uri(bg_night)}') center/cover no-repeat;
      opacity: 0.22; filter: blur(5px);
    }}
    .bg-wash {{
      position: absolute; inset: 0;
      background: linear-gradient(95deg, rgba(6,16,18,0.88) 0%, rgba(10,27,29,0.92) 55%, rgba(6,16,18,0.96) 100%);
    }}
    .phone-frame {{
      position: absolute; left: 122px; top: 112px; width: 488px; height: 856px;
      border-radius: 30px; border: 2.5px solid rgba(226, 180, 102, 0.75);
      background: #040b0c;
      box-shadow: 0 28px 72px rgba(0, 0, 0, 0.72), 0 0 46px rgba(226, 180, 102, 0.22);
      z-index: 2;
    }}
    .right {{
      position: absolute; left: 700px; top: 188px; width: 1100px; z-index: 2;
    }}
    h1 {{
      font-size: 76px; font-weight: 800; line-height: 1.15; margin-top: 26px;
      background: linear-gradient(180deg, #fff8e8 0%, #e7be72 100%);
      -webkit-background-clip: text; -webkit-text-fill-color: transparent;
    }}
    .sub {{ font-size: 30px; color: #dbe7e5; margin-top: 22px; line-height: 1.55; }}
    .cmd-box {{
      margin-top: 42px; padding: 22px 28px; border-radius: 16px;
      background: rgba(8, 22, 24, 0.90); border: 1px solid rgba(226, 180, 102, 0.42);
      display: inline-block;
    }}
    .cmd-box .k {{ font-size: 16px; color: #9eb9b6; margin-bottom: 8px; }}
    .cmd-box code {{ font-family: Consolas, monospace; font-size: 28px; color: #7ae2c6; font-weight: 700; }}
    .footer-note {{ margin-top: 38px; font-size: 20px; color: #e2b466; letter-spacing: 2px; }}
    </style></head><body>
      <div class="bg-photo"></div><div class="bg-wash"></div><div class="gold-frame"></div>
      <div class="phone-frame"></div>
      <div class="right">
        <div class="seal">南孔圣地 · 衢州有礼</div>
        <h1>让每一座古城<br/>都有自己的 AI 文化代言人</h1>
        <div class="sub">衢州文旅 AI 数字人「衢有礼」· 全平台智能内容生产工坊</div>
        <div class="cmd-box">
          <div class="k">本地一键启动可视化答辩与运营工坊</div>
          <code>quzhou-ip studio --open</code>
        </div>
        <div class="footer-note">作揖有礼 · 欢迎评委与游客相约诗画衢州</div>
      </div>
    </body></html>"""
    return _render_html_to_png(html, out_png, WIDTH, HEIGHT, edge_path)


def _build_static_motion_segment(
    png_path: Path,
    bgm_path: Path,
    chime_path: Path,
    duration_sec: float,
    zoom_delta: float,
    bgm_start_sec: float,
    out_mp4: Path,
) -> Path:
    frames = int(round(duration_sec * FPS))
    up_w, up_h = WIDTH * 2, HEIGHT * 2
    fade_out_st = max(0.2, duration_sec - 0.8)
    fc = (
        f"[0:v]scale={up_w}:{up_h}:flags=lanczos,"
        f"zoompan=z='1.0+{zoom_delta:.4f}*min(on/{max(1, frames - 1)},1)':"
        f"x='(iw-iw/zoom)/2':y='(ih-ih/zoom)/2':d={frames}:s={WIDTH}x{HEIGHT}:fps={FPS},"
        f"format=yuv420p[vout];"
        f"[1:a]atrim=start={bgm_start_sec:.2f}:duration={duration_sec:.2f},asetpts=PTS-STARTPTS,"
        f"aresample=44100,aformat=channel_layouts=stereo,volume=0.82,"
        f"afade=t=in:st=0:d=0.45,afade=t=out:st={fade_out_st:.2f}:d=0.75[bgm];"
        f"[2:a]aresample=44100,aformat=channel_layouts=stereo,volume=0.35,adelay=250|250[sfx];"
        f"[bgm][sfx]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.95[aout]"
    )
    _run([
        "ffmpeg", "-y", "-v", "error",
        "-i", str(png_path),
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


def _build_phone_composite_segment(
    backdrop_png: Path,
    video_path: Path,
    mask_png: Path,
    ss_sec: float,
    duration_sec: float,
    pos_x: int,
    pos_y: int,
    vid_w: int,
    vid_h: int,
    out_mp4: Path,
) -> Path:
    fc = (
        f"[0:v]fps={FPS},format=rgba[bg];"
        f"[1:v]fps={FPS},scale={vid_w}:{vid_h}:force_original_aspect_ratio=increase,"
        f"crop={vid_w}:{vid_h},setsar=1,format=rgba[vid];"
        f"[2:v]fps={FPS},format=gray[msk];"
        f"[vid][msk]alphamerge[vrnd];"
        f"[bg][vrnd]overlay={pos_x}:{pos_y}:shortest=1,format=yuv420p[vout];"
        f"[1:a]aresample=44100,aformat=channel_layouts=stereo,"
        f"afade=t=in:st=0:d=0.18,afade=t=out:st={max(0.1, duration_sec - 0.25):.3f}:d=0.25[aout]"
    )
    _run([
        "ffmpeg", "-y", "-v", "error",
        "-loop", "1", "-t", f"{duration_sec:.3f}", "-i", str(backdrop_png),
        "-ss", f"{ss_sec:.3f}", "-t", f"{duration_sec:.3f}", "-i", str(video_path),
        "-loop", "1", "-t", f"{duration_sec:.3f}", "-i", str(mask_png),
        "-filter_complex", fc,
        "-map", "[vout]", "-map", "[aout]",
        "-c:v", "libx264", "-preset", "fast", "-crf", "18", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k", "-ar", "44100", "-ac", "2",
        "-t", f"{duration_sec:.3f}",
        str(out_mp4),
    ])
    return out_mp4


def _build_omnichannel_segment(
    backdrop_png: Path,
    xhs_video: Path,
    bili_video: Path,
    sp_video: Path,
    mask_xhs: Path,
    mask_bili: Path,
    mask_sp: Path,
    duration_sec: float,
    out_mp4: Path,
) -> Path:
    fc = (
        f"[0:v]fps={FPS},format=rgba[bg];"
        f"[1:v]fps={FPS},scale=450:600:force_original_aspect_ratio=increase,crop=450:600,setsar=1,format=rgba[v1];"
        f"[4:v]fps={FPS},format=gray[m1];[v1][m1]alphamerge[r1];"
        f"[2:v]fps={FPS},scale=840:472:force_original_aspect_ratio=increase,crop=840:472,setsar=1,format=rgba[v2];"
        f"[5:v]fps={FPS},format=gray[m2];[v2][m2]alphamerge[r2];"
        f"[3:v]fps={FPS},scale=360:640:force_original_aspect_ratio=increase,crop=360:640,setsar=1,format=rgba[v3];"
        f"[6:v]fps={FPS},format=gray[m3];[v3][m3]alphamerge[r3];"
        f"[bg][r1]overlay=89:220:shortest=1[s1];"
        f"[s1][r2]overlay=585:284:shortest=1[s2];"
        f"[s2][r3]overlay=1471:200:shortest=1,format=yuv420p[vout];"
        f"[2:a]aresample=44100,aformat=channel_layouts=stereo,"
        f"afade=t=in:st=0:d=0.18,afade=t=out:st={max(0.1, duration_sec - 0.25):.3f}:d=0.25[aout]"
    )
    _run([
        "ffmpeg", "-y", "-v", "error",
        "-loop", "1", "-t", f"{duration_sec:.3f}", "-i", str(backdrop_png),
        "-ss", "12.000", "-t", f"{duration_sec:.3f}", "-i", str(xhs_video),
        "-ss", "0.000", "-t", f"{duration_sec:.3f}", "-i", str(bili_video),
        "-ss", "16.000", "-t", f"{duration_sec:.3f}", "-i", str(sp_video),
        "-loop", "1", "-t", f"{duration_sec:.3f}", "-i", str(mask_xhs),
        "-loop", "1", "-t", f"{duration_sec:.3f}", "-i", str(mask_bili),
        "-loop", "1", "-t", f"{duration_sec:.3f}", "-i", str(mask_sp),
        "-filter_complex", fc,
        "-map", "[vout]", "-map", "[aout]",
        "-c:v", "libx264", "-preset", "fast", "-crf", "18", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k", "-ar", "44100", "-ac", "2",
        "-t", f"{duration_sec:.3f}",
        str(out_mp4),
    ])
    return out_mp4


def _build_closing_segment(
    backdrop_png: Path,
    video_path: Path,
    mask_png: Path,
    bgm_path: Path,
    ss_sec: float,
    clip_dur: float,
    hold_dur: float,
    out_mp4: Path,
) -> Path:
    total_dur = clip_dur + hold_dur
    fc = (
        f"[0:v]fps={FPS},format=rgba[bg];"
        f"[1:v]fps={FPS},scale=472:840:force_original_aspect_ratio=increase,crop=472:840,setsar=1,"
        f"tpad=stop_mode=clone:stop_duration={hold_dur:.3f},format=rgba[vid];"
        f"[2:v]fps={FPS},format=gray[msk];"
        f"[vid][msk]alphamerge[vrnd];"
        f"[bg][vrnd]overlay=130:120:shortest=1,"
        f"fade=t=out:st={total_dur - 1.10:.3f}:d=1.05,format=yuv420p[vout];"
        f"[1:a]aresample=44100,aformat=channel_layouts=stereo,"
        f"afade=t=in:st=0:d=0.18,afade=t=out:st={max(0.1, clip_dur - 0.35):.3f}:d=0.35,"
        f"apad=whole_dur={total_dur:.3f}[voice_pad];"
        f"[3:a]atrim=start=4.0:duration={total_dur:.3f},asetpts=PTS-STARTPTS,"
        f"aresample=44100,aformat=channel_layouts=stereo,volume=0.72,"
        f"afade=t=in:st={max(0.0, clip_dur - 1.2):.3f}:d=1.40,"
        f"afade=t=out:st={total_dur - 1.50:.3f}:d=1.45[bgm_tail];"
        f"[voice_pad][bgm_tail]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.95[aout]"
    )
    _run([
        "ffmpeg", "-y", "-v", "error",
        "-loop", "1", "-t", f"{total_dur:.3f}", "-i", str(backdrop_png),
        "-ss", f"{ss_sec:.3f}", "-t", f"{clip_dur:.3f}", "-i", str(video_path),
        "-loop", "1", "-t", f"{total_dur:.3f}", "-i", str(mask_png),
        "-stream_loop", "-1", "-i", str(bgm_path),
        "-filter_complex", fc,
        "-map", "[vout]", "-map", "[aout]",
        "-c:v", "libx264", "-preset", "fast", "-crf", "18", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k", "-ar", "44100", "-ac", "2",
        "-t", f"{total_dur:.3f}",
        str(out_mp4),
    ])
    return out_mp4


def _concat_with_xfade(segments: list[tuple[Path, float]], output_mp4: Path) -> Path:
    input_args: list[str] = []
    for seg_path, _ in segments:
        input_args.extend(["-i", str(seg_path)])

    filters: list[str] = []
    v_prev = "[0:v]"
    a_prev = "[0:a]"
    cum = segments[0][1]
    for idx in range(1, len(segments)):
        offset = max(0.1, cum - XFADE)
        v_out = f"[v{idx}]"
        a_out = f"[a{idx}]"
        filters.append(
            f"{v_prev}[{idx}:v]xfade=transition=fade:duration={XFADE:.2f}:offset={offset:.3f}{v_out}"
        )
        filters.append(
            f"{a_prev}[{idx}:a]acrossfade=d={XFADE:.2f}:c1=tri:c2=tri{a_out}"
        )
        v_prev = v_out
        a_prev = a_out
        cum = offset + segments[idx][1]

    filter_script = output_mp4.with_name("_showcase_xfade.txt")
    filter_script.write_text(";\n".join(filters), encoding="utf-8")
    try:
        _run([
            "ffmpeg", "-y", "-v", "error",
            *input_args,
            "-filter_complex_script", str(filter_script),
            "-map", v_prev, "-map", a_prev,
            "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "192k", "-ar", "44100", "-ac", "2",
            "-movflags", "+faststart",
            str(output_mp4),
        ])
    finally:
        filter_script.unlink(missing_ok=True)
    return output_mp4


def build_award_showcase(
    ancient_dir: Path,
    xianla_dir: Path,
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

    work_dir = output_mp4.parent / "_work"
    work_dir.mkdir(parents=True, exist_ok=True)

    try:
        p1 = _render_opening_png(work_dir / "s1_opening.png", portrait, bg_night, edge_path)
        p2 = _render_act2_backdrop(work_dir / "s2_bg.png", edge_path)
        p3 = _render_act3_backdrop(work_dir / "s3_bg.png", broll_dir, edge_path)
        p4 = _render_act4_backdrop(work_dir / "s4_bg.png", edge_path)
        p5 = _render_act5_png(work_dir / "s5_arch.png", edge_path)
        p6 = _render_act6_backdrop(work_dir / "s6_closing_bg.png", bg_night, edge_path)

        m_phone = render_rounded_mask(506, 900, 24, work_dir / "m_phone.png")
        m_close = render_rounded_mask(472, 840, 24, work_dir / "m_close.png")
        m_xhs = render_rounded_mask(450, 600, 18, work_dir / "m_xhs.png")
        m_bili = render_rounded_mask(840, 472, 18, work_dir / "m_bili.png")
        m_sp = render_rounded_mask(360, 640, 18, work_dir / "m_sp.png")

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
        s5 = _build_static_motion_segment(p5, bgm_elegant, chime_wav, 11.50, 0.032, 8.0, work_dir / "05.mp4")
        s6 = _build_closing_segment(
            p6,
            ancient_dir / "media" / "douyin" / "douyin_final.mp4",
            m_close,
            bgm_elegant,
            ss_sec=33.50,
            clip_dur=7.10,
            hold_dur=3.95,
            out_mp4=work_dir / "06.mp4",
        )

        output_mp4.parent.mkdir(parents=True, exist_ok=True)
        _concat_with_xfade(
            [(s1, 5.50), (s2, 12.00), (s3, 8.60), (s4, 13.60), (s5, 11.50), (s6, 11.05)],
            output_mp4,
        )
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)
    return output_mp4


if __name__ == "__main__":
    out = build_award_showcase(
        ancient_dir=PROJECT_ROOT / "output" / "20261129_012431_ancient_city_night_cinematic",
        xianla_dir=PROJECT_ROOT / "output" / "20261129_012358_xianla_food_tour_cinematic",
        output_mp4=PROJECT_ROOT / "output" / "award_showcase" / "quyouli_award_showcase_60s.mp4",
    )
    print(f"SHOWCASE_READY: {out}")
