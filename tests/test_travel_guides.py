import re

from quzhou_ip.asset_audit import QUZHOU_COUNTIES
from quzhou_ip.campaign_angles import ANGLES
from quzhou_ip.config_loader import PROJECT_ROOT, list_topics
from quzhou_ip.content_generator import generate_campaign_pack
from quzhou_ip.models import TopicInfo
from quzhou_ip.studio_ai import StudioAI


def test_knowledge_covers_eight_topics_and_all_six_counties():
    topics = list_topics(root=PROJECT_ROOT)
    assert len(topics) == 8
    assert {topic.id for topic in topics} == set(ANGLES.keys())

    covered_counties = {
        county
        for topic in topics
        for county in QUZHOU_COUNTIES
        if county in topic.region
    }
    assert covered_counties == set(QUZHOU_COUNTIES)


def test_every_topic_has_complete_structured_travel_guide():
    topics = list_topics(root=PROJECT_ROOT)
    for topic in topics:
        assert topic.region.strip(), f'{topic.id} missing region'
        assert topic.duration_label.strip(), f'{topic.id} missing duration_label'
        assert len(topic.itinerary) >= 3, f'{topic.id} needs >= 3 itinerary stops'
        for stop in topic.itinerary:
            assert stop.time_slot.strip()
            assert stop.spot.strip()
            assert stop.activity.strip()
        assert topic.transport_note.strip(), f'{topic.id} missing transport_note'
        assert topic.budget_note.strip(), f'{topic.id} missing budget_note'
        assert topic.spice_guide.strip(), f'{topic.id} missing spice_guide'
        assert len(topic.pitfall_tips) >= 2, f'{topic.id} needs >= 2 pitfall_tips'


def test_topic_info_backward_compatible_without_optional_guide_fields():
    legacy = TopicInfo(
        id='legacy_topic',
        title='旧版主题',
        category='文化夜游',
        season='全年',
        audience='游客',
        hook='测试钩子',
        key_spots=[{'name': '水亭门', 'highlight': '城楼夜景'}],
        food_pairings=['烤饼'],
        practical_tips=['以官方公告为准'],
        hashtags=['衢州有礼'],
    )
    assert legacy.region == ''
    assert legacy.duration_label == ''
    assert legacy.itinerary == []
    assert legacy.pitfall_tips == []


def test_rendered_guides_include_itinerary_stops_and_county_details():
    for topic_id in ('qujiang_dusk_walk', 'longyou_heritage_village', 'jiangshan_nianbadu_day', 'changshan_kaihua_slow'):
        pack = generate_campaign_pack(topic_id, studio_ai=StudioAI(copy_provider='template'))
        xhs_body = pack.scripts['xiaohongshu'].caption_body
        mp_body = pack.scripts['wechat_mp'].caption_body
        assert '【动线时间表】' in xhs_body
        assert '【吃喝与辣度提示】' in xhs_body
        assert '【交通与避坑贴士】' in xhs_body
        assert '## 行程速览' in mp_body
        assert '## 动线时间表' in mp_body
        assert '## 沿途风味与辣度建议' in mp_body
        assert '## 出发前要核对什么？' in mp_body


def test_xiaoli_welcome_covers_all_topics_with_verified_broll_images():
    welcome_path = PROJECT_ROOT / 'web' / 'src' / 'components' / 'XiaoliWelcome.tsx'
    text = welcome_path.read_text(encoding='utf-8')
    broll_dir = PROJECT_ROOT / 'assets' / 'broll'
    for topic in list_topics(root=PROJECT_ROOT):
        assert f'{topic.id}:' in text, f'{topic.id} missing in XiaoliWelcome.tsx'
    images = re.findall(r"image:\s*'([^']+)'", text)
    assert len(images) == 8
    for slug in images:
        assert (broll_dir / f'{slug}.jpg').is_file(), f'missing broll image: {slug}.jpg'
