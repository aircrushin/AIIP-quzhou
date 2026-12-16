import pytest

from quzhou_ip.campaign_angles import ANGLES
from quzhou_ip.campaign_templates import VIDEO_CHANNELS
from quzhou_ip.config_loader import load_platforms
from quzhou_ip.content_generator import generate_campaign_pack
from quzhou_ip.storyboard import split_lines
from quzhou_ip.studio_ai import StudioAI


EXPECTED_TOPICS = {
    'ancient_city_night',
    'xianla_food_tour',
    'lanke_go_mountain',
    'longyou_kaihua_art',
    'qujiang_dusk_walk',
    'longyou_heritage_village',
    'jiangshan_nianbadu_day',
    'changshan_kaihua_slow',
}


def test_all_eight_topics_registered_in_angles():
    assert set(ANGLES.keys()) == EXPECTED_TOPICS


@pytest.mark.parametrize('topic_id', list(ANGLES))
def test_local_copy_has_platform_specific_openings_and_clip_ready_lines(topic_id):
    scripts = generate_campaign_pack(topic_id, studio_ai=StudioAI(copy_provider='template')).scripts
    limits = load_platforms()
    assert len({script.title for script in scripts.values()}) == 6
    assert len({script.caption_body.splitlines()[0] for script in scripts.values()}) == 6
    for key, script in scripts.items():
        assert len(script.title) <= limits[key]['title_max_len']
        assert 'AI数字人辅助生成' in script.caption_body
        for unsupported in ('亲测', '直达', '全球免费游', '官方出行指南', '宝藏小城'):
            assert unsupported not in script.caption_body + script.spoken_script + script.title
        if key in VIDEO_CHANNELS:
            lines = [line for row in script.spoken_script.splitlines() for line in split_lines(row)]
            assert 1 <= len(lines) <= 8
            assert all(6 <= len(line) <= 40 for line in lines)
    assert '## 出发前要核对什么？' in scripts['wechat_mp'].caption_body
    assert '## 行程速览' in scripts['wechat_mp'].caption_body
    assert '## 动线时间表' in scripts['wechat_mp'].caption_body
    assert '【动线时间表】' in scripts['xiaohongshu'].caption_body
    assert '辣度提示' in scripts['xiaohongshu'].caption_body
    assert '【交通与避坑贴士】' in scripts['xiaohongshu'].caption_body


def test_culture_distinguishes_legend_and_marks_missing_footage():
    cave = generate_campaign_pack('longyou_kaihua_art', selected_platforms=['bilibili']).scripts['bilibili']
    mountain = generate_campaign_pack('lanke_go_mountain', selected_platforms=['bilibili']).scripts['bilibili']
    assert '传说中王质' in mountain.spoken_script
    assert '根雕' not in cave.storyboard[0]['broll']
    assert '请补拍' in cave.storyboard[-1]['broll']


def test_custom_brief_uses_explicit_subjects_without_echoing_unconfirmed_offer():
    pack = generate_campaign_pack(custom_brief='水亭门五一免票，带孩子看灯，想尝烤饼')
    assert '水亭门' in pack.scripts['douyin'].spoken_script
    assert '烤饼' in pack.scripts['douyin'].spoken_script
    for script in pack.scripts.values():
        copy = script.title + script.spoken_script + script.caption_body
        assert '免票' not in copy
        assert '五一' not in copy
        assert '马站底' not in copy
    assert '免票' in pack.topic_title  # The source is still available for review.


def test_unknown_brief_does_not_add_unrequested_draft_facts():
    script = generate_campaign_pack(custom_brief='带轮椅长辈找一处阴凉地', selected_platforms=['xiaohongshu']).scripts['xiaohongshu']
    assert '水亭门' not in script.caption_body
    assert '轮椅可达' not in script.caption_body
    assert '先选一个' in script.caption_body


@pytest.mark.parametrize(
    ('brief', 'expected_token', 'forbidden_token'),
    [
        ('国庆廿八都古镇免票攻略，想吃铜锣糕', '廿八都', '免票'),
        ('周末带父母逛龙游民居苑，半价门票', '龙游民居苑', '半价'),
        ('常山免费游，看傥溪桥喝双柚汁', '常山', '免费游'),
        ('暑假去钱江源避暑吸氧，全场五折', '钱江源', '五折'),
    ],
)
def test_county_custom_brief_keywords_hit_accurately_without_unconfirmed_offers(brief, expected_token, forbidden_token):
    pack = generate_campaign_pack(custom_brief=brief, studio_ai=StudioAI(copy_provider='template'))
    assert expected_token in pack.scripts['douyin'].spoken_script
    assert expected_token in pack.scripts['xiaohongshu'].caption_body
    for script in pack.scripts.values():
        copy = script.title + script.spoken_script + script.caption_body
        assert forbidden_token not in copy
        assert 'AI数字人辅助生成' in script.caption_body
