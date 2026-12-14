# 衢有礼「IP 展示 + 工坊加固」通宵并行开发验收报告

> 生成日期：2026-12-15 · 分支：`feat/quyouli-storyboard-film`  
> 全程未调用任何外部付费 API（MiniMax / Sync / 海螺均为离线 Mock 测试），未执行 `git push`，未触碰竞赛导出目录 `衢有礼_AI文旅数字人IP/`。

---

## 一、核心成果总览

本次采用 4 路无冲突并行子代理（Wave 1）+ 端到端串联与真实浏览器验收（Wave 2），紧扣「衢有礼」AI 文旅 IP 赛道主线完成以下升级：

### 1. 「衢有礼」IP 档案展厅 & 决赛主片《这一手，你先》故事板
- **后端解析与结构化数据**（`src/quzhou_ip/finals_showcase.py` + `tests/test_finals_showcase.py`，18 项测试）：
  - 结构化加载 `config/ip_persona.yaml` 的宋韵五色体系（青瓷黛 `#4E7B73` / 书院鎏金 `#C6A469` / 朱砂红 `#B83B2A` / 宣纸米白 `#F5F1E8` / 徽墨炭黑 `#22252A`）、服化道文化意象、南孔爷爷/快乐小鹿/衢有礼 IP 矩阵定位、开场/收尾金句与合规底线。
  - 完整解析 `docs/finals/quyouli_60s.md` 与 `quyouli_60s.srt` 的 60 秒 17 镜三幕故事板（含 56.00s 落子高潮、客/礼对白、声画剪点、拍摄与录音执行单及素材合规防误用提示），内置 3 套可直接导入单片精剪的预设剧本（全片精选 60s / 围棋落子高潮 20s / 南孔古城寻礼 25s）。
- **宋韵青瓷前端展厅**（`web/src/components/QuyouliProfile.tsx`、`FinalsStoryboard.tsx`、`Storyboard.tsx`、`web/src/lib/finals.ts` + `web/test/finals.test.ts`，10 项测试）：
  - **小礼档案**：写实主形象 / 全身立绘 / 3D 盲盒国潮 / 三视图设定稿 / 3D 设定稿交互切换 + ESC 关闭大图 Lightbox、一键复制 HEX 色卡、IP 矩阵互补卡、服化道意象与金句复制。
  - **《这一手，你先》60s 故事板**：60 秒三幕等比可视化时间轴与 56s 落子高潮标记、按幕筛选、客/礼区分卡片、合规提示及 **「一键导入单片精剪」**（已打通 `/api/overview` → `App.tsx` → `#clip` 单片精剪）。

### 2. 前端 `ChatStudio.tsx` 拆解重构、无障碍优化与构建分包
- `web/src/components/ChatStudio.tsx` 从 **1,731 行瘦身至 684 行（-60.5%）**，抽离：
  - 纯逻辑与状态工具：`web/src/lib/chat-studio-helpers.ts`（配 15 项单元测试 `web/test/chat-studio-helpers.test.ts`）
  - 4 个子组件：`web/src/components/chat/{ChatComposer,ChatExportDialog,ChatHistoryDrawer,ChatPreviewBar}.tsx`
- 修复组件卸载时潜在音频、`speechSynthesis`、定时器与 `AbortController` 泄漏；优化 `ChatCanvas`、`ChatTimeline`、`AgentTracePanel`、`ApiSettings` 的中文 `aria-label`、Escape 关闭弹层、深色对比度与 375px 窄屏防溢出。
- 在 `web/vite.config.ts` 增加 `vendor-react` / `vendor-base-ui` / `vendor-icons` 生产分包。

### 3. 后端安全边界加固、进程治理与高覆盖测试
- `src/quzhou_ip/local_harness.py`（+14 项测试 `tests/test_local_harness_hardening.py`）：POSIX 进程组（`start_new_session=True` + `os.killpg`）彻底清理超时/取消的 CLI 子进程，加固流式 NDJSON 解析容错。
- `src/quzhou_ip/studio_server.py`（+19 项测试 `tests/test_studio_server_security.py`）：统一 2 MB 请求体上限（413）与非 dict JSON 防护（400）、`resolve().is_relative_to()` 路径穿越与 symlink 拦截、SSE 断线取消信号、Job 锁与 200 条上限治理。
- `src/quzhou_ip/video_cut.py`、`harness_history.py`、`engines/cloud_lipsync.py`、`storyboard.py`、`studio_skills.py`（+16 项测试 `tests/test_storyboard_and_skills_edge.py`）：补齐边界校验、临时文件清理、JSON 原子写入与 API Key 脱敏。

### 4. 衢州素材/署名自动化核验 + macOS 原生桌面端打磨
- **素材与合规自动核验**（`src/quzhou_ip/asset_audit.py` + `tests/test_asset_audit.py`，13 项测试）：自动校验 5 张人设母版、4 段动作视频、24 组共 81 张实景图、`assets/broll/CREDITS.md` 全覆盖及合规注记；已修复 `CREDITS.md` 2 处文件名出入并在 `config/broll_library.yaml` 补齐结构化 `compliance_note`（CLI 运行结果 `ok: true`，0 缺失/孤立/署名错误）。
- **macOS 原生桌面端**（`desktop/macos/Sources/{StudioWebView,BackendManager,AppDelegate}.swift`）：新增宋韵青瓷启动加载页与后端异常退出恢复页（一键重启 + 查看日志）、智能端口检测与空闲端口回退、进程组优雅关闭、窗口尺寸持久化与外链浏览器打开；通过 `swiftc -typecheck` 零错误零警告验证。

---

## 二、全量验证结果

| 检查项 | 结果 | 详情 |
| --- | --- | --- |
| Python 后端测试（`.venv/bin/pytest -q`） | **通过** | **186 passed, 1 skipped**（较基线 107 项新增 +79 项测试） |
| 衢州素材与合规核验（`python -m quzhou_ip.asset_audit --json`） | **通过** | `ok: true`（5 母版、4 动作、24 组 81 实景图，0 异常） |
| 前端单元测试（`cd web && pnpm test`） | **通过** | **51 passed, 0 failed**（较基线 26 项新增 +25 项测试） |
| TypeScript + 生产构建（`cd web && pnpm build`） | **通过** | 0 errors，独立 vendor 分包产物正常生成 |
| Swift 桌面端类型检查（`swiftc -typecheck`） | **通过** | 0 errors, 0 warnings |
| 真实浏览器端到端验收（`http://127.0.0.1:18765`） | **通过** | `#library` 小礼档案 6/6 图全加载 → 切换《这一手，你先》17 镜故事板 → 375px 深色模式零横向溢出 → 点击「导入全片精选 60s 到单片精剪」直达 `#clip` 且剧本预填正常 → `#chat` 重构工坊零控制台报错、零失败请求 |

---

## 三、关于工作树未提交改动的说明

遵守 `CLAUDE.md`「只提交本次会话可安全分离的新改动，保留用户与其他会话的已有改动」原则：
- 本次可独立成包的 5 组改动已按功能拆分为规范本地提交（见最终回复中的提交短哈希列表），每个提交均不依赖工作树中其他未提交文件。
- 与会话前已有未提交改动存在交叉或依赖的文件（`studio_server.py`、`App.tsx`、`types/studio.ts`、`ChatStudio.tsx`、`web/src/components/chat/`、`chat-studio-helpers.ts`、`desktop/macos/`、`video_cut.py`、`harness_history.py`、`engines/cloud_lipsync.py` 及对应联动测试）均已全量验证通过并完整保留在工作树中，待你核对原未提交改动后统一拆分提交。
