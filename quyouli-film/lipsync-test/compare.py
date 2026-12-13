"""Two real-time 3-second comparisons built from the five decoded trial clips.

Run with python3 -IB quyouli-film/lipsync-test/compare.py after finish_trial.py.
"""
from pathlib import Path
import hashlib
import json
import runpy
import subprocess

import cv2
import numpy as np
import soundfile as sf
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
trial = runpy.run_path(str(HERE/'finish_trial.py'))
WORK, OUT = trial['WORK'], trial['OUT']
N = trial['N']
source = trial['t']['SOUND']
movie = OUT/'quyouli-lipsync-comparison.mp4'
cols = [60, 668, 1276]
rounds = [
    (['original', 'wav', 'ed'], ['原片 · 仅配音', 'Wav2Lip GAN', 'EDTalk'], '模型对照'),
    (['wav', 'wav-native', 'wav-native-d2'], ['默认设置', '原版频谱', '原版频谱 · 口型晚两帧'], 'Wav2Lip GAN  ·  频谱与调时'),
]
fonts = Path('/System/Library/Fonts/Supplemental')


def cjk(pt, index=1):
    return ImageFont.truetype(str(fonts/'Songti.ttc'),pt,index=index)


def latin(pt):
    return ImageFont.truetype(str(fonts/'Arial Bold.ttf'),pt)


def template(r):
    canvas = Image.new('RGB',(1920,1080),'#10292b')
    draw = ImageDraw.Draw(canvas)
    cream, gold, sea = '#fff5e5', '#e5c18a', '#c7ded9'
    _,titles,heading = rounds[r]
    draw.text((60,52),'衢有礼',fill=gold,font=cjk(48,0),anchor='lm')
    draw.line((235,32,235,74), fill='#759390', width=2)
    draw.text((259,52),'「我那个，双倍辣！」',font=cjk(42),fill=cream,anchor='lm')
    draw.text((1860,52),heading,font=cjk(36),fill=cream,anchor='rm')
    width=draw.textlength(heading,font=cjk(36))
    draw.text((1828-width,53),f'0{r+1} / 02',font=latin(29),fill=gold,anchor='rm')
    draw.line((60,100,1859,100),fill='#55726e',width=2)
    for x,label in zip(cols,titles):
        font = latin(40) if label.isascii() else cjk(40,0)
        assert draw.textlength(label,font=font) < 574
        draw.text((x+292,144),label,font=font,fill=cream,anchor='mm')
    draw.text((60,1035),'下排为口周放大  ·  原速回放',fill=sea,font=cjk(29),anchor='lm')
    draw.text((960,1035),'AI 口型试样  /  仅供内部评估',fill=sea,font=cjk(28),anchor='mm')
    draw.text((1860,1036),'25 FPS     /     3.00 s',fill=gold,font=latin(26),anchor='rm')
    return cv2.cvtColor(np.asarray(canvas),cv2.COLOR_RGB2BGR)


def images(frame, i):
    cx,cy,_ = trial['centers'][i]
    face = cv2.resize(frame[105:525,164:602],(584,560),interpolation=cv2.INTER_CUBIC)
    jaw = cv2.getRectSubPix(frame,(146,60),(cx,cy+3.))
    mouth = cv2.resize(jaw,(584,240),interpolation=cv2.INTER_CUBIC)
    return face,mouth


def timeline():
    for r,(keys,_,_) in enumerate(rounds):
        bg=template(r)
        for i,row in trial['decoded'](keys):
            fr = bg.copy()
            for x, frame in zip(cols,row):
                fr[184:744,x:x+584],fr[752:992,x:x+584]=images(frame,i)
            yield fr


def probe(file, frames, width, height):
    streams=json.loads(subprocess.check_output(['ffprobe','-v','error','-show_streams','-of','json',str(file)]))['streams']
    v,a=streams
    assert (v['codec_name'],v['width'],v['height'],int(v['nb_frames']),v['avg_frame_rate'])==('h264',width,height,frames,'25/1')
    assert (a['codec_name'],a['sample_rate'],a['channels']) == ('aac','48000',1)
    assert all(float(x['start_time'])==0 and abs(float(x['duration'])-frames/25)<.0001 for x in streams)
    raw=subprocess.check_output(['ffmpeg','-v','error','-i',str(file),'-map','0:a:0','-f','s16le','-'])
    samples=np.frombuffer(raw,dtype='<i2')[:frames*1920]
    assert len(samples)==frames*1920
    print(file.name,frames,'frames',v['duration'],'s',len(samples),'PCM samples after trim')
    return samples


def check(pcm):
    standalone=[probe(trial['path'](key),N,768,1024) for key in trial['FILENAMES']]
    assert all(np.array_equal(track,standalone[0]) for track in standalone)
    track=probe(movie,2*N,1920,1080)
    corr=[float(np.corrcoef(a,pcm)[0,1]) for a in np.split(track,2)]
    assert min(corr)>.99, corr
    video=cv2.VideoCapture(str(movie))
    errors=[]
    for r,(keys,_,_) in enumerate(rounds):
        for i, row in trial['decoded'](keys):
            ok,screen=video.read()
            assert ok
            for x,frame in zip(cols,row):
                face,mouth=images(frame,i)
                for expected,actual in [(face,screen[184:744,x:x+584]),(mouth,screen[752:992,x:x+584])]:
                    errors.append(float(cv2.absdiff(actual,expected).mean()))
            if (r,i) in [(0,53),(1,46)]:
                cv2.imwrite(str(WORK/f'comparison-{r}.jpg'),cv2.resize(screen,(1280,720),interpolation=cv2.INTER_AREA),[cv2.IMWRITE_JPEG_QUALITY,96])
    assert not video.read()[0]
    video.release()
    assert len(errors)==900 and max(errors)<5,(len(errors),max(errors))
    report={'source':'cross_validated','confidence':.98,'note':'Local stream, timing and frame validation only. Not a quality score.',
            'samples_per_round':len(pcm),'decoded_pcm_sha256_3s':hashlib.sha256(standalone[0].tobytes()).hexdigest(),
            'round_pcm_correlations':corr,'crop_checks':len(errors),'max_crop_mae_255':max(errors),
            'models':{k:json.loads((WORK/f'{k}-stats.json').read_text()) for k in trial['EXPERIMENTS']},
            'composite_encode_seconds':json.loads((WORK/'encoding.json').read_text())}
    (OUT/'measurements.json').write_text(json.dumps(report,indent=2))
    print('audio correlation:',corr,'regions checked:',len(errors),'max mean absolute error:',round(max(errors),3),'file bytes:',movie.stat().st_size)


if __name__=='__main__':
    pcm,sr=sf.read(source,dtype='int16')
    assert sr==48000 and len(pcm)==144000
    doubled=WORK/'line-twice.wav'
    sf.write(doubled,np.tile(pcm,2),sr,subtype='PCM_16')
    trial['t']['encode'](movie,timeline(),shape=(1920,1080),audio=doubled,n=2*N)
    check(pcm)
