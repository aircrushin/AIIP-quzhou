"""Decode the actual V2 movie and check the edit against the original lips and dialogue stem."""
from pathlib import Path
import hashlib, json, subprocess
import cv2
import numpy as np
import soundfile as sf
from PIL import Image,ImageDraw
from cut import edit,version,tracks,work,root,frames,clip,cues
from art import font

# Exclusive out frames. Source is a 768x1024 plate; keep its own expression and original cadence.
reactions = [(34,100,'zuoyi',12),(286,337,'idle',5),(432,490,'explain',26),
             (746,790,'recommend',24),(1100,1175,'idle',35),(1425,1500,'idle',22)]

def geometry(f,n):
    start,end,_,_=reactions[n]
    q=(f-start)/(end-start-1);q=q*q*(3-2*q)
    if n==0:
        q=(f-32)/68;q=q*q*(3-2*q)
        return 1154-46*q,332,1216+42*q
    return [(0,0,0),(1010-58*q,332,1490+48*q),(1085-49*q,332,1190+30*q),
            (1030+28*q,332,1395+29*q),(1054,332,1615+66*q),(1403,332,1383+33*q)][n]

def examine():
    cv2.setNumThreads(3)
    video=version/'quyouli-v2.mp4'
    voice,sr=sf.read(tracks/'01_小礼试配.wav');assert len(voice)==60*sr
    sound=np.max(np.abs(voice).reshape(1500,-1),axis=1)>1.e-4
    lines=np.zeros(1500,dtype=bool);on_screen=np.zeros(1500,dtype=bool)
    for _,a,b,who,_ in cues:
        if who=='小礼':lines[a:b]=True
    for a,b,_,_ in reactions:on_screen[a:b]=True
    assert not np.any((sound|lines)&on_screen)
    assert np.all(~sound|lines)
    srcs={k:cv2.VideoCapture(str(root/'assets/avatar/actions'/f'action_{k}_25fps.mp4')) for k in {v[2] for v in reactions}}
    marks={key:np.asarray(json.loads((work/key/'mouth.json').read_text())) for key in srcs}
    for key,first,last,top in [('explain',27,72,537),('recommend',17,78,479)]:
        assert np.all(marks[key][first:last,3]+20<top),key
    original=Path('quyouli-film.mp4')
    assert hashlib.sha256(original.read_bytes()).hexdigest().startswith('ecc78b843a1de3771642')
    assert hashlib.sha256(Path('quyouli-no-dialogue.mp4').read_bytes()).hexdigest().startswith('f9e264ff11a8415b8cb8')
    # Use the same audio samples for a fair comparison, allowing for AAC padding.
    oldsound=None
    for film in [original,video]:
        raw=subprocess.check_output(['ffmpeg','-nostdin','-v','error','-i',str(film),'-vn','-ac','1','-ar','48000','-f','f32le','pipe:1'])
        x=np.frombuffer(raw,'<f4')[:60*48000];assert len(x)==60*48000
        if oldsound is not None:
            print('Decoded audio correlation:',round(np.corrcoef(oldsound,x)[0,1],6));assert np.corrcoef(oldsound,x)[0,1]>.99
        oldsound=x
        peak=55.5+np.argmax(np.abs(x[2664000:2736000]))/48000
        assert abs(peak-56)<.04
    print('Landing',round(peak,5),'s; old previews unchanged')
    cascade=cv2.CascadeClassifier(cv2.data.haarcascades+'haarcascade_frontalface_default.xml'); assert not cascade.empty()
    v=cv2.VideoCapture(str(video));assert v.isOpened()
    score=[];detections=[];examples={};candidates={};picked=[57,80,112,178,300,391,458,650,764,1068,1135,1280,1356,1449]
    strips=Image.new('RGB',(6*189,6*2*99),'#143235')
    for f in range(1500):
        ok,im=v.read();assert ok,f
        if f in picked:examples[f]=cv2.resize(im,(420,236),interpolation=cv2.INTER_AREA)
        small=cv2.cvtColor(cv2.resize(im,(640,360),interpolation=cv2.INTER_AREA),cv2.COLOR_BGR2GRAY)
        boxes=cascade.detectMultiScale(small,scaleFactor=1.14,minNeighbors=6,minSize=(53,53))
        if len(boxes):
            detections.append(f)
            if not on_screen[f] and len(candidates)<16:candidates[f]=cv2.resize(im,(320,180))
        if not on_screen[f]:continue
        n=next(n for n,(a,b,_,_) in enumerate(reactions) if a<=f<b)
        a,b,key,offset=reactions[n];idx=offset+f-a;source=srcs[key]
        if f==a:source.set(1,idx)
        ok,orig=source.read();assert ok
        x,y,h=geometry(f,n);s=h/1024
        x1,y1,x2,y2=marks[key][idx,:4];cx=(x1+x2)/2;cy=(y1+y2)/2
        rx=round(x-375*s)+(cx+.5)*round(768*s)/768-.5
        top=round(y-302*s);a0=max(0,int(np.floor(-top/s))-2);a1=min(1024,int(np.ceil((1080-top)/s))+2)
        ry=round(top+s*a0)+(cy-a0+.5)*round((a1-a0)*s)/(a1-a0)-.5
        # Match the full plate's scale first. Two individually interpolated crops
        # would round the edges at different points on the lips and teeth.
        native=np.asarray(Image.fromarray(orig[a0:a1]).resize((round(768*s),round((a1-a0)*s)),3))
        u=round(rx)-round(x-375*s);v0=round(ry)-round(top+round(a0*s))
        half_w=round(48*s);half_h=round(25*s)
        p=native[v0-half_h:v0+half_h,u-half_w:u+half_w]
        q=im[round(ry)-half_h:round(ry)+half_h,round(rx)-half_w:round(rx)+half_w]
        assert p.shape==q.shape
        def gray(img):return cv2.cvtColor(img,cv2.COLOR_BGR2GRAY).ravel()
        corr=np.corrcoef(gray(p),gray(q))[0,1];score.append((float(corr),f))
        if f-a in [4,10,16,22,28,34]:
            col=(f-a-4)//6
            for row,tile in enumerate([p,q]):strips.paste(Image.fromarray(cv2.cvtColor(tile,cv2.COLOR_BGR2RGB)).resize((187,97),3),(col*189,(n*2+row)*99))
    assert not v.read()[0];v.release()
    for s in srcs.values():s.release()
    print('Reaction frames:',len(score),'worst correlation/frame:',min(score),'median:',np.median([r for r,f in score]))
    print('Spoken frames:',int(sound.sum()),'frames within her cues:',int(lines.sum()),'overlap with face edits:',int((sound&on_screen).sum()))
    print('Face detector hits:',len(detections),'outside planned reactions:',[f for f in detections if not on_screen[f]][:28])
    print('Hits in each reaction:',[sum(s<=f<e for f in detections) for s,e,_,_ in reactions])
    strips.save(edit/'lip-matches.jpg',quality=96)
    sheet=Image.new('RGB',(1260,5*236),'#093534')
    for n,f in enumerate(picked):sheet.paste(Image.fromarray(cv2.cvtColor(examples[f],cv2.COLOR_BGR2RGB)),(420*(n%3),236*(n//3)))
    sheet.save(edit/'playback.jpg',quality=93)
    if candidates:cv2.imwrite(str(edit/'other-detections.jpg'),np.vstack(list(candidates.values())))
    assert min(score)[0]>.94 and len(score)==int(on_screen.sum())
    assert len(detections)>150
    for start,stop,key,offset in reactions:
        assert any(start<=f<stop for f in detections),key
    print('Every reaction and every audio interval checked from the final movie and original stem.')

if __name__=='__main__':examine()
