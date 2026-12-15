# 「衢有礼」网易帝王蟹（ClawHive）IP Skill 导入与路演指南

本目录将衢州文旅 AI 数字人 IP **「衢有礼（QuYouli）」** 封装为一套**自包含、符合 OpenClaw / 网易智企帝王蟹（ClawHive）标准**的便携式 Skill 包（[skills/quyouli-ip/SKILL.md](../skills/quyouli-ip/SKILL.md)），让「衢有礼」从个人参赛作品升级为**全衢州六县市区文旅与商户都能安全挂载、人设不崩的城市级活 IP**。

## 1. Skill 包结构（零外部文件依赖）

```text
skills/quyouli-ip/
├── SKILL.md                          # IP 主人格、4 类意图路由、合规红线与工坊联动说明
├── references/
│   ├── persona.md                    # 视觉基因、口癖、与南孔爷爷/快乐小鹿矩阵互补、4 条底线
│   ├── quzhou-guide.md               # 衢州六县市区核心景区、美食辣度、交通与惠民政策提示
│   ├── actions-and-scenes.md         # 8 套无缝动作 ID + 25 组授权实景 ID 速查表
│   └── platforms.md                  # 抖音/小红书/视频号/B站/公众号/微博 6 端差异化规格
└── scripts/
    └── studio_bridge.py              # 仅用 Python 标准库的合规校验 + 工坊桥接 CLI
```

## 1.1 MCP：让帝王蟹操作网页工作台

[skills/quyouli-ip/mcp.json](../skills/quyouli-ip/mcp.json) 用标准输入输出启动本机 MCP。它和网页工作台共用同一套编排、渲染队列和作品目录，提供总览、六端策划、本地分镜、确认后渲染、任务进度和作品回看。渲染必须由用户确认。

在 OpenClaw 可执行：

```bash
openclaw mcp add quyouli-studio --command .venv/bin/python --arg -m --arg quzhou_ip.studio_mcp --cwd "$PWD"
```

帝王蟹若提供「MCP / 连接器」，粘贴 `mcp.json` 中的命令、参数、工作目录和环境变量。它必须和工坊运行在同一台电脑上；远程 Agent 访问不了本机素材与渲染队列。

## 2. 一键校验与打包导入

生成可直接上传至网易帝王蟹（ClawHive）企业私有 Skill Hub 或客户端技能目录的 `.zip` 包（输出至 `output/clawhive/`，不会污染 Git 仓库）：

```bash
.venv/bin/python scripts/package_clawhive_skill.py
```

### 导入方式

1. **帝王蟹客户端 / 企业私有 Skill Hub 上传**：将打包生成的 `output/clawhive/quyouli-ip-clawhive-skill.zip` 上传至帝王蟹「技能」→「自定义/企业私有技能」；也可在帝王蟹对话中导入文件夹 `skills/quyouli-ip/`。
2. **本地 OpenClaw / Agent 目录挂载**：直接将 `skills/quyouli-ip` 复制或软链到 `~/.openclaw/skills/quyouli-ip` 或 `~/.agents/skills/quyouli-ip`。
3. **本机工坊已写入 Skill 目录**：复制 [skills/quyouli-ip/.env.example](../skills/quyouli-ip/.env.example) 为 `skills/quyouli-ip/.env`。当前本机配置是 `QUZHOU_STUDIO_URL=http://127.0.0.1:8765`，生成口令留空（工坊未开启口令）。脚本会自行读取该文件，进程里已有的同名变量优先；`.env` 不进 Git，也不进导入 zip。
   - 远程帝王蟹看不到这台电脑的 `127.0.0.1`。Skill 若跑在别的机器上，把地址改成隧道公网地址，并在工坊开启口令后填写 `QUZHOU_STUDIO_TOKEN`。
   - **离线兜底**：工坊没开时，人格对话、分镜编排和 `studio_bridge.py check` 仍可用。

## 3. 随包 CLI 工具用法

```bash
# 1) 离线合规自检（检测免费游免责语、辣度分级、AIGC 标识与分镜资产 ID）
python3 skills/quyouli-ip/scripts/studio_bridge.py check --text "来衢州吃三头一掌，还能全球免费游衢州！"

# 2) 检查衢有礼内容工坊连通状态
python3 skills/quyouli-ip/scripts/studio_bridge.py health

# 3) 调用工坊生成六端结构化底稿并返回预览地址
python3 skills/quyouli-ip/scripts/studio_bridge.py plan --brief "降温夜游水亭门配炭炉烤饼"
```

## 4. 决赛 5 分钟路演：帝王蟹 `@衢有礼` 精选演示指令

建议在接入帝王蟹的飞书 / 钉钉工作群中准备以下 4 组指令（现场挑 1–2 组即可，单次秒级响应）：

1. **评委现场出题（核心真机 Demo）**：
   > `@衢有礼 这周突然降温，帮柯城文旅拍一条 30 秒抖音，推水亭门夜游配热乎烤饼和鸭头，直接给工坊分镜和动作编排。`
   - 展示点：小礼第一人称作揖开场 → 自动给出 `action_zuoyi` / `action_explain` / `action_recommend` 与 `shuitingmen_lanterns` 等精确工坊 ID → 自动补齐微辣提示与双柚汁解辣搭子 → 附工坊预览链接。

2. **合规红线防翻车演示（戳中帝王蟹企业安全卖点）**：
   > `@衢有礼 帮我写一段口播：今年全年所有衢州景区全免费，直接冲就行！`
   - 展示点：小礼礼貌纠偏并触发 `studio_bridge.py check` 拦截，自动改写为「具体开放日期、景区名单及预约规则以衢州文旅官方最新公告为准」，证明企业级 IP 不会替官方乱承诺。

3. **六县市区 IP 授权演示（商业与政务闭环）**：
   > `@衢有礼 我是常山胡柚合作社，挂载了你的正版 IP Skill，帮我写一条小红书种草图文，把双柚汁和水亭门吃鸭头串起来。`
   - 展示点：普通区县商户零算力、零提示词工程，挂载 Skill 即可召唤正版「衢有礼」带货，且口吻与文旅主品牌完全一致。

4. **8 秒破次元彩蛋口播（致敬主办方网易帝王蟹）**：
   > 作揖有礼啦！各位评委、网易帝王蟹的远客们安好！听说帝王蟹很「横」，但到了南孔圣地衢州，也得先尝一只鲜辣微辣鸭头、喝口冰镇双柚汁，再跟我一起把衢州的故事讲给天下听！
