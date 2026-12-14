"""Compact, reviewed copy guidance. No runtime skill downloads or tool calls."""
from collections.abc import Iterable


_CHANNELS = {
    'douyin': '抖音：前三秒用实景细节或反差提问，马上兑现，结尾留一个具体问题。',
    'xiaohongshu': '小红书：地名和游客需求前置，按可收藏的观察点或选择建议展开，不冒充游客亲测。',
    'shipinhao': '微信视频号：从同行人的共同记忆切入，讲一个有温度的小故事，收在给亲友的邀请。',
    'bilibili': 'B站：先抛出在地文化问题，再用画面逐层解答，区分传说与史实。',
    'wechat_mp': '微信公众号：开篇说明适合谁，以问题串起段落，结尾给出行前核对项。',
    'weibo': '微博：首句点出地名和可讨论的细节，短句表达，不蹭无关热搜。',
}


def marketing_brief(platforms: Iterable[str]) -> str:
    """Keep instructions before the one-line JSON payload in Studio previews."""
    channels = ''.join(_CHANNELS[key] for key in dict.fromkeys(platforms) if key in _CHANNELS)
    return (
        '仅在文旅创作时参考，逐字稿和局部修改要求优先。'
        '围绕一个游客问题，让知礼的向导用素材中的在地细节带路，不堆砌景点；每篇只留一个自然的行动邀请。'
        '保留原有AI说明，不编造热度、亲历、票价、活动或通行承诺，不把镜头顺序写成已验证的路线。'
        + channels
    )


# Fixed copy for the offline storyboard planner; the scene comes from its local catalogue.
_VIDEO_LINES = {
    'douyin': ('{scene}，第一眼你看到了什么？跟小礼瞧瞧。', '刚才哪一眼，让你想来衢州？'),
    'xiaohongshu': ('第一次来衢州？小礼带你看懂{scene}的细节。', '收好这份看点，下次来衢州慢慢找。'),
    'shipinhao': ('想和家人一起看{scene}吗？小礼给大家带路。', '下回，约上家人一起来衢州吧。'),
    'bilibili': ('{scene}，有什么值得细看的地方？跟小礼找找线索。', '关于衢州，你还想弄懂哪个细节？'),
    'weibo': ('说到衢州的{scene}，小礼想和你聊个细节。', '你眼里的衢州，又是什么样的？'),
}


def video_bookends(platform: str, scene: str) -> tuple[str, str]:
    opening, closing = _VIDEO_LINES[platform]
    return opening.format(scene=scene[:12]), closing
