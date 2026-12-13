import json
import shutil
import subprocess

import pytest

from quzhou_ip.config_loader import PROJECT_ROOT
from quzhou_ip.storyboard import BoardRequest, ServiceError, split_lines, update_board


@pytest.fixture
def project(tmp_path):
    for folder in ['config', 'assets']:
        (tmp_path / folder).symlink_to(PROJECT_ROOT / folder, target_is_directory=True)
    campaign = tmp_path / 'output' / 'demo'
    campaign.mkdir(parents=True)
    script = {'title': '小礼逛古城', 'spoken_script': '今天我带你去水亭门看一看古城的夜色。沿着城墙散散步，再去尝尝烤饼。',
              'resolution': '1080x1920'}
    (campaign / 'campaign_pack.json').write_text(json.dumps({'scripts': {'douyin': script}}))
    return tmp_path


def command(op, rev, index=0, **kwargs):
    return BoardRequest(campaign_id='demo', platform='douyin', operation=op, revision=rev, index=index, **kwargs)


edit = dict(text='小礼带你逛水亭门。', action='action_explain', scene='shuitingmen_gate')


def test_draft_locks_and_revisions(project):
    update_board(command('save', 0, edit=edit), project)
    update_board(command('lock', 1), project)
    with pytest.raises(ServiceError, match='锁定'):
        update_board(command('preview', 2, edit=edit), project)
    with pytest.raises(ServiceError, match='已更新'):
        update_board(command('unlock', 1), project)
    update_board(command('unlock', 2), project)
    with pytest.raises(ServiceError, match='素材库'):
        update_board(command('save', 3, edit={**edit, 'scene': 'missing'}), project)
    with pytest.raises(ServiceError, match='配音密钥'):
        update_board(command('speech', 3, edit=edit), project)
    with pytest.raises(ServiceError, match='生成所有'):
        update_board(command('join', 3), project)


def test_split():
    text = '小礼，' * 50 + '你好！'
    lines = split_lines(text)
    assert ''.join(lines) == text
    assert max(map(len, lines)) <= 40


@pytest.mark.skipif(not shutil.which('ffmpeg') or not shutil.which('ffprobe'), reason='needs FFmpeg')
def test_local_render_preserves_other_shots(project):
    directory = project / 'output/demo/media/douyin/storyboard'
    def board():
        return json.loads((directory / 'board.json').read_text(encoding='utf-8'))
    update_board(command('fill', 0), project)
    before = board()['shots']
    assert len(before) == 2
    first = (directory / before[0]['clip']).read_bytes()
    update_board(command('lock', 1), project)
    update_board(command('preview', 2, 1, edit=edit), project)
    after = board()['shots']
    assert after[0] == {**before[0], 'locked': True}
    assert after[1]['clip'] != before[1]['clip']
    assert first == (directory / after[0]['clip']).read_bytes()
    update_board(command('join', 3), project)
    movie = directory / board()['movie']
    assert float(subprocess.check_output(['ffprobe', '-v', 'error', '-show_entries', 'format=duration',
                                          '-of', 'csv=p=0', str(movie)])) >= 6
    update_board(command('save', 4, 1, edit=edit), project)
    assert not board()['movie'] and not board()['shots'][1]['clip']
