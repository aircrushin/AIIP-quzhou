# 南孔圣地·衢州有礼 —— AI 数字人 IP「衢有礼」全平台营销内容工坊

本项目面向衢州文旅日常宣发与热点响应场景，打造可落地、低运维、**优先复用成熟开源项目**的 AI 数字人 IP 与全平台营销内容生产线。输入一句话热点简报或内置全域六县市区文旅选题，即可在 **3–6 分钟**内一键产出 **抖音（9:16）/ 小红书（3:4 视频 + 5 图种草套图）/ 微信视频号（9:16）/ B站（16:9）/ 微信公众号深度攻略 / 微博** 六端差异化文案、多规格封面、自然配音字幕、多动作真人口型成片与自动发布清单，并内置 **AI 直播切片工坊**、**本地 Web 交互式运营工坊（`quzhou-ip studio`）** 与 **60 秒 / 完整版参赛路演宣传片管线**。

## 1. 数字人 IP 与核心能力亮点

- **文化人格「衢有礼」（QuYouli）**：与「南孔爷爷」「快乐小鹿」形成矩阵互补，24 岁新中式青年数字推荐官形象——青瓷黛宋韵汉服 + 烂柯山围棋子玉簪 + 开场/收尾标志性「作揖礼」（`config/ip_persona.yaml`）。
- **同图首尾帧 4 动作无缝动作库**：基于同一张写实母版锚定 `action_zuoyi`（作揖迎客）、`action_explain`（摊掌讲解）、`action_recommend`（侧身引荐）与 `action_idle`（自然待机），由 `action_choreographer.py` 按字幕语义自动编排节拍，消除站桩僵硬感。
- **双引擎分级数字人驱动（本地零成本 + 商业旗舰）**：默认调用本地 RTX 4060 Ti 8GB + **MuseTalk 1.5** 实时推理口型，面向日常热点快反实现单条视频边际 API 费用 **¥0**；针对重点文旅主推宣传片，可无缝切换商业端到端数字人引擎（如即梦 `Dreamina Avatar 1.5`），通过音频指纹毫秒对轨、无水印裁切与既有 AI 导演编排无损接入同一套 6 端合成管线；并内置 `recompose` 零额度重混剪模式（20 秒内更新配乐、全幅实景与动态景别）。
- **AI 导演引擎 + 24 组实景 B-Roll**：`director.py` 解析逐句 SRT 关键词自动切入 24 组 CC BY-SA 4.0 / CC BY 3.0 / CC0 衢州实景照片（覆盖柯城、衢江、龙游、江山、常山、开化六县市区，含水亭门夜景、孔氏南宗家庙、礼贤门、衢州钟楼、周宣灵王庙、衢州博物馆、衢江暮色、烂柯山围棋、江郎山、清漾村、廿八都、龙游石窟、龙游民居苑、三门源古村、龙洲塔、常山傥溪古桥、开化钱江源、三头一掌、炭炉烤饼、常山双柚汁等，溯源见 `assets/broll/CREDITS.md`），采用《一揖入衢州》的片头题字、全幅实景和竖排地名朱印，小礼与实景交替出镜，同一场景只在首次出场题名。
- **零成本国风声学设计**：`audio_designer.py` 本地合成五声古筝宋韵配乐（`guofeng_elegant.wav` / `guofeng_upbeat.wav`，按美食/夜游题材自动匹配）与实景入画玉磬轻音（`sfx_broll_chime.wav`），混音链路内置 `-16 LUFS` 广电响度归一化与 FFmpeg `sidechaincompress` 人声侧链闪避。
- **小红书 3:4 五图种草套图引擎（零额度本地合成）**：`engines/xhs_carousel.py` 按主题自动匹配并错开本地授权实景图与衢有礼形象，一次产出 5 张 `1080×1440` 3:4 种草套图（P1 实景种草封面 → P2 必逛动线手账 → P3 出片机位攻略 → P4 鲜辣美食与辣度指南 → P5 行前合规收藏清单），支持工坊审片室画廊预览、零额度一键重绘与 ZIP 一键发帖包导出。
- **全域六县市区 8 条旅游攻略矩阵**：内置知识库（`knowledge/quzhou_knowledge.yaml`）与离线模板引擎（`campaign_templates.py`）覆盖 **柯城、衢江、龙游、江山、常山、开化** 全域 6 县市区共 8 大主题攻略（含分时段行程表、高铁/自驾交通、预算节奏、辣度提示与「全球免费游衢州」合规口径），可零依赖一键生成公众号深度图文、小红书结构化攻略与短视频口播稿。
- **AI 直播切片工坊**：`live_slicer.py` 面向文旅带逛直播回放与长视频，支持导入演示样片/历史成片或上传本地视频，支持解析用户提供、旁路或视频内嵌的 SRT 字幕并按文旅钩子/地标美食/互动问答多维打分推荐高光时段（无字幕视频自动降级为静音停顿分段），一键批量切出 **9:16 竖屏 / 保持原画幅** 带顶部青瓷黛品牌标题条的成片、封面与含 AIGC 标识的发布文案；如需烧录硬字幕并导出切片 SRT，原视频不含旁路或内嵌字幕时需先提供字幕。默认完全离线；在设置中配置 OpenRouter 密钥后，可切换到「AI 复评」，由 `live_highlight_ai.py` 让大模型（默认 `z-ai/glm-5.3-flash`，约 $0.07/百万输入、$0.24/百万输出 token）逐条复评候选窗口并改写标题、分类与理由，最终分按模型分 65% + 规则分 35% 融合，密钥无效、超时或限流时自动回退本地规则。
- **交互式 Web 运营工坊（`quzhou-ip studio`）**：原生 Python `ThreadingHTTPServer` + React/TypeScript 前端（`web/`），提供「与小礼创作 / 单片精剪 / AI 直播切片 / 我的作品 / IP 资产」五大模块，支持对话起稿、8 张覆盖全域六县市区的实景选题卡片、**多轨时间轴点击定位**、小红书五图画廊预览及一键发帖包下载。

## 2. 成熟项目复用与降本增效实测

| 维度 | 传统文旅外拍宣发 | 「衢有礼」AI 内容工坊 | 提升效果 |
| --- | --- | --- | --- |
| 单条视频制作成本 | ¥5,000 – ¥15,000 | 日常本地快反 **¥0** / 旗舰商业 Avatar **数元级** | **降本 99%+** |
| 6 平台全案交付周期 | 3 – 5 天跨团队协作 | **3 – 6 分钟**端到端自动生成 | **提效 30×+** |
| 改配乐 / 换实景迭代 | 重新剪辑渲染耗时长 | `quzhou-ip recompose` **~20 秒 / 0 额度** | 极速复用迭代 |
| 成熟开源生态复用 | 从零开发维护成本高 | `MuseTalk 1.5` + `Duix-Avatar` + `LiveTalking` + `social-auto-upload` | 稳定可控可商用 |

## 3. 快速开始

### 对话出片：先和小礼聊，再确认拍摄稿

在 Mac 上双击 `启动衢有礼.command`，打开[本机对话出片](http://127.0.0.1:8765/#chat)。旧进程需先重启。试试「带我夜游水亭门，再吃一只烤饼」，接着说「第二镜改成：巷口灯亮了，小礼在这儿等你。」检查台词、实景和动作，点「确认生成有声预览」，完成后在「作品审阅」下载视频。

- **本地编排**默认不调用模型，支持关键词起稿、指定镜头改写和「逐字：」导入。
- **自由改稿**：点「检测本机 CLI」，选 Claude Code 或 Codex。问答只取所选模型最近 5 轮；当前拍摄稿即使来自其他模型也默认附带，两项可分别取消。按 Enter 或点击发送直接调用所选 CLI，可能消耗账号额度。回复随 CLI 输出逐步显示，完整校验后才更新拍摄稿。改稿与生成视频分开确认，不接管已有聊天，不自动发布。两套 CLI 已检测到登录，真实在线改稿尚未验收。
- **本机渲染**默认使用 Mac 中文语音和已有动作，不同步口型；可选 Wav2Lip 仅供内部非商业评估。每次按确认稿生成单平台新批次，多平台营销包仍走「策划出片」。
- 对话仅限直接访问本机工坊；已生成的批次仍受原隧道分享规则影响。详见[平台调研、接入边界、样片与复验步骤](docs/chat-studio/README.md)。

### macOS 原生桌面端（推荐）

运行一次构建脚本即可在项目根目录生成可双击运行的原生 macOS 应用 `衢有礼内容工坊.app`（Swift + WKWebView，支持拖入「应用程序」或固定到程序坞）：

```bash
./scripts/build_macos_app.sh
```

桌面端会自动拉起并托管本机 `quzhou-ip studio` 后端、补全 Homebrew / `~/.local/bin` / nvm PATH（支持 Claude Code、Codex 与 FFmpeg），并在退出时自动回收后端进程；菜单栏提供打开项目目录、打开 `output/` 成片目录、刷新/缩放、重启后端与查看后端日志。

### macOS 终端脚本启动

也可在项目根目录双击 `启动衢有礼.command`。它在需要时创建虚拟环境、安装项目依赖、构建网页，然后打开 http://127.0.0.1:8765 。保留终端窗口，按 Control+C 停止。首次安装需要联网，需预装 Google Chrome（放在「应用程序」）、FFmpeg、uv 或 Python 3.10+、Node.js 22.12+ 和 pnpm。

- **Mac 默认本地生成**：在「策划出片」直接点「生成本地口型视频」。使用内置模板、系统中文语音 Tingting 和 Wav2Lip GAN 调优版（原版梅尔频谱，25 fps 下口型晚 2 帧 / 80 ms），无需 API Key。可在「本机视频引擎」改选「快速预览（不同步口型）」，或取消本地生成以使用云端。默认将中文字幕直接合入画面，不依赖播放器或 libass。
- **本机口型环境**：需要 Swift 编译器、macOS Vision 与已安装 `onnxruntime`、`opencv-python`、`numpy`、`scipy`、`librosa`、`soundfile` 的 Python。默认使用创建工坊虚拟环境的基础 Python，可在 `config/runtime.yaml` 的 `avatar.wav2lip.python_exe` 指定解释器。新机器需先运行 `python3 -IB workers/wav2lip/weights.py wav2lip_gan_96` 下载并校验模型，生成时不自动下载。仅供内部评估，公开使用前请核实 [Wav2Lip 授权](https://github.com/Rudrabha/Wav2Lip#license-and-citation) 和配音授权。
- **云端模式**：在「API 设置 → 文案服务」搜索服务商，核对接收地址后填写该平台的 API Key，选择或手填支持 JSON 输出的对话模型 ID。可直连 OpenAI、Anthropic、Gemini、DeepSeek、通义千问、Kimi、智谱等，也可使用 OpenRouter。切换服务商会清空文案密钥与模型。配音和视频单独配置，按服务商计费。
- **模型目录**：工坊从 [models.dev](https://models.dev/api.json) 获取公开元数据，不向目录发送密钥或文案。按需每小时更新，也可手动刷新（30 秒内合并请求）。不可用时保留进程内缓存，首次加载失败则使用 [服务商配置](config/copy_providers.yaml)。目录条目不保证当前账号可用。配置文件可补充 HTTPS 接口地址，默认使用 OpenAI Chat Completions；Anthropic Messages 使用 `protocol: anthropic`。修改配置后重启工坊，勿在文件中填写密钥。
- **命令行**：在 Mac 上运行以下命令生成单条抖音样片，成片在 `output/<批次>/media/douyin/douyin_final.mp4`。

```bash
.venv/bin/quzhou-ip generate --topic ancient_city_night --platforms douyin --video-platforms douyin
# 仅需快速预览时，在上面的命令末尾加 --avatar local_preview
```

### 启动本地 Web 交互式运营工坊（答辩 / 路演 / 日常推荐）
```powershell
.venv\Scripts\quzhou-ip.exe studio --open
# 默认访问 http://127.0.0.1:8765
```

本机工坊仍然在同一个地址同时提供界面和 `/api`、`/files`。界面来自 `web/dist`（先在 `web/` 执行 `pnpm install` 与 `pnpm build`）。公网地址 `https://ip.prompt-minder.com/` 改为由 Cloudflare Worker 托管这份静态界面：电脑或隧道关闭时页面仍可打开，并显示「本机工坊未在线」；工坊在线时，Worker 把 `/api` 与 `/files` 同源转发到隧道。部署和 DNS 切换步骤见 [`workers/quyouli-studio/DEPLOY.md`](workers/quyouli-studio/DEPLOY.md)。

### 命令行一键出片与零额度重混剪
```powershell
# 1. 查看内置衢州文旅选题库
.venv\Scripts\quzhou-ip.exe topics

# 2. 一键生成多动作 MuseTalk 1.5 成片 + 国风配乐 + 6 端营销包
.venv\Scripts\quzhou-ip.exe generate --topic ancient_city_night --video-platforms douyin,xiaohongshu,shipinhao,bilibili

# 3. 一句话自定义热点简报（自动按美食/山水/通用分类匹配地标与剧本）
.venv\Scripts\quzhou-ip.exe generate --brief "五一坐高铁来衢州逛水亭门夜景，再吃鲜辣鸭头和炭炉烤饼" --video-platforms douyin

# 4. 零 API 额度升级已有批次的实景 B-Roll 与国风闪避配乐（复用已有口型与配音）
.venv\Scripts\quzhou-ip.exe recompose --campaign-dir output\20261128_195413_xianla_food_tour

# 5. 生成 / 重建 60 秒参赛路演样片（0 额度，输出至 output/award_showcase/quyouli_award_showcase_60s.mp4）
.venv\Scripts\python.exe scripts\build_award_showcase.py

# 6. 推送文案至 LiveTalking 24 小时直播间 / 检查本机服务状态
.venv\Scripts\quzhou-ip.exe doctor
.venv\Scripts\quzhou-ip.exe live-push --text "各位贵客作揖有礼啦，今晚水亭门花灯已亮！"
```

### 运行自动化测试
```bash
# macOS / Linux：首次运行测试前先安装 dev 依赖（含 pytest）
# 若由 uv 创建虚拟环境，可改用：uv pip install --python .venv/bin/python -e ".[dev]"
.venv/bin/python -m pip install -e ".[dev]"

# Python 后端测试（188+ 项用例）
.venv/bin/pytest -q

# React 前端单元测试与生产构建（45 项用例）
cd web && pnpm test && pnpm build
```

```powershell
# Windows PowerShell：首次运行测试前先安装 dev 依赖（含 pytest）
.venv\Scripts\python.exe -m pip install -e ".[dev]"
.venv\Scripts\pytest.exe -q
```

## 4. 目录结构

- `config/`：IP 人设（`ip_persona.yaml`）、6 端规格（`platforms.yaml`）、4 动作库（`action_library.yaml`）、24 组实景库（`broll_library.yaml`）、引擎与声学配置（`runtime.yaml`）
- `knowledge/quzhou_knowledge.yaml`：衢州全域六县市区文旅知识库（景点、美食、惠民政策合规提示与 8 条差异化选题）
- `assets/`：写实/3D 母版形象、4 动作无缝素材、24 组 CC 授权衢州实景照片及 `CREDITS.md`、本地合成国风 WAV 音频
- `src/quzhou_ip/`：差异化内容生成（离线零幻觉模板 / 兼容 OpenAI 协议模型）、配音字幕、动作编排、AI 导演、声学设计、视觉渲染、小红书 5 图套图引擎（`engines/xhs_carousel.py`）、AI 直播切片引擎（`live_slicer.py`）、MuseTalk/Duix/LiveTalking/云视频引擎、Web 运营工坊服务端（`studio_server.py`）与 CLI
- `web/`：React + TypeScript + Vite Web 运营工坊前端（与小礼创作 / 单片精剪 / AI 直播切片 / 我的作品 / IP 资产）
- `workers/quyouli-studio/`：Cloudflare Worker 静态托管与本机工坊隧道同源代理配置
- `scripts/`：`build_award_showcase.py`（60s 路演样片构建器）及 MuseTalk / Duix-Avatar / social-auto-upload 一键部署脚本
- `output/`：按批次生成的 6 端成片、小红书 5 图套图、封面、发布清单、看板、直播切片成品及路演样片
