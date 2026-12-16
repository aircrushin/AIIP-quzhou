"""Conform the 17 clean shots, burn only the review subtitles, mux the two guide mixes."""
from pathlib import Path
from functools import lru_cache
import shutil,subprocess,json,sys
import cv2
import numpy as np
from PIL import Image,ImageDraw,ImageFont
from cut import *

review=version/'quyouli-v2.mp4'
kminus=version/'quyouli-v2-no-dialogue.mp4'
base=['ffmpeg','-hide_banner','-nostdin','-v','error','-y']
photo_credit=('水亭门日景 © Zhangzhugang / 2017年灯会 © Yxh1433 — Wikimedia Commons, CC BY-SA 4.0; '
    'cropping, grading and compositing. Sources and changes: CREDITS.')

def inspect_mp4(p):
    return json.loads(subprocess.check_output(['ffprobe','-v','error','-show_streams','-show_format','-of','json',str(p)]))

def conform():
    paths=[]
    for i,(a,b) in enumerate(frames,1):
        shot=clip(i);s=inspect_mp4(shot)['streams'];v=s[0]
        assert len(s)==1 and (int(v['nb_frames']),v['width'],v['height'],v['r_frame_rate'])==(b-a,1920,1080,'25/1'),shot
        paths.append("file '../../"+shot.as_posix()+"'\n")
    cuts=edit/'join.ffconcat';cuts.write_text('ffconcat version 1.0\n'+''.join(paths),encoding='utf-8')
    subprocess.run(base+['-f','concat','-safe','0','-i',str(cuts),'-c:v','copy','-an','-movflags','+faststart',str(edit/'clean.mp4')],check=True)
    shutil.copyfile(srt,version/'subtitles_zh.srt')

def caption_overlay(txt):
    font=ImageFont.truetype('/System/Library/Fonts/Supplemental/Songti.ttc',56,index=0)
    w=round(font.getlength(txt))+106;h=120
    assert w<1740,txt
    a=Image.new('RGBA',(w,h));d=ImageDraw.Draw(a)
    d.rounded_rectangle((4,12,w-5,h-10),radius=18,fill=(6,22,23,155))
    d.text((w//2,h//2-2),txt,font=font,anchor='mm',fill=(255,251,232,255),stroke_width=2,stroke_fill=(14,23,23,255))
    pix=np.asarray(a).astype(np.uint16);alpha=pix[:,:,3:4];return (1920-w)//2,900,pix[:,:,2::-1]*alpha,255-alpha

def burn():
    filters={};seen=set()
    for n,a,b,who,txt in cues:
        tile=caption_overlay(txt)
        for j in range(a,b):
            assert j not in filters;filters[j]=(n,tile)
    v=cv2.VideoCapture(str(edit/'clean.mp4'));assert v.isOpened()
    cmd=base+['-f','rawvideo','-pix_fmt','bgr24','-s','1920x1080','-framerate','25','-i','pipe:0','-an','-vf','scale=out_color_matrix=bt709:out_range=tv,format=yuv420p','-c:v','libx264','-crf','17','-threads','5','-preset','veryfast','-colorspace','bt709','-color_primaries','bt709','-color_trc','bt709','-movflags','+faststart',str(edit/'review-picture.mp4')]
    with subprocess.Popen(cmd,stdin=subprocess.PIPE) as e:
        for j in range(1500):
            ok,img=v.read();assert ok,j
            if j in filters:
                n,(x,y,rgb,ainv)=filters[j];seen.add(n);h,w=rgb.shape[:2];p=img[y:y+h,x:x+w];p[:]=((p.astype(np.uint16)*ainv+rgb+127)//255).astype('uint8')
            e.stdin.write(img.tobytes())
        e.stdin.close();assert e.wait()==0
    assert not v.read()[0] and len(seen)==19
    v.release()

def mux():
    for dst,wav,af,version in [(review,'guide','loudnorm=I=-14.4:LRA=10:TP=-2.0','V2 画外音剪辑 · 双人节奏试配'),(kminus,'live','volume=7.0dB','V2 配音练习 · 只含音乐和音效')]:
        tmp=edit/dst.name
        subprocess.run(base+['-i',str(edit/'review-picture.mp4'),'-i',str(work/(wav+'.wav')),'-map','0:v:0','-map','1:a:0','-c:v','copy','-af',af+',aresample=48000,apad=whole_dur=60,atrim=end=60','-c:a','aac','-b:a','224k','-ar','48000','-map_metadata','-1','-metadata','title=衢有礼 · 这一手，你先｜'+version,'-metadata','comment=AI 数字人辅助生成 · 动态分镜。'+photo_credit,'-t','60','-movflags','+faststart',str(tmp)],check=True)
        tmp.replace(dst)
        print(dst,'MB',round(dst.stat().st_size/1e6,2))

def check():
    videos=[]
    for p in (review,kminus):
        obj=inspect_mp4(p);v,a=obj['streams'];assert v['codec_type']=='video' and a['codec_type']=='audio'
        assert (v['width'],v['height'],v['r_frame_rate'],int(v['nb_frames']),a['sample_rate'],a['channels'])==(1920,1080,'25/1',1500,'48000',2)
        assert abs(float(obj['format']['duration'])-60)<.003 and abs(float(a['duration'])-60)<.003
        data=subprocess.run(['ffmpeg','-v','info','-nostdin','-i',str(p),'-vf','blackdetect=d=0.12:pic_th=0.995:pix_th=0.06','-af','loudnorm=print_format=json','-f','null','-'],check=True,capture_output=True,text=True).stderr
        m=json.JSONDecoder().raw_decode(data[data.rfind('{'):])[0];black=[s for s in data.splitlines() if 'black_start:' in s];assert not black,black
        assert float(m['input_tp'])<0.0
        videos.append(subprocess.check_output(['ffmpeg','-v','error','-i',str(p),'-map','0:v','-c:v','copy','-f','hash','-hash','sha256','-']))
        print(p,'1500 frames; no black interval >=120ms; LUFS',m['input_i'],'true peak',m['input_tp'],'dBTP')
    assert videos[0]==videos[1]
    samples=[1.5,6.92,10.72,16.12,19.7,24.5,26.49,28.95,32.81,38.58,40.3,42.79,45.57,48.7,53.86,55.72,56.8,58.93]
    sheet=Image.new('RGB',(1260,236*6),'#0e292b');v=cv2.VideoCapture(str(review))
    for n,at in enumerate(samples):
        v.set(cv2.CAP_PROP_POS_FRAMES,round(at*25));ok,img=v.read();assert ok
        tile=Image.fromarray(cv2.cvtColor(img,cv2.COLOR_BGR2RGB));sheet.paste(tile.resize((420,236),1),(420*(n%3),236*(n//3)))
    v.release();sheet.save(edit/'film-check.jpg',quality=92,subsampling=0)
    print('Identical picture stream; spot sheet ready.')

if __name__=='__main__':
    if len(sys.argv)==1:conform();burn();mux()
    check()
