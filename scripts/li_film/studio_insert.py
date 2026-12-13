"""85.60 s edition — filmed interface details and an illustrated local re-edit.

The embedded interface is the project's screenshot, not a live screen recording.
The video windows are fed with actual source footage; motion is for the film only.
"""
import json
from functools import lru_cache
from pathlib import Path
import cv2 as cv
import numpy as np
from scenes import (backdrop, parchment, hills, shine, flecks, txt, seal, crop, plate,
                    grade, video, place, ramp, move, clip, wash, dissolve, blend, bgr,
                    const, warp, finish, W, H, X, Y, IVORY, WHITE, INK, GOLD, SIZE)
from cut import ROOT, WORK, PACKAGE, VIDEO, DELIVERY, TITLE, FPS, SUBS, tc

EX=WORK/'extended'
SRC=DELIVERY/(TITLE+'.mp4')
OUT=DELIVERY.parent/'一揖入衢州_工作台加长版'
MNAME='衢有礼_一揖入衢州_工作台加长版.mp4'
LOCAL=ROOT/'output/20261213_153258_ancient_city_night'
ACTUAL=LOCAL/'media/douyin'
VIDEO['local']=ACTUAL/'douyin_final.mp4'
UI=next(PACKAGE.glob('03*/Web*工坊*.png'))
LINES=json.loads((EX/'takes/lines.json').read_text())
SPLICE=46.4
INSERT=25.6
IN_FRAMES=round(INSERT*FPS)
TOTAL=1500+IN_FRAMES
CINNABAR='#b03e28'

@lru_cache(None)
def ui():
    a=cv.imread(str(UI));assert a.shape[:2]==(1080,1520)
    return a

@lru_cache(1)
def paper():
    a=parchment().copy();hills(a,11,False,.82);return a

@lru_cache(1)
def glaze():
    a=backdrop().copy();a=wash(a,'#071f22',.29)
    shine(a,1550,690,570,.065,'#cc9b55');return a

def line(a,x1,y1,x2,y2,c=GOLD,w=1):
    cv.line(a,(round(x1),round(y1)),(round(x2),round(y2)),bgr(c),w,cv.LINE_AA)

def frame(a,x,y,w,h,shade='#c2aa7b',weight=1):
    cv.rectangle(a,(round(x),round(y)),(round(x+w),round(y+h)),bgr(shade),weight,cv.LINE_AA)

def sized(a,w,h):
    return cv.resize(a,(w,h),interpolation=cv.INTER_AREA if a.shape[1]>=w else cv.INTER_CUBIC)

def pointer(a,x,y,pulse=0):
    x=int(x);y=int(y)
    if 0<pulse<1:
        m=a.copy();cv.circle(m,(x,y),round(14+65*pulse),bgr('#ffda90'),3,cv.LINE_AA)
        a[:]=dissolve(a,m,1-pulse);shine(a,x,y,50,.34*(1-pulse))
    p=np.array([(0,0),(3,42),(14,31),(24,52),(32,48),(21,27),(36,27)],np.int32)+[x,y]
    p=p.astype(np.int32);cv.polylines(a,[p],True,(11,29,25),5,cv.LINE_AA)
    cv.fillPoly(a,[p],bgr(WHITE),cv.LINE_AA)

def stage_title(a,number,main,x,y,ink=False):
    c=INK if ink else IVORY
    seal(a,x+21,y,49,number)
    txt(a,main,x+76,y,'song',65,6,c,align='l')

def live_screen(sec):
    # Strip the old hardware/status banner; do not present its GPU badge as a Mac measurement.
    a=ui().copy();a[250:787,517:819]=sized(video('d',sec),302,537)
    return a

def fullview(t):
    u=move(clip(t/3.58));a=paper().copy()
    txt(a,'衢有礼',368,268,'song',55,15,INK,ramp(t,-.08,.48))
    f=ramp(t,.14,1.12)
    txt(a,'一站式',355,438+19*(1-f),'ink',153,8,INK,rough=True,o=f,reveal=f)
    f=ramp(t,.62,1.52)
    txt(a,'文旅工作台',351,596+12*(1-f),'bold',78,8,INK,f)
    seal(a,606,620,49,'小礼',ramp(t,1.14,1.57))
    f=ramp(t,1.42,2.18);txt(a,'选题   ·   制作   ·   审片',361,730,'light',32,4,INK,f)
    # A low-profile display with a warm edge, no simulated hardware metrics.
    pane=live_screen(.12+t)[110:1010,:]
    sc=1+.047*u;cx=1265-18*u;cy=466+25*(1-ramp(t,-.22,.78));sw=round(1125*sc);sh=round(sw*900/1520)
    x=round(cx-sw/2);y=round(cy-sh/2)
    dst=a.copy();cv.ellipse(dst,(int(cx),round(y+sh+53)),(sw//2+33,15),0,0,360,bgr('#183535'),-1,cv.LINE_AA)
    a=dissolve(a,cv.GaussianBlur(dst,(0,0),10),.33)
    cv.rectangle(a,(x-14,y-14),(x+sw+14,y+sh+16),bgr('#102626'),-1,cv.LINE_AA)
    frame(a,x-12,y-12,sw+24,sh+26,'#887d62',2)
    place(a,sized(pane,sw,sh),x,y)
    foot=np.array([[x-63,y+sh+19],[x+sw+63,y+sh+19],[x+sw+44,y+sh+33],[x-42,y+sh+33]],np.int32)
    cv.fillConvexPoly(a,foot,bgr('#344844'),cv.LINE_AA);line(a,x-61,y+sh+20,x+sw+62,y+sh+20,'#9b9e8d',3)
    line(a,cx-95,y+sh+22,cx+95,y+sh+22,'#152b2b',5)
    txt(a,'工作台操作示意',cx,y+sh+86,'light',25,4,INK,.86)
    return a

def selection(t):
    u=move(clip((t-3.52)/2.08));a=glaze().copy()
    img=crop(plate('shuitingmen_night','dark'),1.21-.13*u,.20,.08)
    a=blend(a,img,ramp(X,715,1260)*ramp(Y,1005,723))
    shine(a,1348,542,508,.087);flecks(a,t,39,.65,12)
    stage_title(a,'选题','水亭门夜游',140,208)
    a1=ui()[137:358,35:401].copy();p=ramp(t,3.84,4.49)
    a1[48:126,14:179]=dissolve(wash(a1[48:126,14:179],'#092022',.49),a1[48:126,14:179],p)
    scale=2.15+.12*u;w=round(366*scale);h=round(221*scale);x=142;y=330
    place(a,sized(a1,w,h),x,y);frame(a,x-1,y-1,w+1,h+1,'#927952')
    if p>.80:
        frame(a,x+14*scale,y+48*scale,165*scale,79*scale,'#efcb84',3)
    pointer(a,x+(206-73*p)*scale,y+(142-39*p)*scale,ramp(t,4.48,5.00))
    return a

def review(t):
    u=move(clip((t-5.60)/3.36));a=glaze().copy();v=video('d',.8+t-5.6)
    # Enlarge just the review surface. The right side shows the original copy button.
    q=ui()[276:768,895:1479];pw=856;ph=round(pw*492/584);x=860;y=179
    line(a,790,161,790,851,'#658074');frame(a,x-7,y-7,pw+14,ph+14,'#7e7153')
    place(a,sized(q,pw,ph),x,y)
    sw=422;sh=750;l=245+round(18*u);top=95
    place(a,sized(v,sw,sh),l,top);frame(a,l-1,top-1,sw+2,sh+2,'#b6a178',2)
    txt(a,'审片台',140,373,'song',51,13,IVORY,vert=True);seal(a,140,534,41,'衢州')
    for j,(s,cx) in enumerate([('封面',975),('发布文案',1269),('成片预览',1590)]):
        active=[5.55,6.36,7.40][j];p=ramp(t,active,active+.22)*ramp(t,active+1.4,active+.93)
        txt(a,s,cx,103,'song',41,6,GOLD if p>.32 else IVORY)
        if p>.02:line(a,cx-54*p,149,cx+54*p,149,GOLD,3)
    f=ramp(t,6.10,6.90);g=ramp(t,7.11,7.74)
    px=1343+220*f-1088*g;py=402+177*f-55*g
    pointer(a,px,py,max(ramp(t,6.92,7.34) if t<7.34 else 0,ramp(t,7.75,8.21) if 7.75<=t<8.21 else 0))
    return a

def seek(t):
    u=move(clip((t-8.96)/3.84));a=glaze().copy();f=ramp(t,9.19,10.16)
    jumped=t>=10.16
    sec=15.56+t-10.16 if jumped else 4.16+t-8.96
    shot=video('d',sec);w,h=432,768;l=1342-round(u*18);top=86
    place(a,sized(shot,w,h),l,top);frame(a,l-2,top-2,w+4,h+4,'#c8b388',2)
    stage_title(a,'审片','点击时间轴',141,224)
    txt(a,'水亭门历史文化街区',144,369,'song',47,6,IVORY,align='l')
    txt(a,'00:15.5',1177,373,'roman',66,3,GOLD,ramp(t,9.70,10.38),align='r')
    # The platform's actual B-roll row, aligned with the source SRT.
    region=ui()[937:1002,458:1003];x=135;y=463;sw=1076;factor=sw/545
    place(a,sized(region,sw,round(65*factor)),x,y);frame(a,x-1,y-1,sw+2,round(65*factor)+2,'#65796b')
    if jumped:
        frame(a,x+162*factor,y+26*factor,180*factor,28*factor,GOLD,3)
    # Cutaway strip from the same source photographs.
    for i,key in enumerate(('confucius_temple','shuitingmen_gate','xianla_braised')):
        s=crop(plate(key,'sun' if i<2 else 'red'),1.06+.055*u,.5,.41,(348,167))
        place(a,s,135+364*i,662,opacity=1 if i==1 and jumped else .55)
        if i==1 and jumped:frame(a,499,661,349,169,GOLD,3)
    px=278+364*f;py=601-56*f;pointer(a,px,py,ramp(t,10.16,10.70))
    return a

@lru_cache(3)
def shadow(w,h):
    v=np.zeros((h+90,w+90),'f');v[40:h+50,45:w+45]=1;return cv.GaussianBlur(v,(0,0),17)*.38

def local(t):
    u=move(clip((t-12.8)/4.8));a=paper().copy()
    # The original local_preview output, not the lip-synced social-platform master.
    q=video('local',.04+t-12.8)
    sw,sh=450,800;x=1180-round(u*101);y=81
    z=shadow(sw,sh);place(a,const((sw+90,sh+90),'#091b18'),x-28,y-24,z)
    place(a,sized(q,sw,sh),x,y);frame(a,x-4,y-4,sw+8,sh+8,'#193937',6);frame(a,x-6,y-6,sw+12,sh+12,'#ba9557',2)
    txt(a,'本机生成样片',x+sw+95,439,'song',39,14,INK,vert=True);seal(a,x+sw+95,666,43,'预览')
    f=ramp(t,12.8,13.4);txt(a,'Mac 本地预览',522,228,'song',62,8,INK,f)
    line(a,216,312,828,312,'#98835a',1)
    p=ramp(t,13.09,13.97);txt(a,'素材留在本机',510,433+18*(1-p),'bold',88,6,INK,p)
    g=ramp(t,14.48,15.25);txt(a,'无需 API 密钥',510,594,'sans',45,5,INK,g)
    z=ramp(t,15.26,16.12);txt(a,'零云端调用费',510,735,'ink',93,6,CINNABAR,z,rough=True,reveal=z)
    return a

def revision(t):
    u=clip((t-17.6)/8.0);sw=ramp(t,18.93,20.89)
    day=crop(plate('shuitingmen_gate','sun'),1.08+.19*u,.46,.38-.15*u)
    night=crop(plate('shuitingmen_night','dark'),1.14-.115*u,.55,.12)
    shine(night,934,383,442,.14);flecks(night,t,64,.60,60)
    pos=2012-2104*sw
    if t<21.14:
        a=blend(day,night,np.broadcast_to(ramp(X,pos-3,pos+3),(H,W)).copy())
        if 0<pos<W:
            line(a,pos,0,pos,H,'#ffe7bb',4);shine(a,pos,447,14,.28,'#efc786',ry=850)
        a=wash(a,'#0c1919',ramp(Y,482,1032)*.70)
        txt(a,'水亭门',181,391,'song',66,14,IVORY,shade=True,vert=True)
        seal(a,181,571,45,'衢州')
        txt(a,'日景' if sw<.5 else '灯会',1648,803,'ink',123,6,GOLD,rough=True,shade=True)
        return a
    # Two picture edits sharing the same original caption. A visual demonstration,
    # not a claim that the source production was shot as a continuous time-lapse.
    a=glaze().copy();p=ramp(t,21.14,21.62);l=134;r=1786
    stage_title(a,'复用','只换画面',140,161)
    txt(a,'换景示意',r,167,'light',29,5,IVORY,.80,align='r')
    q=move((t-21.14)/4.46)
    for i,(shot,label) in enumerate([(day,'原镜头'),(night,'替换后')]):
        x=l+866*i;y=253+round((1-p)*34);w,h=786,397
        z=crop(shot,1.04+.045*q,.5,.32,(w,h));z=wash(z,'#001819',.55*ramp(np.arange(h,dtype='f')[:,None],245,403))
        place(a,z,x,y);frame(a,x-1,y-1,w+2,h+2,'#a38f66',2)
        txt(a,label,x+45,y+338,'sans',33,4,WHITE,align='l',shade=True)
    line(a,943,445,977,445,GOLD,3);line(a,965,432,978,445,GOLD,3);line(a,965,458,978,445,GOLD,3)
    txt(a,'原配音',258,749,'sans',37,5,GOLD)
    txt(a,'原字幕',258,838,'sans',37,5,GOLD)
    # Both tracks are from this batch, shown as an edit illustration under the narration.
    text='水亭门城楼与老巷花灯次第亮起';txt(a,text,457,838,'song',44,7,IVORY,align='l')
    x=449;yy=751;data=waveform();cursor=clip((t-21.61)/3.56)
    for j,v in enumerate(data):
        xx=x+7*j;hh=int(4+v*26);color=GOLD if j<len(data)*cursor else '#799a95'
        line(a,xx,yy-hh,xx,yy+hh,color,3)
    xx=x+int(cursor*(len(data)-1)*7);line(a,xx,yy-38,xx,yy+38,WHITE,3)
    return a

@lru_cache(1)
def waveform():
    import soundfile as sf
    p=ACTUAL/'douyin_voice.wav';s=sf.info(p).samplerate
    a,_=sf.read(p,start=round(s*22.119),stop=round(s*25.678),always_2d=True)
    v=np.array([np.max(abs(n)) for n in np.array_split(a,190)])
    return np.sqrt(v/v.max())

CUTS=[(0.,fullview),(3.52,selection),(5.60,review),(8.96,seek),(12.8,local),(17.60,revision)]

def render_insert(i):
    t=i/FPS;start,fn=next((s,f) for s,f in reversed(CUTS) if t>=s)
    a=fn(t);light=fn in [fullview,local]
    a=finish(a,t,.08 if light else .15)
    for s,e,words in LINES:
        if s<=t<e:
            fade=min(ramp(t,s-.016,s+.048),ramp(e-t,0,.06))
            if light:
                # Paper footer; keep the caption readable over the mountains.
                a[888:]=wash(a[888:],'#eee8d8',ramp(Y[888:],888,961)*.78)
            else:a[866:]=wash(a[866:],'#041619',ramp(Y[866:],866,1049)*.53)
            txt(a,words.rstrip('。，'),960,971,'sans',48,3,INK if light else WHITE,fade,shade=not light)
            break
    return a

def extended_srt():
    seq=[(s+(INSERT if s>=SPLICE else 0),e+(INSERT if s>=SPLICE else 0),w) for s,e,w in SUBS]
    seq.extend([(s+SPLICE,e+SPLICE,w.rstrip('。，')) for s,e,w in LINES]);seq.sort()
    return '\n'.join(f'{i}\n{tc(s)} --> {tc(e)}\n{w}\n' for i,(s,e,w) in enumerate(seq,1))

if __name__=='__main__':
    timings=[.98,2.85,4.64,6.42,7.91,9.63,10.72,12.47,14.7,16.78,18.32,19.92,20.94,21.93,23.88,25.3]
    for j in range(2):
        sheet=const((2*640,4*360),'#091619')
        for k,t in enumerate(timings[8*j:8*j+8]):
            a=render_insert(round(t*25));place(sheet,sized(a,640,360),640*(k%2),360*(k//2))
        cv.imwrite(str(EX/f'proof-{j}.jpg'),sheet,[1,95])
