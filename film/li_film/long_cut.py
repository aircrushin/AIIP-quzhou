"""Build an extended cut from the approved 60-second mix and two closed-GOP edits.
No changes to the short master. Each render uses its own scratch directory.
"""
import json
import math
from pathlib import Path
import shutil
import subprocess as sp
import tempfile
import time
import numpy as np
import soundfile as sf
from scipy import signal
import score as music
from scenes import render as short_frame
from studio_insert import (SRC,OUT,MNAME,EX,WORK,DELIVERY,FPS,SPLICE,INSERT,LINES,
                           TOTAL,IN_FRAMES,render_insert,extended_srt)

R=music.R
sample=music.samples
LEFT,RIGHT=1120,1168
CUT=round(SPLICE*FPS)


def mix(dest):
    old,sr=sf.read(WORK/'mix.wav',dtype='float32',always_2d=True)
    assert sr==R and old.shape==(60*R,2)
    # Keep the incoming/outgoing performances and sync points, including the
    # six-platform downbeat. The new orchestration overlaps only music tails.
    offset=.64
    length=INSERT+2*offset
    L=sample(length)
    music.N=L
    music.inst=np.zeros((L,2));music.air=np.zeros((L,2));music.fx=np.zeros((L,2))
    music.rng=np.random.default_rng(1042)
    chords=[(38,45,54,64),(35,42,54,62),(31,43,50,59),(33,45,52,62),
            (38,45,54,64),(35,47,54,62),(31,43,50,59),(33,45,52,62)]
    motif=[(50,62,66,69),(59,66,64,62),(55,62,69,71),(57,64,69,62),
           (50,57,64,66),(59,66,69,64),(55,62,71,69),(57,64,69,76)]
    for j,chord in enumerate(chords):
        b=offset+j*3.2
        music.ensemble(b,chord,3.12,-29)
        for k,n in enumerate(motif[j]):
            music.pluck(b+[0,.8,1.6,2.8][k],n,-18.6 if k in (0,2) else -21,(-1)**k*.26,glass=k==3)
        music.drum(b,-18 if j in (0,4,6) else -24)
    for t,pan in [(4.48,-.31),(6.92,.24),(7.75,-.23),(10.16,-.10),(12.8,.16),(21.18,-.14)]:
        music.stone(offset+t,-22,pan)
    for t,d,db in [(0,1,-39),(3.52,.75,-41),(5.6,.8,-42),(8.96,.8,-40),(12.8,1.25,-38),
                   (17.6,1.15,-39),(20.12,2.2,-36),(21.15,.95,-39),(25.52,1.33,-37)]:
        music.sweep(t+offset,d,145,2300,db)
    score=music.norm(music.air+music.inst+.20*music.room(music.inst,2.0),-26.5)
    effects=music.norm(music.fx+.15*music.room(music.fx,1.45,160,4750),-34.1)
    vox=np.zeros(L);presence=np.zeros(L)
    for i,(start,end,_) in enumerate(LINES):
        x,rate=sf.read(EX/'takes'/f'studio_{i:02d}.wav')
        g=math.gcd(rate,R);x=signal.resample_poly(x,R//g,rate//g)
        room=sample(end-start)-sample(.015)
        if len(x)>room:
            rateup=min(1.12,len(x)/room*1.012)
            x=music.ff(['-f','f32le','-ar',str(R),'-ac','1','-i','pipe:0','-af',f'atempo={rateup:.6f}'],x.astype('<f4').tobytes()).astype(float)
        assert len(x)<=room+sample(.03),(i,len(x),room)
        x=music.filt(x,92,'highpass',3)
        x+=.045*music.filt(x,[1900,3800],'bandpass')
        x=music.fade(x,.009,.024);x=music.norm(x,-19.2)
        x=music.norm(.81*np.tanh(x/.81),-18.95)
        a=sample(offset+start);b=a+len(x);vox[a:b]+=x
        startfade=sample(.135);endfade=sample(.32)
        env=np.ones(len(x)+startfade+endfade);music.fade(env,.135,.32)
        np.maximum(presence[a-startfade:b+endfade],env,out=presence[a-startfade:b+endfade])
    vox=np.column_stack([vox,vox]);vox+=.026*music.room(vox,.8,390,4200)
    bed=score*(1-.218*presence[:,None])+effects
    block=.89*np.tanh((bed+vox)*1.185/.89)
    # Two equal-power joins finish just ahead of musical attacks at 46.4s and 72s.
    head=sample(SPLICE);delta=sample(INSERT);start=head-sample(offset)
    master=np.zeros((len(old)+delta,2));master[:head]=old[:head];master[head+delta:]=old[head:]
    fade=sample(.26);theta=np.linspace(0,np.pi/2,fade)[:,None]
    master[head-fade:head]*=np.cos(theta)
    block[:sample(offset)-fade]=0;block[sample(offset)-fade:sample(offset)]*=np.sin(theta)
    master[head+delta-fade:head+delta]=old[head-fade:head]*np.sin(theta)
    block[sample(offset)+delta-fade:sample(offset)+delta]*=np.cos(theta);block[sample(offset)+delta:]=0
    master[start:start+L]+=block
    assert np.max(abs(master))<.96 and len(master)==round(TOTAL*R/FPS)
    sf.write(dest,master,R,subtype='FLOAT')
    for name,v in [('short mix',old),('insert',master[head:head+delta]),('long mix',master)]:
        print(name,'rms/peak dB',np.round(20*np.log10([music.rms(v),np.max(np.abs(v))]),2),flush=True)


def probe(path):
    return json.loads(sp.check_output(['ffprobe','-loglevel','error','-show_streams','-of','json',str(path)]))['streams']


def ff(*args):
    sp.run(['ffmpeg','-nostdin','-v','error','-xerror',*map(str,args)],check=True)


def body(path):
    cmd=['ffmpeg','-hide_banner','-v','error','-f','rawvideo','-s','1920x1080','-pixel_format','bgr24','-framerate','25','-i','pipe:0',
         '-vf','scale=iw:ih:in_range=pc:out_range=tv:out_color_matrix=bt709:flags=bicubic+accurate_rnd,format=yuv420p,setsar=1',
         '-color_primaries','bt709','-colorspace','bt709','-color_trc','bt709','-color_range','tv',
         '-c:v','libx264','-preset','medium','-profile:v','high','-level:v','4.1','-threads','4','-g','50','-crf','15.5',
         '-maxrate','22M','-bufsize','33M','-video_track_timescale','12800','-an',str(path)]
    now=time.monotonic()
    with sp.Popen(cmd,stdin=sp.PIPE) as enc:
        for i in range(LEFT,RIGHT+IN_FRAMES):
            if i<CUT: a=short_frame(i/FPS)
            elif i<CUT+IN_FRAMES:a=render_insert(i-CUT)
            else:a=short_frame((i-IN_FRAMES)/FPS)
            assert a.dtype==np.uint8 and a.shape==(1080,1920,3)
            enc.stdin.write(memoryview(np.ascontiguousarray(a)))
            if (i-LEFT+1)%160==0:print(i-LEFT+1,'of 688',round(time.monotonic()-now,1),'s',flush=True)
        enc.stdin.close()
        if enc.wait():raise RuntimeError('video encode')


def assemble(d):
    cliplist='ffconcat version 1.0\n'
    for name,frames in [('opening',LEFT),('insert',RIGHT-LEFT+IN_FRAMES),('closing',1500-RIGHT)]:
        s=probe(d/(name+'.mp4'))[0];print(name,s['nb_frames'],s['duration'],s['start_time'],flush=True)
        assert int(s['nb_frames'])==frames and abs(float(s['duration'])-frames/FPS)<.002
        assert s['time_base']=='1/12800' and s['start_time']=='0.000000'
        cliplist+=f'file {name}.mp4\nduration {frames/FPS:.3f}\n'
    (d/'cut.ffconcat').write_text(cliplist)
    tmp=d/'long.mp4'
    ff('-f','concat','-safe','1','-i',d/'cut.ffconcat','-i',d/'mix-ext.wav','-map','0:v:0','-map','1:a:0',
       '-c:v','copy','-c:a','aac','-b:a','256k','-ar','48000','-ac','2','-movflags','+faststart',
       '-metadata','title=衢有礼 · 一揖入衢州｜工作台加长版',
       '-metadata','comment=含 AI 合成形象、原片语音及本地合成旁白。工作台根据项目截图与已有样片制作操作示意，详见随片署名。',tmp)
    v,a=probe(tmp);assert int(v['nb_frames'])==TOTAL and float(v['duration'])==TOTAL/FPS
    assert abs(float(a['duration'])-TOTAL/FPS)<.025 and float(a['start_time'])==float(v['start_time'])==0
    # Demand continuous display timestamps through both GOP joins, not just a container duration.
    raw=sp.check_output(['ffprobe','-v','error','-select_streams','v','-show_entries','packet=pts','-of','csv=p=0',str(tmp)])
    stamps=sorted(int(q.split(b',')[0]) for q in raw.splitlines() if q.strip())
    assert stamps==list(range(0,TOTAL*512,512)),(stamps[:2],stamps[-2:])
    ff('-i',tmp,'-f','null','-')
    OUT.mkdir(exist_ok=True,parents=True)
    if (OUT/MNAME).exists():raise FileExistsError(OUT/MNAME)
    tmp.rename(OUT/MNAME)
    (OUT/'加长版_对白与旁白.srt').write_text(extended_srt(),encoding='utf-8-sig')
    credits=(DELIVERY/'随片素材署名.md').read_text().replace('**放映**：60 秒','**放映**：85.60 秒').replace('｜随片素材署名','｜工作台加长版 · 随片素材署名').replace('PNG 可作开场等待画面。','开场封面沿用 60 秒版。')
    credits+='''\n## 工作台加长段（00:46.40–01:12.00）\n\n- 工作台操作示意以提交包的《Web运营工坊界面预览》截图、原抖音成片、项目照片制作。点击、放大和字幕为后期合成，并非现场录屏或耗时测试。\n- 右侧本机样片取自同题的 `local_preview` 历史批次 `20261213_153258_ancient_city_night`。Mac 预览采用内置模板、系统配音与动作素材合成，不等同于逐字口型生成。无需密钥和零云端调用费仅指该本地预览路径，不包括设备、电力、云端生成或分发服务。\n- 换景示意见同批次第 22.119–25.678 秒的原配音波形与字幕，例示改画面时保留音轨与字幕。使用项目照片 [Quzhou chengqiang 9454](https://commons.wikimedia.org/wiki/File:Quzhou_chengqiang_9454.jpg)，Doctoroftcm，[CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0/)，在本地样片中裁切、缩放展示。\n- 新增八句幕后解说使用 [MeloTTS](https://github.com/myshell-ai/MeloTTS) 中文模型与 sherpa-onnx 在本机合成。过渡音乐、点击和拨弦音效单独编配。\n'''
    (OUT/'加长版_素材署名与说明.md').write_text(credits,encoding='utf-8')
    print('READY',OUT/MNAME,(OUT/MNAME).stat().st_size,flush=True)

if __name__=='__main__':
    if (OUT/MNAME).exists():raise FileExistsError(OUT/MNAME)
    d=Path(tempfile.mkdtemp(prefix='master-',dir=EX));print('intermediates',d,flush=True)
    ff('-i',SRC,'-map','0:v:0','-c:v','copy','-frames:v',LEFT,'-an',d/'opening.mp4')
    ff('-ss',RIGHT/FPS,'-i',SRC,'-map','0:v:0','-c:v','copy','-an',d/'closing.mp4')
    for name,expected in [('opening',LEFT),('closing',1500-RIGHT)]:
        raw=probe(d/(name+'.mp4'))[0];print(name,raw['nb_frames'],raw['duration'],flush=True)
        assert int(raw['nb_frames'])==expected
    mix(d/'mix-ext.wav');body(d/'insert.mp4');assemble(d)
