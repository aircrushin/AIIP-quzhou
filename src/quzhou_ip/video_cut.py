"""Non-destructive cuts of an existing studio render, in source milliseconds."""

import json
import re
import subprocess
import tempfile
import uuid
from fractions import Fraction
from pathlib import Path


def _srt_timestamp(ms: int) -> str:
    return f'{ms // 3600000:02}:{ms // 60000 % 60:02}:{ms // 1000 % 60:02},{ms % 1000:03}'


def _cut_subtitles(text: str, ranges: list[tuple[int, int]]) -> str:
    def milliseconds(stamp: str) -> int:
        h, m, s, ms = map(int, re.split('[:,]', stamp))
        return ((h * 60 + m) * 60 + s) * 1000 + ms

    cues = []
    for block in re.split(r'\n[ \t]*\n', text.strip()):
        match = re.search(r'^(\d+:\d+:\d+,\d+) --> (\d+:\d+:\d+,\d+)[^\n]*\n(.+)', block, re.M | re.S)
        if match:
            a, b, line = match.groups()
            cues.append((milliseconds(a), milliseconds(b), line))
    offset = 0
    result = []
    for start, end in ranges:
        for a, b, line in cues:
            lo, hi = max(a, start), min(b, end)
            if lo < hi:
                result.append(f'{len(result)+1}\n{_srt_timestamp(offset+lo-start)} --> '
                              f'{_srt_timestamp(offset+hi-start)}\n{line}\n')
        offset += end - start
    return '\n'.join(result)


def validate_ranges(ranges: object, duration_ms: int) -> list[tuple[int, int]]:
    if not isinstance(ranges, list) or not 1 <= len(ranges) <= 32:
        raise ValueError('请保留 1 至 32 个片段。')
    result = []
    last = 0
    for span in ranges:
        if not isinstance(span, list) or len(span) != 2 or any(type(n) is not int for n in span):
            raise ValueError('剪切时间必须是整数毫秒。')
        start, end = span
        # Browser media duration can include a short AAC tail.
        if start < last or end > duration_ms + 100 or min(duration_ms, end) - start < 200:
            raise ValueError('片段不能重叠或超出原片，每段至少保留 0.2 秒。')
        last = min(duration_ms, end)
        result.append((start, last))
    return result


def export_cut(root: Path, payload: dict) -> Path:
    campaign, platform = payload.get('campaign_id'), payload.get('platform')
    if not all(isinstance(key, str) and re.fullmatch(r'[\w-]{1,160}', key) for key in (campaign, platform)):
        raise ValueError('请选择已有作品和平台。')
    output = (root / 'output').resolve()
    source = output / campaign / 'media' / platform / f'{platform}_final.mp4'
    if source.resolve() != source or not source.is_file():
        raise ValueError('找不到原片，请重新打开作品。')
    try:
        probe = subprocess.run([
            'ffprobe', '-v', 'error', '-show_entries', 'stream=codec_type,duration,avg_frame_rate',
            '-of', 'json', str(source),
        ], check=True, capture_output=True, timeout=20)
        streams = json.loads(probe.stdout)['streams']
        video = next(s for s in streams if s['codec_type'] == 'video')
        audio = any(s['codec_type'] == 'audio' for s in streams)
        subtitles = any(s['codec_type'] == 'subtitle' for s in streams)
        duration = round(float(video['duration']) * 1000)
        fps = float(Fraction(video['avg_frame_rate']))
        if fps <= 0:
            raise ValueError('无效帧率')
    except (OSError, subprocess.SubprocessError, KeyError, ValueError, ZeroDivisionError, StopIteration) as exc:
        raise RuntimeError('无法读取原片，请检查视频和本机 ffprobe。') from exc

    ranges = validate_ranges(payload.get('ranges'), duration)
    filters, inputs, snapped = [], [], []
    for i, (start, end) in enumerate(ranges):
        # Studio renders are constant frame rate. Snap both streams to the same
        # frame edges so repeated cuts do not accumulate fractional-frame drift.
        first, stop = (round(t * fps / 1000) for t in (start, end))
        if stop <= first:
            raise ValueError('片段不足一帧，请扩大裁剪范围。')
        snapped.append((round(first * 1000 / fps), round(stop * 1000 / fps)))
        filters.append(f'[0:v:0]trim=start_frame={first}:end_frame={stop},setpts=PTS-STARTPTS[v{i}]')
        inputs.append(f'[v{i}]')
        if audio:
            filters.append(f'[0:a:0]atrim=start={first/fps:.8f}:end={stop/fps:.8f},asetpts=PTS-STARTPTS[a{i}]')
            inputs.append(f'[a{i}]')
    filters.append(''.join(inputs) + f'concat=n={len(ranges)}:v=1:a={int(audio)}[v]' + ('[a]' if audio else ''))
    dest = source.with_name(f'{platform}_cut_{uuid.uuid4().hex[:12]}.mp4')
    try:
        with tempfile.TemporaryDirectory(dir=source.parent) as folder:
            tmp = Path(folder) / 'cut.mp4'
            subtitle_path = Path(folder) / 'cut.srt'
            subtitle_args = []
            if subtitles:
                extracted = subprocess.run([
                    'ffmpeg', '-nostdin', '-v', 'error', '-i', str(source), '-map', '0:s:0', '-f', 'srt', '-',
                ], check=True, capture_output=True, encoding='utf-8', timeout=30)
                cut_text = _cut_subtitles(extracted.stdout, snapped)
                if cut_text:
                    subtitle_path.write_text(cut_text, encoding='utf-8')
                    subtitle_args = ['-i', str(subtitle_path)]
            subprocess.run([
                'ffmpeg', '-nostdin', '-v', 'error', '-i', str(source), *subtitle_args,
                '-filter_complex', ';'.join(filters),
                '-map', '[v]', *(['-map', '[a]', '-c:a', 'aac', '-b:a', '192k'] if audio else []),
                *(['-map', '1:s:0', '-c:s', 'mov_text'] if subtitle_args else []),
                '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '17', '-pix_fmt', 'yuv420p',
                '-movflags', '+faststart', str(tmp),
            ], check=True, capture_output=True, timeout=600)
            tmp.replace(dest)
    except (OSError, subprocess.SubprocessError) as exc:
        raise RuntimeError('剪切导出失败，请检查本机 FFmpeg 和可用磁盘空间。原片未修改。') from exc
    return dest
