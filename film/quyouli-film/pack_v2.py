"""Collect only the verified V2 shots and their reusable sound and artwork."""
from pathlib import Path
from zipfile import ZipFile, ZIP_STORED, ZIP_DEFLATED
import hashlib, json, subprocess
import soundfile as sf
from cut import version, clip, pkg, tracks, extras, frames, lines, sfx, timecode, cues

notes = [
    '水亭门、空盘、棋罐。01.36 秒切入小礼的原始作揖动作。',
    '棋子簪、摊掌、棋罐。小礼的自我介绍为画外音。',
    '乘车提醒。11.44 秒切回小礼听游客说要走。',
    '伸手挽留，切到辣椒。17.28 秒小礼摊手等游客回答。',
    '承接摊手，19.60 秒切回面坯。',
    '第一份加葱，保留撒葱音效。',
    '第二份是双辣纸袋，两枚辣椒先后出现。',
    '递出多葱袋。29.84 秒切回小礼听游客问棋局。',
    '把棋子交给游客。黑子放大转场，与下一段连续。',
    '同一颗黑子转入水亭门夜景，出现一年后字卡。',
    '游客比出二，再次点单。',
    '多葱纸袋入画，先听见小礼的声音。',
    '小礼听游客接话，原片从敛笑过渡到微笑。',
    '两个纸袋和一颗黑子。',
    '水亭门夜景接引荐手势，台词在画外。',
    '第 56.00 秒落子，时间线 00:00:56:00。',
    '保留三秒片尾，只听见音乐余韵和环境声。',
]

def pack():
    assert len(notes)==len(frames)==17
    files={}
    def take(src,name):
        assert src.is_file() and not src.is_symlink() and name not in files,src
        assert '..' not in Path(name).parts and not name.startswith('/')
        files[name]=src
    timeline=['《这一手，你先》V2｜时:分:秒:帧，25 fps，右侧出点不含该帧。','']
    for i,(a,b) in enumerate(frames,1):
        f=clip(i)
        v=json.loads(subprocess.check_output(['ffprobe','-v','error','-show_streams','-of','json',str(f)]))['streams']
        assert len(v)==1 and v[0]['codec_type']=='video'
        assert (int(v[0]['nb_frames']), v[0]['width'], v[0]['height'],v[0]['r_frame_rate'])==(b-a,1920,1080,'25/1'),f
        take(f,f.relative_to(version).as_posix())
        timeline.extend([f'{timecode(a)} — {timecode(b)}  {f.stem}  ({b-a} 帧)',notes[i-1]])
        for _,s,e,who,txt in cues:
            if a <= s < b:timeline.append(f'    {timecode(s)}  {who}：{txt}')
        timeline.append('')
    for p,ext,count in [(tracks,'wav',4),(lines,'wav',19),(sfx,'wav',11),(pkg/'03_透明素材','png',14)]:
        group=sorted(f for f in p.glob('*.'+ext) if not f.name.startswith('.'))
        assert len(group)==count,(p,len(group))
        for f in group:
            if ext=='wav':
                info=sf.info(f);assert info.samplerate==48000 and info.frames>0
                if p==tracks:assert info.frames==60*48000
            take(f,f.relative_to(pkg).as_posix())
    for f in ['录音单.csv','音效点位.csv']:take(extras/f,'04_制作单/'+f)
    for f,name in [('subtitles_zh.srt','小礼和游客.srt'),('contact.jpg','分镜总览.jpg'),('poster.jpg','片尾海报.jpg')]:take(version/f,name)
    take(Path('CREDITS'),'署名与使用说明.txt');take(Path('TREATMENT.md'),'04_制作单/创作说明.md')
    archive=version/'quyouli-v2-edit-kit.zip'
    if archive.exists():raise FileExistsError(f'保留现有文件：{archive}。需要重新打包时，请先另存该文件。')
    readme='''《这一手，你先》V2　画外音剪辑版　|　60 秒 · 1920 × 1080 · 25 帧/秒

在剪映、Premiere 或 Resolve 新建 25 fps 横屏时间线。把 01_分镜 中的 17 段视频按编号紧贴排列，不加转场，不改变速度。每段都没有音轨或对白字幕，已保留地名、道具文字和片尾字标。这 17 段是剪辑单元，单元内部包含切镜。

把 02_音轨 根目录的四份 WAV 分别放到四条音轨，开头全部对准 00:00:00:00。只要伴奏和音效时，静音第 01 和 02 条。另附的逐句试配及单条音效供替换，不要和混合轨重复叠放。导入根目录的 SRT 一次即可。外部已交付的两版 MP4 预览已经带字幕，不要再叠 SRT。

小礼所有台词均为画外音。正脸保留原动作；换配音时请参考 04_制作单/剪辑时间表.txt，避免把台词延伸到小礼正脸反应镜头上。第 56 秒第一次落子。

本包为可剪辑素材，并非专用软件的工程文件。语音为内部试配，正式展映前请换用有授权的配音，保留照片署名及许可，详见《署名与使用说明》。
'''
    with ZipFile(archive,'x') as z:
        z.writestr('先看这里.txt',readme)
        z.writestr('04_制作单/剪辑时间表.txt','\n'.join(timeline))
        for name,f in files.items():z.write(f,name,compress_type=ZIP_STORED if f.suffix in ('.mp4','.png','.jpg') else ZIP_DEFLATED)
    with ZipFile(archive) as z:
        assert z.testzip() is None
        assert len(z.namelist())==len(files)+2
        assert sum(p.endswith('.mp4') for p in z.namelist())==17
        for name,f in files.items():
            assert hashlib.sha256(z.read(name)).digest()==hashlib.sha256(f.read_bytes()).digest(),f
        print('V2 package:',archive,round(archive.stat().st_size/1e6,2),'MB;',len(z.namelist()),'files; CRC and source digests verified')
        print('17 V2 shots, 1500 frames, 4 WAV stems, 19 cue voices, 11 effects, 14 PNG layers, SRT and credits.')
if __name__=='__main__':pack()
