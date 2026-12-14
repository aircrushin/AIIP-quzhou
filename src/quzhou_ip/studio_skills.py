"""Reviewed Studio skills. Web requests select a task, never a file or CLI command."""
from pathlib import Path
import re
from typing import Literal

from quzhou_ip.studio_ai import ServiceError

Skill = Literal['auto', 'strategy', 'social', 'experiment', 'storyboard']
_DOCUMENTS = {
    'strategy': 'quzhou-strategy',
    'social': 'quzhou-social',
    'experiment': 'quzhou-experiment',
}


def resolve_skill(selection: Skill, message: str) -> Skill:
    if selection != 'auto':
        return selection
    if re.match(r'(逐字|原稿|照读|台词)[：:]|第[一二三四五六七八1-8]镜', message):
        return 'storyboard'
    if re.search(r'a\s*/?\s*b\s*(测试|实验|对照)|a\s*/\s*b|复盘|对照实验|留存率|完播率', message, re.I):
        return 'experiment'
    if re.search(r'排期|营销策划|营销方案|营销活动|推广方案|传播方案|选题|客群|内容日历|活动策划|策划.{0,12}活动', message):
        return 'strategy'
    if re.search(r'分镜|镜头|拍摄稿|加一镜|删一镜', message):
        return 'storyboard'
    if re.search(r'文案|种草|图文|公众号|小红书笔记|发布稿|多平台|六端|帖子', message):
        return 'social'
    return 'storyboard'


def instructions(skill: Skill, root: Path) -> str:
    """Adapt the selected Markdown workflow to the sandbox's public vocabulary."""
    folder = _DOCUMENTS[skill]
    path = root / '.claude' / 'skills' / folder / 'SKILL.md'
    try:
        raw = path.read_text(encoding='utf-8')
    except (OSError, UnicodeError):
        raise ServiceError('无法读取所选技能，请检查项目技能文件或切换到分镜编导。') from None
    _, _, body = raw.partition('\n---\n')
    # Skip CLI-only setup (read project files); never send local paths or persona notes.
    sections = body.strip().split('\n\n')
    if not raw.startswith('---\n') or len(sections) < 3 or len(raw) > 12000:
        raise ServiceError('所选技能文件格式有误，请检查后重试。')
    workflow = ' '.join(' '.join(sections[2:]).split())
    workflow = re.sub(r'`(?:config|knowledge|src)/[^`]+`', '给定素材', workflow)
    return workflow.replace('衢有礼', '[全名]').replace('小礼', '[昵称]')


def template(skill: Skill, place: str, detail: str, platform: str, original: str) -> str:
    """Offline starters use only a matched public scene or the supplied draft."""
    if skill == 'experiment':
        a = original or f'跟小礼看看{place}。'
        return (f'首句对照实验 · {place}\n假设：提问开场能让更多人看满三秒。\n'
                f'A 原句：{a}\nB 提问：到了{place}，你第一眼会看哪里？\n\n'
                '只换首句，画面、时长和后续台词相同。随机分流，提前确定样本量和观察窗口。\n'
                '主指标：满三秒播放数 ÷ 起播数。同步观察完播率。\n'
                '待填：每组起播、满三秒和完播次数。此模板不分析实际数据。')
    if not detail:
        return '请补充一个本机实景或小吃，例如水亭门、江郎山或烤饼。需要按完整简报创作时，可选 Claude Code 或 Codex。'
    if skill == 'strategy':
        return (f'{place} · 三阶段推广建议\n客群假设：第一次来衢州的周末游客。目标：收藏。\n\n'
                f'预热 · 抖音\n第一次来{place}，先看什么？让小礼作揖引出实景，观察三秒留存。\n\n'
                f'行前 · 小红书\n{detail} 用现场特写做一张看点卡，观察收藏率。\n\n'
                f'游后 · 视频号\n邀请同行人聊聊印象最深的细节，观察有效评论。\n'
                '发布前核对素材授权与最新开放公告。')
    return (f'{platform} · 衢州的{place}\n\n第一次来{place}，跟小礼找个细节吧。\n'
            f'{detail}\n\n你还想让小礼带你看哪里？\n#衢州 #衢有礼 #{place}')
