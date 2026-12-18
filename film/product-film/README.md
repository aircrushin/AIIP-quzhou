# 《衢有礼内容工坊》30 秒产品展示片

1920×1080 · 30 fps · 30.0 秒 · H.264 + AAC · 旁白（edge_tts）+ 国风配乐（`assets/audio/guofeng_elegant.wav`）侧链闪避。

## 分镜

| 时间 | 段落 | 画面来源 |
| --- | --- | --- |
| 0.0–3.4s | 片头：一个能被认出的衢州人 | `assets/avatar/actions/action_zuoyi_25fps.mp4` 静帧 |
| 3.4–9.4s | 01 本地跑，成本几乎为零 | `action_explain_25fps.mp4` 静帧 + 成本对照表 |
| 9.4–18.2s | 02 一个 Skill 包，在帝王蟹里就能调用她 | 真实 `studio_storyboard` MCP 调用返回的分镜 |
| 18.2–27.4s | 03 24h 实时互动直播：她听得见，也答得上 | **真实录屏**：火山 FlowAct-R1 实时会话 |
| 27.4–30.0s | 收尾：南孔圣地，衢有礼 | — |

## 真实素材口径

- **02 段**的镜数与动作 ID 来自对本机 MCP 的真实 `tools/call studio_storyboard` 调用，结果存在 `work/storyboard.json`；界面是按帝王蟹对话形态做的示意排版，不是帝王蟹客户端截图。
- **03 段**的竖屏画面是对工坊「实时互动」页的真实录屏（`record.mjs` 通过 Chrome CDP screencast 录制），录制时现场建立了火山实时数字人会话，画面中的口型由 RTC 音频驱动。**不是 24 小时连续运行验收**——「24h」指 LiveTalking 提供的常驻直播间方案与无人值守能力。
- 「¥0」指 API 边际成本，不含硬件折旧与电费；「3–6 分钟」为项目文档记载的端到端最好成绩。

## 重建

```bash
# 1. 工坊需在本机运行（实时录屏要用）
.venv/bin/quzhou-ip studio --host 127.0.0.1 --port 8765

# 2. 录制真实直播会话（会消耗火山实时会话额度），输出 work/rec/volc/
node film/product-film/record.mjs film/product-film/work/rec volc

# 3. 抽静帧、取头像、调一次真实 MCP 分镜（工坊未开时加 --skip-storyboard）
.venv/bin/python film/product-film/prep.py

# 4. 渲染帧序列 + 混音 + 合成
.venv/bin/python film/product-film/render.py --frames film/product-film/work/frames
.venv/bin/python film/product-film/build_audio.py
ffmpeg -framerate 30 -i film/product-film/work/frames/%05d.png -i film/product-film/work/mix.wav \
  -c:v libx264 -preset slow -crf 18 -pix_fmt yuv420p -movflags +faststart \
  -c:a aac -b:a 192k -shortest film/product-film/out/quyouli-product-30s.mp4
```

`render.py` 只依赖 Pillow（项目 venv 已有），字体使用 macOS 自带 Songti SC / Hiragino Sans GB / Didot。
