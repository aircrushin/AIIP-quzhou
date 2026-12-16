# 衢有礼文旅营销技能

## 怎么用

### Web 工作台

进入本机工坊的 **单片精剪**（旧版为 **与小礼创作 → 对话创作**），点输入框旁的 **技能**，或在输入框开头输入 `/`，用方向键与回车选择。也可直接输入 `/quzhou-strategy 水亭门夜游，排一周选题`。省略指令时，**智能选择**按本轮关键词匹配；匹配不合预期时可以手动指定。发送成功后恢复智能选择，回复旁会显示实际使用的技能。

- **文旅营销策划、全媒体内容创作、营销实验复盘**：在对话里给方案，不改动右侧拍摄稿。默认的本地编排提供简版模板；完整工作流请选择已登录的 Claude Code 或 Codex，这三项技能固定在只读沙箱，不会继承工作区权限或续接原生会话。
- **分镜编导**：生成或修改右侧拍摄稿。本地编排按五个视频平台切换开场与收尾；「逐字：」不改词，使用智能选择即可保留原稿。
- **六端策划**：仍是独立的文案工作流。AI 改写沿用[精简版平台规则](../src/quzhou_ip/marketing.py)，不经技能菜单，也不自动发布。

### Claude Code

也可以在此仓库的 Claude Code 中调用项目级 Skill：

- `/quzhou-strategy 水亭门夜游，第一次带爸妈来衢州，排一周选题` → [选题与排期](../.claude/skills/quzhou-strategy/SKILL.md)，产出首发 brief、待核项和指标。
- `/quzhou-social 把上面的首发 brief 改成抖音三镜和小红书图文` → [平台创作与校对](../.claude/skills/quzhou-social/SKILL.md)，对照现有素材，不自动发布。
- `/quzhou-experiment 只改抖音首句，设计三秒留存测试` → [对照实验](../.claude/skills/quzhou-experiment/SKILL.md)，没有可比数据不判胜负。

## 来源与取舍

2026-12-14 检索 GitHub 与 skills.sh。筛选看是否贴近游客决策、是否给出可交付结构、能否在现有素材和审核约束下复用、许可是否可核实。下面是上游固定版本，均核对了原仓库技能文件与 MIT 许可证；置信度 0.95 指来源与许可记录，不代表营销效果。项目按方法独立编写中文规则，未打包第三方脚本或完整提示词。

| 来源 | 借鉴 | 不照搬 |
| --- | --- | --- |
| [travel-social-content](https://github.com/bethel-mark/travel-social-content/blob/fd37cfa09e5c58e908de69b0ccf2ec127dc02bf0/SKILL.md) · [MIT](https://github.com/bethel-mark/travel-social-content/blob/fd37cfa09e5c58e908de69b0ccf2ec127dc02bf0/LICENSE) | 目的地拆成有画面依据的观察点 | 不强凑景点数，不把模型记忆当热点 |
| [travel-xhs-content](https://github.com/bethel-mark/travel-xhs-content/blob/b2ac259cbd1aa69466cd3a4361f14c91df46e6a4/SKILL.md) · [MIT](https://github.com/bethel-mark/travel-xhs-content/blob/b2ac259cbd1aa69466cd3a4361f14c91df46e6a4/LICENSE) | 同一景点换切口、配图和平台表达 | 不假扮游客，不强制生图或联网 |
| Corey Haines 的 [content-strategy](https://github.com/coreyhaines31/marketingskills/blob/64d38bd2457a813a7c8db1f2f7d0a0cd87bdecb1/skills/content-strategy/SKILL.md)、[social](https://github.com/coreyhaines31/marketingskills/blob/64d38bd2457a813a7c8db1f2f7d0a0cd87bdecb1/skills/social/SKILL.md)、[ab-testing](https://github.com/coreyhaines31/marketingskills/blob/64d38bd2457a813a7c8db1f2f7d0a0cd87bdecb1/skills/ab-testing/SKILL.md) · [MIT](https://github.com/coreyhaines31/marketingskills/blob/64d38bd2457a813a7c8db1f2f7d0a0cd87bdecb1/LICENSE) | 搜索价值与分享价值、短视频开场、实验假设和指标 | 不套用海外平台基准，不把自然流量差异解释成因果 |

另比较了 [xhs-writer](https://www.skills.sh/juneyaooo/xhs-writer-skill/xhs-writer)：其卡片与落盘流程和工坊已有输出重叠，未引入。以上是适配判断，并无实投效果排名。平台文风属于编辑建议，不是推荐算法规则；发布前仍需人工核实政策、活动与素材授权。
