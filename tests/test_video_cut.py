import json
import shutil
import subprocess

import pytest

from quzhou_ip.video_cut import export_cut, validate_ranges


@pytest.mark.parametrize('ranges', [[], [[0, 199]], [[-1, 400]], [[0, 1200]], [[0, 600], [500, 900]],
                                    [[False, 800]], [[0, '400']], [[0, 500]] * 33])
def test_reject_bad_cuts(ranges):
    with pytest.raises(ValueError):
        validate_ranges(ranges, 1000)


@pytest.mark.skipif(not shutil.which('ffmpeg') or not shutil.which('ffprobe'), reason='requires FFmpeg')
@pytest.mark.parametrize('audio', [True, False])
def test_cut_disjoint_ranges(tmp_path, audio):
    source = tmp_path / 'output/sample/media/douyin/douyin_final.mp4'
    source.parent.mkdir(parents=True)
    subs = tmp_path / 'source.srt'
    subs.write_text('1\n00:00:00,200 --> 00:00:00,500\n开头\n\n'
                    '2\n00:00:01,000 --> 00:00:02,000\n移除这句\n\n'
                    '3\n00:00:02,400 --> 00:00:02,900\n结尾\n', encoding='utf-8')
    subprocess.run([
        'ffmpeg', '-v', 'error', '-f', 'lavfi', '-i',
        'color=red:s=64x64:d=1[r];color=green:s=64x64:d=1[g];color=blue:s=64x64:d=1[b];[r][g][b]concat=n=3:v=1:a=0',
        *(['-f', 'lavfi', '-i', 'sine=d=3'] if audio else []),
        '-i', str(subs), '-c:v', 'libx264', '-c:s', 'mov_text', str(source),
    ], check=True)
    before = source.read_bytes()
    result = export_cut(tmp_path, {'campaign_id': 'sample', 'platform': 'douyin',
                                   'ranges': [[400, 880], [2200, 2720]]})
    assert result != source and source.read_bytes() == before
    streams = json.loads(subprocess.check_output([
        'ffprobe', '-v', 'error', '-of', 'json', '-show_entries', 'stream=duration,codec_type', str(result),
    ]))['streams']
    assert [s['codec_type'] for s in streams] == (['video', 'audio', 'subtitle'] if audio else ['video', 'subtitle'])
    assert all(abs(float(s['duration']) - 1) < .04 for s in streams)
    text = subprocess.check_output([
        'ffmpeg', '-v', 'error', '-i', str(result), '-map', '0:s:0', '-f', 'srt', '-',
    ], text=True)
    assert '00:00:00,000 --> 00:00:00,100\n开头' in text
    assert '00:00:00,680 --> 00:00:01,000\n结尾' in text
    assert '移除这句' not in text
    frames = subprocess.check_output([
        'ffmpeg', '-v', 'error', '-i', str(result), '-vf', 'scale=1:1', '-pix_fmt', 'rgb24', '-f', 'rawvideo', '-',
    ])
    assert len(frames) == 25 * 3
    assert all(r > 200 and b < 50 for r, b in zip(frames[:36:3], frames[2:36:3]))
    assert all(b > 200 and r < 50 for r, b in zip(frames[36::3], frames[38::3]))
