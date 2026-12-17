<!-- ppt-master-schema: spec-lock/v1 -->
# Execution Lock

## canvas
- viewBox: 0 0 1920 1080
- format: ppt169

## communication
- primary_language: zh-CN
- audience: 衢州文旅 AIIP 大赛决赛评委（现场投屏 + 赛后翻阅）
- objective: 让评委记住衢有礼这个人，并接受本地低成本、Skill/MCP 可挂载、实时对话三条口径
- core_message: 衢有礼是一个能本地跑、能被任何 Agent 平台调用、能实时对话的衢州文旅数字人 IP
- consumption_mode: presentation

## mode
- mode: custom
- mode_references: narrative, showcase
- mode_behavior: 封面与形象页用 showcase 的视觉主导一句定调；第 02 页用 narrative 的张力把评委带入三个卡点；第 03 页后逐点揭示，每页只回答一个问题；第 10 页回到 showcase 收束定调。标题写短句或断言。

## visual_style
- visual_style: custom
- visual_style_references: photo-editorial, editorial
- visual_style_behavior: 形象主导页（01/03/09）用整幅或大块图像压版面、文字走窄栏与角标；信息页（02/04/05/06/07/08/10）用栏线、踢脚字与编号建立层级，标题宋体衬线、正文黑体无衬线，靠细规则与留白分隔，不堆圆角卡片。深色页青瓷黛铺底、朱砂红点睛；亮色页宣纸暖白铺底、青瓷黛做文字。不加投影与发光。

## colors
- background: #F7F3EA
- secondary_bg: #1C3D3A
- primary: #1C3D3A
- accent: #B83B2A
- secondary_accent: #C99A4E
- body_text: #2A2A26
- secondary_text: #6B6A62
- divider: #D8D2C4
- dark_body_text: #F7F3EA
- dark_secondary_text: #A9BDB8

## typography
- font_family: Microsoft YaHei, Arial
- title_family: SimSun, Cambria
- body_family: Microsoft YaHei, Arial
- data_family: Cambria, SimSun
- body: 32
- title: 60
- cover_title: 120
- subtitle: 40
- annotation: 24
- footnote: 18
- data: 72
- eyebrow: 24
- lead: 28
- body_compact: 36
- metric: 48
- metric_large: 64

## icons
- library: tabler-outline
- stroke_width: 2
- inventory: tabler-outline/palette, tabler-outline/coin-yuan, tabler-outline/clock-24, tabler-outline/package, tabler-outline/plug-connected, tabler-outline/shield-check, tabler-outline/hours-24, tabler-outline/message-chatbot, tabler-outline/video, tabler-outline/server, tabler-outline/device-desktop, tabler-outline/broadcast, tabler-outline/hand-stop, tabler-outline/brush, tabler-outline/sparkles

## page_rhythm
- P01: anchor
- P02: dense
- P03: breathing
- P04: dense
- P05: dense
- P06: dense
- P07: dense
- P08: dense
- P09: breathing

## pptx_structure
- mode: flat

## images
- hero-portrait: images/IP主形象_衢有礼_写实版.png | source=user | crop=adaptive
- portrait-3d: images/IP主形象_衢有礼_3D版.png | source=user | crop=adaptive
- xhs-carousel: images/小红书5图种草套图_全览拼图.png | source=user | crop=adaptive
- live-slices: images/AI直播切片_4条高光封面总览.png | source=user | crop=adaptive

## page_visualizations
- P05: table/comparison_matrix

## forbidden
- `mask`, `<style>`, `class`, external CSS, `<foreignObject>`, `textPath`, `@font-face`, `<animate*>`, `<set>`, `<script>` / event attributes, `<iframe>`
- HTML named entities in text; write typography as raw Unicode and escape XML reserved characters
- 不要用投影和发光 (user)
- 不写未经核实的数字：单条成本 ≈¥0.01 仅指云端 TTS（约 100 字 × ¥0.10/千字）；3–6 分钟为文档最好成绩；FlowAct-R1 不是 24h 连续直播 (user)
