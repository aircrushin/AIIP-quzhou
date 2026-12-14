# 衢有礼文旅营销技能

## 怎么用

在此仓库的 Claude Code 中调用项目级 Skill（不是工坊聊天指令）：

- `/quzhou-strategy 水亭门夜游，第一次带爸妈来衢州，排一周选题` → [选题与排期](../.claude/skills/quzhou-strategy/SKILL.md)，产出首发 brief、待核项和指标。
- `/quzhou-social 把上面的首发 brief 改成抖音三镜和小红书图文` → [平台创作与校对](../.claude/skills/quzhou-social/SKILL.md)，对照现有素材，不自动发布。
- `/quzhou-experiment 只改抖音首句，设计三秒留存测试` → [对照实验](../.claude/skills/quzhou-experiment/SKILL.md)，没有可比数据不判胜负。

**工坊不需要输入斜杠命令。** 选好平台，输入「水亭门」。本地编排使用同一组实景，按五个视频平台切换开场和收尾；「逐字：」不改词。Claude/Codex 分镜、多平台 AI 改写及命令行 AI 润色使用 [精简版平台规则](../src/quzhou_ip/marketing.py)，按平台选择，不加载完整 Skill 或新增外部调用。公众号只在多平台文案中使用。纯模板文案流程不变。策划、实验设计不是自动投放或数据采集功能。

## 来源与取舍

2026-12-14 检索 GitHub 与 skills.sh。筛选看是否贴近游客决策、是否给出可交付结构、能否在现有素材和审核约束下复用、许可是否可核实。下面是上游固定版本，均核对了原仓库技能文件与 MIT 许可证；置信度 0.95 指来源与许可记录，不代表营销效果。项目按方法独立编写中文规则，未打包第三方脚本或完整提示词。

| 来源 | 借鉴 | 不照搬 |
| --- | --- | --- |
| [travel-social-content](https://github.com/bethel-mark/travel-social-content/blob/fd37cfa09e5c58e908de69b0ccf2ec127dc02bf0/SKILL.md) · [MIT](https://github.com/bethel-mark/travel-social-content/blob/fd37cfa09e5c58e908de69b0ccf2ec127dc02bf0/LICENSE) | 目的地拆成有画面依据的观察点 | 不强凑景点数，不把模型记忆当热点 |
| [travel-xhs-content](https://github.com/bethel-mark/travel-xhs-content/blob/b2ac259cbd1aa69466cd3a4361f14c91df46e6a4/SKILL.md) · [MIT](https://github.com/bethel-mark/travel-xhs-content/blob/b2ac259cbd1aa69466cd3a4361f14c91df46e6a4/LICENSE) | 同一景点换切口、配图和平台表达 | 不假扮游客，不强制生图或联网 |
| Corey Haines 的 [content-strategy](https://github.com/coreyhaines31/marketingskills/blob/64d38bd2457a813a7c8db1f2f7d0a0cd87bdecb1/skills/content-strategy/SKILL.md)、[social](https://github.com/coreyhaines31/marketingskills/blob/64d38bd2457a813a7c8db1f2f7d0a0cd87bdecb1/skills/social/SKILL.md)、[ab-testing](https://github.com/coreyhaines31/marketingskills/blob/64d38bd2457a813a7c8db1f2f7d0a0cd87bdecb1/skills/ab-testing/SKILL.md) · [MIT](https://github.com/coreyhaines31/marketingskills/blob/64d38bd2457a813a7c8db1f2f7d0a0cd87bdecb1/LICENSE) | 搜索价值与分享价值、短视频开场、实验假设和指标 | 不套用海外平台基准，不把自然流量差异解释成因果 |

另比较了 [xhs-writer](https://www.skills.sh/juneyaooo/xhs-writer-skill/xhs-writer)：其卡片与落盘流程和工坊已有输出重叠，未引入。以上是适配判断，并无实投效果排名。平台文风属于编辑建议，不是推荐算法规则；发布前仍需人工核实政策、活动与素材授权。
