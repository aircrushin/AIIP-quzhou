# 本机 Harness 会话记录目录

本目录用于持久化保存「衢有礼内容工坊」在本机运行的各 Harness 对话记录，按 Harness 类型分目录存放：

- `claude/`：Claude Code 本机 CLI 会话记录（含提示词、回复、分镜草稿、完整执行轨迹与原生 `cli_session_id`）
- `codex/`：Codex 本机 CLI 会话记录（含提示词、回复、分镜草稿、完整执行轨迹与原生 `cli_session_id`）
- `local/`：本地离线规则编排会话记录

每条会话以独立 JSON 文件保存（`<record_id>.json`），默认被 `.gitignore` 忽略，仅保留在本机项目中，供工坊前端与桌面端自动读取和续接。
