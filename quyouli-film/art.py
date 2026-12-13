"""Original layered prop illustrations. Coordinates are in native source pixels."""
from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageOps, ImageChops
from functools import lru_cache
from math import sin, cos, pi, radians
from pathlib import Path
import numpy as np
import cv2,random,math

W,H=1920,1080
pkg=Path('package'); props=pkg/'03_透明素材'; props.mkdir(parents=True,exist_ok=True)
font_file='/System/Library/Fonts/Supplemental/Songti.ttc'
@lru_cache(None)
def font(size,weight=1):return ImageFont.truetype(font_file,size,index=weight)
def new(w,h):return Image.new('RGBA',(w,h))
def center(d,xy,s,fill,fs,wt=1,stroke=0):
    d.text(xy,s,fill,font=font(fs,wt),anchor='mm',stroke_width=stroke,stroke_fill='#16242a')
def paste(dst,src,x,y):
    if dst.mode=='RGBA':dst.alpha_composite(src,(int(x),int(y)))
    else:dst.paste(src,(int(x),int(y)),src)
def path(xy,steps=36):
    out=[xy[:2]]
    for j in range(2,len(xy),6):
        x,y=out[-1];a,b,c,d,e,f=xy[j:j+6]
        for i in range(1,steps+1):
            t=i/steps;v=1-t;out.append((x*v**3+3*a*t*v*v+3*c*t*t*v+e*t**3,y*v**3+3*b*t*v*v+3*d*t*t*v+f*t**3))
    return out
def curve(d,c,fill,w=3):d.line(path(c),fill,width=w,joint='curve')
def poly(d,c,col,line=None,w=4):
    p=path(c);d.polygon(p,col)
    if line:d.line(p+[p[0]],line,width=w,joint='curve')
def tex(im,seed=318,amount=4):
    a=np.array(im);rng=np.random.default_rng(seed);v=rng.normal(0,amount,a.shape[:2]).astype('int16');a[:,:,:3]=np.clip(a[:,:,:3].astype('int16')+v[:,:,None],0,255);return Image.fromarray(a)
def cast(im,r=14,off=(4,19),alpha=134):
    z=new(im.width+6*r,im.height+6*r);m=Image.new('L',z.size);m.paste(im.getchannel('A'),(3*r+off[0],3*r+off[1]));z.paste((30,15,9,alpha),mask=m.filter(ImageFilter.GaussianBlur(r)));paste(z,im,3*r,3*r);return z

def stone():
    n=480;y,x=np.mgrid[-1:1:n*1j,-1:1:n*1j];s=x*x+y*y
    shine=np.exp(-((x+.32)**2*2.6+(y+.56)**2)*8)*66
    gloss=67*np.exp(-((x+.33)**2*1.5+(y+.56)**2)*42)+125*np.exp(-((x+.29)**2+(y+.62)**2)*255)
    edge=50*np.exp(-((np.sqrt(s)-.932)**2)*900)*np.clip((x+y)*.79,0,1)
    v=shine+gloss+edge+5+8*(1-s)+10*np.exp(-((s-.9)**2)*75)
    a=np.stack([v*.95,v+2,v*1.06+4,255*np.clip((.989-s)*72,0,1)],-1)
    return Image.fromarray(np.uint8(np.clip(a,0,255)))

def bowl():
    im=new(780,780);d=ImageDraw.Draw(im);rg=random.Random(21)
    for i in range(381,0,-1):
        v=i/381
        k=int(38+102*v**2+13*sin(i*.15)+5*sin(i*.57))
        d.ellipse((390-i,390-i,390+i,390+i),(k,int(k*.56),int(k*.26)))
    for r,c,w in [(380,'#482312',7),(367,'#da9450',5),(353,'#7c3e22',7),(343,'#f6c581',3),(335,'#271819',6),(327,'#73422d',3),(321,'#371912',4)]:d.ellipse((390-r,390-r,390+r,390+r),outline=c,width=w)
    d.arc((18,18,762,762),181,295,'#f5b968',7)
    s=cast(stone().resize((112,111),1),5,(2,5),183)
    for layer in range(2):
        for j in range(-3,4):
            for i in range(-3,4):
                x=i*99+(j%2)*44+rg.uniform(-17,14)-16;y=j*86+rg.uniform(-16,12)
                if x*x+y*y<(278-18*layer)**2:paste(im,s,390+x-s.width//2,390+y-s.height//2)
    return tex(im,3,2)

def board():
    n=2000;rg=np.random.default_rng(1);y,x=np.mgrid[:n,:n];grain=cv2.resize(rg.normal(0,9,(7,810)).astype(np.float32),(n,n),interpolation=2)
    v=grain+rg.normal(0,3,(n,n))+np.sin(.32*x+.004*y+np.sin(x*.008+y*.002)*4)*4-(x+y)*.009
    a=Image.fromarray(np.uint8(np.clip(np.stack([238+v,184+v,112+v,np.full_like(v,255)],-1),0,255)));d=ImageDraw.Draw(a)
    d.rectangle((0,0,1999,1999),outline='#ac6735',width=11);d.rectangle((16,16,1984,1984),outline='#f5c487',width=5)
    for i in range(19):
        p=100+100*i;u=5 if i in (0,18) else 3
        d.line((100,p,1900,p),'#4f301d',u);d.line((p,100,p,1900),'#4f301d',u)
    for p in (400,1000,1600):
        for q in (400,1000,1600):d.ellipse((p-10,q-10,p+10,q+10),'#40271b')
    return a

def wood():
    h,w=1300,2260;g=np.random.default_rng(45);y,x=np.mgrid[:h,:w];q=y+.014*x+np.cos(.003*x+y*.007)*10
    v=cv2.resize(g.normal(0,9,(630,7)).astype(np.float32),(w,h),interpolation=2)+4*np.sin(q*.7)+7*np.sin(q*.054)+6*np.cos(q*.032)+g.normal(0,3,(h,w))+33*np.exp(-((x-800)**2+(y-520)**2)/1450000)
    for yy in [142,511,926,1210]:v[abs(y-yy)<3]-=41;v[abs(y-yy-5)<2]+=18
    return Image.fromarray(np.uint8(np.clip(np.stack((119+v*1.1,62+v*.99,33+v*.73),2),0,255)))

def scallion():
    im=new(96,86);d=ImageDraw.Draw(im)
    d.ellipse((6,13,91,81),fill='#365432');d.ellipse((6,6,91,70),fill='#89b847');d.ellipse((12,9,87,66),outline='#d7de80',width=4);d.ellipse((24,19,72,56),'#435828');d.ellipse((27,27,68,57),'#cada6a');d.arc((8,8,88,66),175,252,'#f3ecb9',4)
    return im

def pepper():
    im=new(270,244);d=ImageDraw.Draw(im)
    poly(d,[11,205,112,218,142,169,167,93,191,17,262,73,236,123,195,203,120,250,11,205],'#9d2a1a','#681d19',5)
    poly(d,[20,208,135,207,142,168,170,90,186,54,231,68,221,114,192,182,127,225,20,208],'#e0451f')
    curve(d,[155,149,173,130,174,91,193,89],'#ffb972',9)
    poly(d,[160,92,169,54,196,50,212,62,222,31,184,22,188,10,236,12,249,45,228,75,248,83,252,111,234,124,226,99,210,90,193,106,201,85,177,87,160,92],'#3f6736','#27442a',4)
    return im

def bun(dough=False):
    rg=random.Random(9);g=np.random.default_rng(32);n=780;y,x=np.mgrid[-1:1:n*1j,-1:1:n*1j];r=np.hypot(x,y);theta=np.arctan2(y,x)
    rad=r+.014*np.sin(theta*11)+.011*np.cos(theta*23)+.005*np.cos(theta*40)
    a=cv2.resize(g.normal(0,1,(24,24)),(n,n),interpolation=2); b=cv2.resize(g.normal(0,1,(98,98)),(n,n),interpolation=2)
    if dough:
        mix=np.clip(.06+.27*np.maximum(rad,.1)**4+.045*a+.018*b,0,1);base=[255,233,188];dark=[153,90,48]
    else:
        mix=np.clip(.19+.10*a+.047*b+.055*np.cos(r*10)+.45*np.exp(-((rad-.87)*11)**2)+np.maximum(0,-a-.3)*.41+g.normal(0,.035,(n,n)),0,1);base=[255,199,121];dark=[98,32,11]
    col=np.array(base)+(np.array(dark)-np.array(base))*mix[:,:,None]-(y*14+x*5)[:,:,None]
    im=Image.fromarray(np.uint8(np.clip(np.dstack([col,255*np.clip((.946-rad)*110,0,1)]),0,255)));d=ImageDraw.Draw(im)
    if dough:
        for i in range(265):
            t=rg.uniform(0,6.28);r=rg.random()**.5*207;xx=389+r*cos(t);yy=384+r*sin(t)
            d.rounded_rectangle((xx-22,yy-15,xx+24,yy+22),rg.randint(6,20),rg.choice(['#b06747','#9c5339','#e5aa7d','#c77754','#895333','#f5c28f','#cf976b']))
        s=scallion().resize((52,44),1)
        for i in range(46):
            t=rg.uniform(0,6.28);r=rg.random()**.45*212;paste(im,s.rotate(i*77,2),360+r*cos(t),350+r*sin(t))
    else:
        for j in range(33):
            t=rg.uniform(-1,6);r=rg.uniform(230,321);d.arc((390-r,390-r,390+r,390+r),int(t*57),int(t*57)+rg.randint(5,40),rg.choice(['#e8a659','#ffce85','#aa5426','#e39146']),rg.randint(1,5))
        for i in range(1100):
            t=rg.uniform(0,6.28);r=rg.random()**.5*335;u,v=390+r*cos(t),390+r*sin(t);w=rg.uniform(1,5)
            d.ellipse((u-w,v-w,u+w,v+w),rg.choice(['#88401a','#ffc968','#d48841','#ffde9f','#742f0b']))
        for i in range(195):
            t=rg.uniform(0,6.28);r=rg.random()**.5*310;u,v=390+r*cos(t),390+r*sin(t);a=rg.uniform(0,pi);h,l=sin(a)*8,cos(a)*8
            d.line((u-h+2,v-l+3,u+h+2,v+l+3),'#a34d1e',6);d.line((u-h,v-l,u+h,v+l),rg.choice(['#ffe6a8','#fff0bf','#eebc73']),6)
    return tex(im,21,4)

def bag(hot):
    im=new(620,850);d=ImageDraw.Draw(im)
    d.polygon([(39,175),(572,158),(579,794),(62,810)],'#bf864c');paste(im,bun().resize((511,498),1),55,7)
    points=[(30,273),(597,227),(574,800),(58,825)];ink='#9d3424' if hot else '#23553d'
    d.polygon(points,'#f7dfb4');d.polygon([(30,273),(83,343),(91,759),(58,825)],'#d8ad78');d.polygon([(597,227),(540,325),(537,751),(574,800)],'#dfb781');d.polygon([(58,825),(91,759),(537,751),(574,800)],'#edcc98')
    d.line((40,285,588,240),fill='#fff1d4',width=7);d.line((93,759,531,752),fill='#fff7d0',width=3)
    for r,w in [(162,5),(147,2)]:d.ellipse((315-r,509-r,315+r,509+r),outline=ink,width=w)
    if hot:
        a=pepper().resize((110,105),1);paste(im,a,211,387);paste(im,a,303,394)
    else:
        a=scallion().resize((92,71),1);paste(im,a.rotate(25,2),228,422);paste(im,a.rotate(-33,2),308,396)
    center(d,(315,561),'双辣' if hot else '多葱',ink,81,0)
    center(d,(311,710),'衢 州 烤 饼',ink,34)
    return tex(im,71+int(hot),5)

def hand(style):
    # Palm up, hand pointing right. Fingertips lie in a single silhouette, thumb in relief.
    im=new(1080,790);d=ImageDraw.Draw(im);line='#944d34'; skin='#f2b883'
    if style=='up':
        poly(d,[0,306,176,331,244,301,319,267,414,191,556,163,643,110,688,88,726,134,679,177,629,221,583,231,546,277,710,219,831,205,934,195,1005,188,1015,237,966,257,867,282,817,285,750,307,861,292,951,292,1010,287,1085,284,1085,340,1019,352,891,381,852,381,767,396,852,404,923,393,993,400,1059,407,1047,455,992,462,877,478,831,482,749,487,798,510,874,520,933,540,988,566,958,609,910,602,800,591,702,594,605,592,467,648,323,578,235,545,167,527,91,559,0,580],skin,line,6)
        poly(d,[13,477,242,414,302,545,509,536,681,521,790,572,953,567,933,617,815,573,606,592,426,658,334,569,212,541,140,537,69,557,13,570],'#d6895f')
        curve(d,[260,377,493,343,446,250,604,267],'#ffdaa3',16);curve(d,[488,349,583,331,620,367,647,457],'#be7351',6)
        curve(d,[666,275,641,331,709,360,671,445],'#cf885f',4)
    elif style=='two':
        poly(d,[0,325,115,318,199,334,245,262,321,155,370,139,488,124,613,108,800,63,936,46,1007,39,1014,106,962,121,840,159,659,206,534,241,645,274,870,317,980,334,1060,356,1040,412,974,411,836,406,614,369,530,376,619,424,639,467,600,501,635,568,536,613,440,612,318,669,230,577,133,567,81,565,55,564,0,560],skin,line,6)
        curve(d,[445,534,415,448,571,438,604,504],line,6);curve(d,[217,322,238,321,345,261,430,302,549,349,492,407,427,401,349,388,333,495,269,462],line,7)
    else:
        poly(d,[0,279,152,285,229,207,356,192,477,185,595,187,692,188,809,196,964,245,1005,277,1088,341,1014,386,953,356,876,323,770,312,673,307,592,366,609,466,712,476,797,486,901,456,954,444,1017,426,1055,484,987,517,894,562,747,585,588,612,430,656,266,553,151,549,86,545,54,549,0,551],skin,line,6)
        poly(d,[0,515,328,470,369,629,625,576,816,553,894,525,1010,480,1001,527,842,573,592,610,379,665,274,539,0,551],'#d88761')
        curve(d,[510,290,627,272,691,256,765,280],'#ffd29d',10);curve(d,[680,459,628,421,567,410,530,460],line,5)
        poly(d,[960,467,981,458,1000,461,1008,482,981,499,942,514,918,515,919,491,933,475,960,467],'#ffdbb1')
    return tex(im,98,3)

def sleeve():
    im=new(860,800);d=ImageDraw.Draw(im)
    poly(d,[0,31,250,65,543,27,783,95,832,206,841,621,763,724,523,753,247,699,0,791],'#104747','#122f33',6)
    poly(d,[0,725,312,481,447,701,730,640,673,722,295,680,0,784],'#0b3637')
    for x in (590,609,763,774):curve(d,[x,95,x+53,200,x+60,497,x-19,705],'#d5ac6b',5)
    for i in range(4):
        y=110+i*143;x=676+int(35*sin(i*.87));curve(d,[x,y,x+94,y+58,x+2,y+128,x-11,y+78,x-19,y+38,x+49,y+77,x+13,y+85],'#efc981',6);curve(d,[x-36,y+4,x+31,y+20,x-93,y+79,x-5,y+127],'#cda468',4)
    for i in range(9):curve(d,[0,100+i*73,213,42+i*80,237,141+i*69,519,151+i*59],'#1a5450',4)
    return tex(im,78,6)

def phone():
    a=new(440,832);d=ImageDraw.Draw(a);d.rounded_rectangle((5,8,433,824),65,'#293034','#aca79a',10);d.rounded_rectangle((25,32,415,795),50,'#142f33');d.rounded_rectangle((162,46,279,74),14,'#080d12');d.ellipse((131,176,308,353),'#ecd4a1');c='#1f4544';d.rounded_rectangle((174,206,265,304),17,c);d.rounded_rectangle((187,221,252,256),6,'#ecdaae');d.ellipse((187,272,201,286),'#e0cb92');d.ellipse((238,272,252,286),'#e0cb92');d.line((198,295,176,326),c,8);d.line((241,295,263,326),c,8)
    center(d,(220,451),'乘车提醒','#fff4db',56);center(d,(220,540),'该出发了','#cdaf7d',36);d.rounded_rectangle((156,756,284,764),4,'#fff4db');return a

@lru_cache(None)
def art(k):
    return {'棋盘':board,'黑子':stone,'棋罐':bowl,'葱花':scallion,'辣椒':pepper,'烤饼':bun,'面坯':lambda:bun(True),'双辣':lambda:bag(True),'多葱':lambda:bag(False),'摊手':lambda:hand('up'),'点单':lambda:hand('two'),'拈棋':lambda:hand('pinch'),'青黛袖':sleeve,'提醒':phone}[k]()
if __name__=='__main__':
    for k in '棋盘 黑子 棋罐 葱花 辣椒 烤饼 面坯 双辣 多葱 摊手 点单 拈棋 青黛袖 提醒'.split():art(k).save(props/(k+'.png'))
    wood().save('work/table.jpg',quality=97,subsampling=0)
