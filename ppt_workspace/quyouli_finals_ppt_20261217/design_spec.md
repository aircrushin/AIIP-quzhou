<!-- ppt-master-schema: design-spec/v1 -->
# 衢有礼决赛路演 - Design Spec

## I. Project Information

| Item | Value |
| --- | --- |
| Project Name | quyouli_finals_ppt_20261217 |
| Canvas Format | ppt169 (16:9, 1920×1080) |
| Page Count | 9 |
| Primary Language | zh-CN |
| Target Audience | 衢州文旅 AIIP 大赛决赛评委（3–5 人，现场投屏），以及赛后翻阅的项目评审 |
| Communication Intent | 先让评委记住「衢有礼」这个人，再让她便宜、可挂载、24 小时在线的能力依次落地：说服（形象）→ 相信（成本）→ 认可（可调用性）→ 期待（实时互动） |
| Desired Audience Outcome | 评委能说出衢有礼的形象识别点与四个能力锚点，并在答辩追问时接受本地低成本、Skill/MCP 可挂载、实时对话三条口径 |
| Core Message / Ask / Action | 「衢有礼」是一个能本地跑、能被任何 Agent 平台调用、能实时对话的衢州文旅数字人 IP——不是一次性作品，而是一座城可以长期挂载的 IP 资产 |
| Delivery Context | 5 分钟现场路演，主讲人手持遥控翻页；赛后单独发送给评委翻阅 |
| Artifact Afterlife | 评审存档 + 答辩补充材料，后续可复用为招商/政务汇报底稿 |
| Reading Mode | presentation |
| Content Strategy | balanced（贴近大纲，不扩写新事实；技术口径按大纲中的「现场口径」如实表述） |
| Design Style | 深色 + 亮色交替：封面/形象页/直播页走青瓷黛深色舞台；问题页/成本页/收尾页走宣纸暖白亮色；朱砂红只做点睛 |
| AI Image Acquisition Path | not applicable（全部使用仓库内已有形象图与成品拼图，不生成新图） |
| Generation Mode | continuous |
| Spec Refinement | disabled |
| Speaker Notes | enabled — 用户确认「每页带讲稿」，5 分钟总控 |
| Custom Animations | enabled — 默认开启，仅用淡入/推进，不做逐对象动画 |
| Narration Audio | disabled — 默认关闭，现场真人讲述 |
| Created Date | 2026-12-17 |

## II. Canvas Specification

| Property | Value |
| --- | --- |
| Format | ppt169 |
| Dimensions | 1920 × 1080 |
| viewBox | `0 0 1920 1080` |
| Margins | 96 px 四边安全边距 |
| Content Area | x 96–1824，y 96–984 |

## III. Visual Theme

### Theme Style

- **Mode**: custom
- **Mode References**: narrative, showcase
- **Mode Behavior**: 封面与形象页用 showcase 的「视觉主导、一句定调」打开；第 02 页用 narrative 的张力（三个卡点）把评委带入问题；第 03 页后转入 showcase 的逐点揭示节奏，每页只回答一个问题（她是谁 / 她多快 / 她多便宜 / 她怎么被调用 / 她何时在线）；第 10 页回到 showcase 的收束定调。标题写成短句或一个断言，不写「关于××的说明」。
- **Visual style**: custom
- **Visual Style References**: photo-editorial, editorial
- **Visual Style Behavior**: 形象主导页（01/03/08）用 photo-editorial 的整幅或大块图像压住版面，文字走窄栏与角标；信息页（02/04/05/06/07/09）用 editorial 的栏线与踢脚字（kicker）建立层级，标题用宋体衬线、正文用黑体无衬线，靠栏线、编号和细规则分隔内容，不堆圆角卡片。深色页用青瓷黛铺底，朱砂红只用于强调词、编号和关键数字；亮色页用宣纸暖白铺底，青瓷黛做文字与深色块。整套不加投影与发光，用色块和留白区分层级。

### Color Scheme

| Role | HEX | Purpose |
| --- | --- | --- |
| Background | `#F7F3EA` | 亮色页铺底（宣纸暖白） |
| Secondary background | `#1C3D3A` | 深色页铺底（南孔青瓷黛） |
| Primary | `#1C3D3A` | 亮色页上的主文字与深色块 |
| Accent | `#B83B2A` | 强调词、编号、关键数字（有礼朱砂红） |
| Secondary accent | `#C99A4E` | 深色页上的辅助强调与细规则（烂柯流金） |
| Body text | `#2A2A26` | 亮色页正文 |
| Secondary text | `#6B6A62` | 注释、页脚、来源行 |
| Divider | `#D8D2C4` | 亮色页细规则与栏线 |
| Dark body text | `#F7F3EA` | 深色页正文 |
| Dark secondary text | `#A9BDB8` | 深色页注释、页脚 |

## IV. Typography System

### Font Plan

| Role | Character (Reference) | Primary | English if non-English | Fallback tail |
| --- | --- | --- | --- | --- |
| Title | 宋韵衬线、笔画有骨 | `SimSun` | `Cambria` | 无 |
| Body | 现代无衬线、清晰 | `Microsoft YaHei` | `Arial` | 无 |
| Data | 等宽数字感，用于成本与时长数字 | `Cambria` | `SimSun` | 无 |

- **Title stack**: `SimSun, Cambria`
- **Body stack**: `Microsoft YaHei, Arial`
- **Data stack**: `Cambria, SimSun`
- **Data rationale**: 成本数字（≈¥0.01 / ¥5,000–15,000）与时长（3–6 分钟 / 20 秒）需要用有旧式数字的衬线体做对比，避免数字与中文正文同粗细、同气质。

### Font Size Hierarchy

| Purpose | Anchor Size (px) |
| --- | ---: |
| Body | 32 |
| Title | 60 |
| Cover title | 120 |
| Subtitle | 40 |
| Annotation | 24 |
| Footnote | 18 |
| Data | 72 |
| Eyebrow | 24 |
| Lead | 28 |
| Body compact | 36 |
| Metric | 48 |
| Metric large | 64 |

## V. Layout Principles

### Deck-wide Direction

- **Hierarchy direction**: 每页一个断言 + 一个主视觉或一个主数字；断言在左上方或上方，证据紧随其后。
- **Composition tendency**: 深色页以大块图像压版面、文字走窄栏；亮色页用左标题栏 + 右证据栏，栏线对齐，不用卡片网格。
- **Cross-page continuity**: 小礼的写实形象在 01、03、09 三次出现，分别承担「她是谁」「她长什么样」「她怎么说话」；朱砂红编号 01–10 贯穿全篇。
- **Spacing posture**: 深色页更疏（breathing），信息页更密（dense），整体保持 96 px 外边距。
- **Spacing anchors**: 页边距 96 px，块间距 40 px，栏间距 48 px，圆角 0（不采用圆角卡片），正文行距 1.5 倍。

## VI. Icon Usage Specification

- **Primary bundled library**: tabler-outline
- **Stroke Width**: 2

| Icon Path | Suitable Scenarios |
| --- | --- |
| `tabler-outline/palette` | 形象页：配色与设计细节 |
| `tabler-outline/coin-yuan` | 成本页：单条视频成本 |
| `tabler-outline/clock-24` | 成本页 / 直播页：时长与 24 小时 |
| `tabler-outline/package` | Skill + MCP 页：技能包 |
| `tabler-outline/plug-connected` | Skill + MCP 页：可调用连接 |
| `tabler-outline/shield-check` | Skill + MCP 页：四条合规红线 |
| `tabler-outline/hours-24` | 直播页：24 小时在线 |
| `tabler-outline/message-chatbot` | 帝王蟹页：@衢有礼 |
| `tabler-outline/video` | 直播页实录视频占位 / 切片页：视频与直播 |
| `tabler-outline/server` | 成本页：本地推理 |
| `tabler-outline/device-desktop` | 帝王蟹页：网页工作台 |
| `tabler-outline/broadcast` | 直播页：推流与广播 |
| `tabler-outline/hand-stop` | Skill + MCP 页：渲染需人工确认 |
| `tabler-outline/brush` | 形象页：形象设计 |
| `tabler-outline/sparkles` | 收尾页：AI 辅助生成标识 |

## VII. Visualization Reference List

| Page | Family | Template | Usage |
| --- | --- | --- | --- |
| P05 | table | `table/comparison_matrix` | 传统外拍 vs 衢有礼工坊在单条成本、交付周期、改版耗时三项上的对照 |

## VIII. Image Resource List

| Filename | Dimensions | Ratio | Purpose | Type | Image pattern | Crop Policy | Acquire Via | Status | Reference | text_policy | page_role |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| IP主形象_衢有礼_写实版.png | 1760×2368 | 0.74 | 封面与形象页主图：青瓷黛宋韵轻衫、黑白子玉簪、作揖礼 | Bitmap | #P1-03 边缘出血 | adaptive | user | Existing | 写实母版；正面半身，发簪与袖口暗纹需完整可见，不裁到面部 | native | hero_page |
| IP主形象_衢有礼_3D版.png | 1760×2368 | 0.74 | 形象页小图：同一人物的 3D 次时代版本，体现可衍生 | Bitmap | #P3-01 对图 | adaptive | user | Existing | 3D 国风虚拟人版本，与写实版并置对照 | native | local |
| 小红书5图种草套图_全览拼图.png | 2150×756 | 2.84 | 第 04 页证据：一次产出 5 张 3:4 种草套图 | Bitmap | #P1-04 图像带 | adaptive | user | Existing | 五张 3:4 套图横向拼图，含封面/动线/机位/美食/清单，用于证明六端产出能力 | native | local |
| AI直播切片_4条高光封面总览.png | 1612×876 | 1.84 | 第 04 页证据：直播回放自动切出 4 条 9:16 高光切片 | Bitmap | #P3-04 小多图 | adaptive | user | Existing | 4 条 9:16 切片封面横向总览，带品牌标题条与硬字幕，用于证明长视频复用能力 | native | local |

## IX. Content Outline

### Part 1: 开场与问题（P01–P02）

#### Slide 01 - 一揖有礼，她把衢州讲给天下

- **Audience move**: 不认识衢有礼 → 记住她的脸、她的作揖礼和「衢州」三个字
- **Relationships**: none
- **Cover impact**: 以她本人为钩子——一整张写实主图出血到右边缘，左侧留白放标题；不使用任何技术名词
- **Title**: 一揖有礼，她把衢州讲给天下
- **Core message**: 衢州有了一个能代表这座城市开口说话的人
- **Content**: 副题「南孔圣地 · 衢州有礼」；下款「AI 文旅数字人 IP 决赛路演」；右下角小字「衢有礼 QuYouli」

#### Slide 02 - 三个卡点，一个切口

- **Audience move**: 觉得文旅宣发是「大家都有的需求」→ 看见具体卡点：贵、慢、夜里没人
- **Relationships**: order（三个卡点并列）→ link（都指向同一个切口：一个能出内容、也能在线的人）
- **Title**: 三个卡点，一个切口
- **Core message**: 传统外拍一条 ¥5,000–15,000、六端全案 3–5 天、夜间和淡季直播空档，三件事其实是同一件事：缺一个能同时扛内容与直播的人
- **Content**: 卡点一「贵」：传统文旅外拍单条 ¥5,000–15,000；卡点二「慢」：六平台全案 3–5 天跨团队协作；卡点三「空」：夜间与淡季直播没人值守。切口：「所以我们需要的不只是一条视频，而是一个能出内容、也能在线的人。」

#### Slide 03 - 她是谁：一个能被认出的衢州人

- **Audience move**: 只看到一张图 → 能说出她的三个识别点和一个人格
- **Relationships**: membership（四个视觉基因同属一个形象）· contrast（与南孔爷爷 / 快乐小鹿的矩阵分工）
- **Composition**: 左半幅写实主图满高出血，右侧窄栏自上而下：人格定位 → 配色三色 → 四个标志细节 → 矩阵互补一行
- **Title**: 她是谁：一个能被认出的衢州人
- **Core message**: 温润礼仪感 + 鲜辣烟火气；她是「衢有礼」，不是通用数字人
- **Content**: 24 岁新中式青年女性，衢州文旅 AI 数字人首席礼遇官。配色：南孔青瓷黛 #1C3D3A / 有礼朱砂红 #B83B2A / 烂柯流金 #C99A4E。四个标志：青瓷黛宋韵轻衫，袖口水亭门云纹；发间黑白子玉簪，呼应烂柯山；腰间胡柚香囊；开场与收尾行作揖礼。矩阵：南孔爷爷厚重儒风、快乐小鹿萌趣吉祥、衢有礼温润烟火。

#### Slide 04 - 形象不止一张图：四动作 × 六端

- **Audience move**: 以为是一个静态 IP 形象 → 看见她能做四个动作、一次产六端
- **Relationships**: parent（一个形象 → 四个动作 → 六端产出）
- **Title**: 形象不止一张图：四动作 × 六端
- **Core message**: 同一张母版锚定四个无缝动作，按字幕语义自动编排；一次策划产出抖音、小红书、视频号、B 站、公众号、微博六端
- **Content**: 动作：作揖迎客 / 摊掌讲解 / 侧身引荐 / 自然待机。证据：小红书 5 图 3:4 套图横向拼图；直播切片 4 条 9:16 高光封面。3D 版小图作为可衍生的注脚。

### Part 2: 能力锚点（P05–P08）

#### Slide 05 - 本地跑，成本几乎为零

- **Audience move**: 怀疑「AI 便宜」是营销话术 → 接受三条实测口径，并知道边界
- **Relationships**: contrast（传统外拍 vs 衢有礼工坊，三项并列）
- **Title**: 本地跑，成本几乎为零
- **Core message**: 单条 30 秒视频 API 成本 ≈¥0.01（仅云端 TTS）、六端全案 3–6 分钟、改配乐换实景约 20 秒；跑在已有 RTX 4060 Ti 与本机 Mac 上
- **Content**: 对照表三行：单条视频制作成本 ¥5,000–15,000 → ≈¥0.01（仅 TTS），降本 99.9%+；六平台全案 3–5 天 → 3–6 分钟；改配乐换实景 → recompose 约 20 秒。注脚：「单条 30 秒、约 100 字口播；MiniMax speech-2.8-hd 官方价约 ¥0.10 / 千字；口型、配乐与合成本地完成，不计 API；硬件折旧与电费未计入；也可切 edge_tts 或系统语音，口播 API 为 ¥0。」
- **Visualization**: table/comparison_matrix
- **Native-ready**: cost-compare-table=yes

#### Slide 06 - Skill 挂载，MCP 调用

- **Audience move**: 认为她是个人作品 → 理解她能作为 Skill 被任何团队挂载，并能经 MCP 在本机工坊真出片
- **Relationships**: parent（技能包 → 人格参考 / 在地知识 / 动作实景 / 平台规格）· order（出题 → 分镜 → 确认 → 渲染 → 回看）· link（帝王蟹 ↔ MCP ↔ 本机工坊共用渲染队列）
- **Title**: Skill 挂载，MCP 调用
- **Core message**: 一个零外部依赖的 Skill 包挂载即继承她的口吻与四条红线；7 个 MCP 工具把帝王蟹的对话直接接到本机工坊，渲染必须人工确认
- **Content**: 左：skills/quyouli-ip 结构（SKILL.md + persona / quzhou-guide / actions-and-scenes / platforms + studio_bridge 脚本）；三种导入（私有 Skill Hub 上传 zip、帝王蟹对话导入文件夹、OpenClaw 挂载到 ~/.openclaw/skills）。右：流水线五步（@衢有礼 出题 → studio_storyboard 排分镜 → 人工确认 → studio_render（confirmed:true）→ studio_job 回看）；7 个工具 overview / plan_copy / storyboard / render / job / campaigns / campaign；须与工坊同机运行。底部亮色带：四条合规红线（惠民政策须附官方公告；鲜辣美食须标辣度与解辣搭子；史实与传说分清；保留「AI 数字人辅助生成」标识）+ 渲染必须确认。

#### Slide 07 - 帝王蟹里 @衢有礼，30 秒接单

- **Audience move**: 觉得需要写代码才能用 → 看见在飞书 / 钉钉群里一句话就能接单
- **Relationships**: contrast（三个演示脚本各打一个卖点：接单 / 商户授权 / 合规纠偏）
- **Title**: 帝王蟹里 @衢有礼，30 秒接单
- **Core message**: 评委现场出题，小礼当场给出可执行的分镜、合规提示和工坊预览
- **Content**: 演示一（接单）：@衢有礼 降温了，帮柯城拍一条 30 秒抖音推水亭门夜游配烤饼和鸭头 → 输出作揖开场 + 动作 ID + 微辣提示 + 工坊链接。演示二（授权）：常山胡柚合作社挂载 Skill 写小红书种草 → 商户零提示词继承正版口吻。演示三（纠偏）：全免费口播 → 自动改写为「以衢州文旅官方最新公告为准」。

#### Slide 08 - 24 小时在线：她听得见，也答得上

- **Audience move**: 把数字人当成录播视频 → 知道她是实时会话，能听、能答、口型实时驱动
- **Relationships**: none
- **Title**: 24 小时在线：她听得见，也答得上
- **Core message**: 火山 FlowAct-R1 实时数字人：RTC 音频驱动，每一句口型实时生成；LiveTalking 提供 24h 常驻直播间方案
- **Content**: 主断言「她听得见你，回答你，每一句口型都实时驱动」。能力：麦克风实时对话 / 10 组动作提示（招手、比心、比耶、聆听呼吸等）/ 水亭门、孔氏南宗家庙、烂柯山、江郎山、龙游石窟、三头一掌 六个常驻话题。注脚：「FlowAct-R1 为实时对话会话；24h 常驻直播间方案来自 LiveTalking，尚未做连续 24 小时验收。」中部留 16:9 实录视频占位框（主讲人自行录制后插入），右缘为写实形象。

### Part 3: 收束（P09）

#### Slide 09 - 从一条视频，到一座城的 IP

- **Audience move**: 看完能力 → 知道怎么落地，并记住她是谁
- **Closing impact**: 三层挂载路径收束 + 一句她自己的话「南孔圣地，衢州有礼，我在衢州等你来」
- **Relationships**: order（文旅局 → 六县市区 → 商户，三层授权路径）
- **Title**: 从一条视频，到一座城的 IP
- **Core message**: 文旅局统一人设，六县市区挂载技能包，商户零算力召唤正版衢有礼——IP 从作品变成城市资产
- **Content**: 文旅局：维护人设、红线与形象母版；六县市区：各自挂载 Skill，产出本地选题；商户：在帝王蟹里 @衢有礼，零提示词写种草。收尾：「南孔圣地，衢州有礼，我在衢州等你来。」小字：AI 数字人辅助生成。

## X. Speaker Notes Requirements

- **Generation**: enabled
- **Filename**: 与 `svg_output/` 下每页 SVG 同名，拆分后写入 `notes/`
- **Content**: 第一人称讲稿，口语、短句，每页 40–80 字；技术口径严格按 §IX 与 `docs/finals/quyouli_ppt_outline.md` 的「现场口径」，不新增未经核实的数字
- **Total duration**: 5 分钟
- **Notes style**: conversational
- **Presentation purpose**: 现场说服评委记住她、相信她便宜好用、认可她可被调用、期待她 24 小时在线
