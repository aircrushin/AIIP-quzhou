# 动作库与授权实景素材 ID 速查表

> 源自 `config/action_library.yaml`（8 套无缝动作）与 `config/broll_library.yaml`（25 组授权实景）。编排「衢有礼内容工坊」分镜时，**只能填写以下精确 ID**，确保一键对接数字人渲染引擎不报错。

## 1. 动作库（8 套无缝动作）

| action ID | 动作名称 | 角色分工 | 时长 | 典型触发语境 |
| --- | --- | --- | --- | --- |
| `action_zuoyi` | 低位作揖迎客 | greeting | 5.16s | 开场/收尾必备；作揖、有礼、安好、欢迎、相见、再见、南孔圣地 |
| `action_explain` | 温和摊掌讲解 | explain | 5.16s | 讲古城、水亭门、孔庙、烂柯、历史文化、鲜辣故事、蓝调灯火 |
| `action_recommend` | 侧手轻引推荐 | recommend | 5.16s | 推荐、攻略、打卡、路线、清单、必吃、收藏关注、双柚汁 |
| `action_idle` | 自然呼吸眨眼 | idle | 4.52s | 过渡停顿、自然承接 |
| `action_nod` | 微笑轻点头 | interaction | 5.16s | 认同、点头回应、说得对、没错 |
| `action_listen` | 侧头倾听 | interaction | 4.52s | 提问互动、倾听、说说看、你喜欢哪一站 |
| `action_bow` | 欠身致意 | interaction | 5.16s | 致谢、欠身致意、多谢贵客 |
| `action_stone` | 托子邀棋 | interaction | 5.16s | 烂柯山、围棋、落子、白子、手谈、邀棋一局 |

### 动作编排建议
- 工坊分镜限 **1–8 镜**，每镜台词 **6–40 字**（硬上限 60 字）。
- **第 1 镜和最后 1 镜** 优先绑定 `action_zuoyi`（或结尾互动用 `action_listen` / `action_bow`），强化「行作揖礼、迎天下客」的 IP 记忆点。
- 相邻两镜尽量错开动作（如 `action_zuoyi` → `action_explain` → `action_recommend` → `action_listen` → `action_zuoyi`），避免站桩重复感。

## 2. 授权实景素材库（25 组）

| scene ID | 区县 | 分类 | 画面标题 | 核心标签 |
| --- | --- | --- | --- | --- |
| `confucius_temple` | 柯城 | 古城文脉 | 孔氏南宗家庙 | 全国仅存两座孔氏家庙之一 |
| `confucius_siluge` | 柯城 | 古城文脉 | 思鲁阁 · 南孔礼韵 | 南孔儒风建筑遗存 |
| `shuitingmen_gate` | 柯城 | 古城文脉 | 水亭门历史文化街区 | 衢州古城核心地标 |
| `ancient_wall_walk` | 柯城 | 古城文脉 | 北门街 · 古城墙步道 | 千年古城烟火老街 |
| `xianla_braised` | 柯城 | 鲜辣风味 | 衢州鲜辣 · 三头一掌 | 浙西辣都必吃榜 |
| `changshan_huyou` | 常山 | 鲜辣风味 | 常山双柚汁 · 解辣搭子 | 地道风味绝配 |
| `quzhou_kaobing` | 柯城 | 鲜辣风味 | 炭炉现烤衢州烤饼 | 街头非遗碳水香（注：图库为外地示意图，**云端精剪禁选**，仅作本地示意或提示补拍） |
| `jianglang_mountain` | 江山 | 山水奇观 | 江郎山 · 世界自然遗产 | 国家 5A 丹霞奇观 |
| `lanke_mountain` | 柯城 | 山水奇观 | 烂柯山 · 世界围棋圣地 | 山中方一日 · 世上已千年 |
| `shuitingmen_lanterns` | 柯城 | 古城文脉 | 水亭门夜色 · 城楼华灯 | 蓝调古城沉浸夜游 |
| `nianbadu_town` | 江山 | 古镇名村 | 廿八都古镇 | 浙闽赣三省交界古镇 |
| `longyou_caves` | 龙游 | 山水奇观 | 龙游石窟 | 地下千年未解之谜 |
| `quzhou_ancient_tower` | 柯城 | 古城文脉 | 衢州古城 · 宋韵城楼 | 杭衢高铁 1h 直达 |
| `quzhou_garden` | 柯城 | 山水奇观 | 诗画衢州 · 慢游之城 | 南孔圣地 · 衢州有礼 |
| `lixian_gate` | 柯城 | 古城文脉 | 礼贤门 · 衢州大南门 | 明代古城南门遗韵 |
| `quzhou_bell_tower` | 柯城 | 古城文脉 | 衢州钟楼 · 老城地标 | 红砂岩台座 · 重檐歇山 |
| `zhouxuanlingwang_temple` | 柯城 | 古城文脉 | 周宣灵王庙 · 水亭门国保 | 全国重点文物保护单位 |
| `quzhou_museum` | 柯城 | 古城文脉 | 衢州博物馆 · 千年文脉 | 府山公园畔 · 城市客厅 |
| `qujiang_dusk` | 衢江 | 山水奇观 | 水亭门外 · 衢江暮色 | 信安湖畔霞光水韵 |
| `longyou_minjuyuan` | 龙游 | 古镇名村 | 龙游民居苑 · 鸡鸣古建 | 全国重点文保 · 明清古民居 |
| `sanmenyuan_village` | 龙游 | 古镇名村 | 龙游 · 三门源古村 | 中国历史文化名村 |
| `longyou_longzhou_pagoda` | 龙游 | 古城文脉 | 龙游 · 龙洲塔与衢江 | 明代古塔 · 滨江古樟 |
| `qingyang_village` | 江山 | 古镇名村 | 江山 · 清漾毛氏文化村 | 江南毛氏发祥地 |
| `changshan_tangxi_bridge` | 常山 | 古镇名村 | 常山 · 傥溪古桥 | 国际慢城 · 古韵石拱桥 |
| `qianjiangyuan_park` | 开化 | 山水奇观 | 开化 · 钱江源国家森林公园 | 钱塘江源头 · 天然氧吧 |
