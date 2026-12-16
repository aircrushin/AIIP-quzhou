"""Raster compositor for 一揖入衢州. Rec.709 display-referred imagery, OpenCV BGR."""
from functools import lru_cache
import math
import numpy as np
import cv2 as cv
from PIL import Image,ImageDraw,ImageFont,ImageFilter
from cut import *
cv.setNumThreads(3)
W,H=1920,1080
SIZE=(W,H)
IVORY='#fff6de'; GOLD='#edce90'; WHITE='#fffdf4'; INK='#103c3c'; RED='#b13d25'; CLAY='#85442b'
Y,X=np.ogrid[:H,:W];Y=Y.astype('f');X=X.astype('f')
FONTS={f.name:f for f in Path('/System/Library/AssetsV2').glob('com_apple_MobileAsset_Font*/**/*') if f.suffix.lower() in ['.ttc','.ttf','.otf']}
FONTS.update({f.name:f for f in Path('/System/Library/Fonts/Supplemental').glob('*') if f.suffix.lower() in ['.ttc','.ttf','.otf']})
TYPE={'ink':('Xingkai.ttc',0),'song':('Songti.ttc',6),'bold':('Songti.ttc',1),'seal':('WeibeiSC-Bold.otf',0),'kai':('Kaiti.ttc',0),'sans':('PingFang.ttc',7),'light':('PingFang.ttc',3),'roman':('Baskerville.ttc',0)}

def bgr(c):return tuple(bytes.fromhex(c[1:])[::-1])
def clip(x):return np.clip(x,0,1)
def ease(t):
    u=clip(t);return u*u*(3-2*u)
def ramp(t,a,b):return ease((t-a)/(b-a))
def move(t):return .44*t+.56*ease(t)
def u8(x):return np.minimum(np.maximum(x,0),255).astype(np.uint8)
def const(size,c):return np.full((size[1],size[0],3),bgr(c) if isinstance(c,str) else c,np.uint8)
def dissolve(a,b,f):return cv.addWeighted(a,float(1-f),b,float(f),0)
def fillmat(m):return cv.merge([m]*3) if m.ndim==2 else m

def blend(a,b,m):
    """Spatial blend. m=1 selects b."""
    m=fillmat(m.astype('f',copy=False));return cv.add(cv.multiply(a,1-m,dtype=cv.CV_8U),cv.multiply(b,m,dtype=cv.CV_8U))

def wash(a,c,m):
    if np.ndim(m)==0:return dissolve(a,const((a.shape[1],a.shape[0]),c),float(m))
    if m.ndim==2 and 1 in m.shape:m=np.broadcast_to(m,a.shape[:2]).copy()
    m=fillmat(m.astype('f',copy=False));v=bgr(c) if isinstance(c,str) else c
    return cv.add(cv.multiply(a,1-m,dtype=cv.CV_8U),cv.multiply(m,tuple(float(t) for t in v)+(0.,),dtype=cv.CV_8U))

def place(a,b,x,y,alpha=None,opacity=1):
    if opacity<=.0005:return
    x=int(round(x));y=int(round(y));h,w=b.shape[:2];x1=max(x,0);y1=max(y,0);x2=min(x+w,a.shape[1]);y2=min(y+h,a.shape[0])
    if x1>=x2 or y1>=y2:return
    z=a[y1:y2,x1:x2];area=np.s_[y1-y:y2-y,x1-x:x2-x];v=b[area]
    if alpha is None:
        if opacity>.999:z[:]=v
        else:cv.addWeighted(z,1-opacity,v,opacity,0,z)
    else:z[:]=blend(z,v,alpha[area]*np.float32(opacity))

def warp(im,scale,tx,ty,sz=SIZE,edge=cv.BORDER_REPLICATE,method=cv.INTER_CUBIC):
    return cv.warpAffine(im,np.array([[scale,0,tx],[0,scale,ty]],'f'),sz,flags=method,borderMode=edge)

def lens(im,sw,cx,cy,size=SIZE):
    scale=size[0]/sw;return warp(im,scale,size[0]*.5-cx*scale,size[1]*.5-cy*scale,size)

def crop(im,z=1,x=.5,y=.5,size=SIZE):
    w,h=size;ih,iw=im.shape[:2];s=max(w/iw,h/ih)*z
    return warp(im,s,(w-iw*s)*x,(h-ih*s)*y,size)

@lru_cache(None)
def photo(name):
    if name=='face': path=ASSETS/'avatar/quyouli_real.png'
    elif name in ['douyin','bilibili','shipinhao','xiaohongshu','wechat_mp','weibo']:path=MEDIA/name/(name+'_cover.png')
    else:path=ASSETS/'broll'/(name+'.jpg')
    im=cv.imread(str(path));assert im is not None,path
    return im

class Reader:
    def __init__(self,src):
        self.reader=cv.VideoCapture(str(VIDEO[src]));assert self.reader.isOpened(),src
        self.last=None;self.pos=-1;self.previous=(-1,None)
    def frame(self,i):
        i=int(np.clip(i,0,int(self.reader.get(7))-1))
        if i==self.pos:return self.last
        if i==self.previous[0]:return self.previous[1]
        if i<self.pos or i>self.pos+12:self.reader.set(1,i)
        else:
            for _ in range(self.pos+1,i):self.reader.grab()
        ok,a=self.reader.read();assert ok,i
        self.previous=(self.pos,self.last)
        self.pos=i;self.last=a;return a
    def __del__(self):self.reader.release()
@lru_cache(8)
def reader(src):return Reader(src)
def video(src,t,frac=False):
    v=reader(src);u=t*25
    if not frac or abs(round(u)-u)<.001:return v.frame(round(u))
    i=int(u);return dissolve(v.frame(i),v.frame(i+1),u-i)

# Tone curves are deliberately distinct for faces, ink greens, lacquer and night.
STOCK={
 'skin':([[10,27,55,102,150,200,237],[13,30,62,112,163,209,246],[7,24,60,116,171,218,254]],.92),
 'porcelain':([[13,36,72,131,179,221,244],[15,42,79,142,189,224,245],[7,23,57,116,169,216,250]],.67),
 'red':([[9,19,43,97,156,199,228],[12,24,53,107,162,207,240],[8,24,64,133,189,229,255]],.94),
 'sun':([[14,34,66,119,168,205,227],[17,36,69,130,175,212,239],[9,27,61,128,178,221,253]],.82),
 'jade':([[14,31,65,122,175,216,239],[16,35,75,139,188,224,248],[8,24,48,104,162,209,247]],.67),
 'dark':([[7,19,43,94,149,212,245],[8,23,47,109,170,224,247],[5,22,59,130,187,237,255]],.81),
}
@lru_cache(None)
def lut(look):
    curves,sat=STOCK[look];x=[0,36,72,124,172,216,255];l=np.array([np.interp(np.arange(256),x,c) for c in curves]).T
    return np.ascontiguousarray(np.rint(l)[None].astype('uint8')),np.array(np.eye(3)*sat+(1-sat)*np.array([.114,.587,.299])[None,:],'f')

def grade(a,look='sun'):
    l,m=lut(look); return cv.transform(cv.LUT(a,l),m)

@lru_cache(40)
def plate(name,look='sun'):
    a=photo(name);b=grade(a,look)
    if name in ('quzhou_garden','confucius_temple','confucius_siluge','jianglang_mountain','shuitingmen_tower','face'):
        B,G,R=[ch.astype('f') for ch in cv.split(a)];cool=clip((B-R-12)/83)*clip((G-47)/60)
        b=wash(b,'#9cb9ad' if name!='face' else '#376978',cool*(.53 if name!='face' else .64))
    if name=='quzhou_garden':
        B,G,R=[ch.astype('f') for ch in cv.split(b)];b=wash(b,'#285954',clip((G-B+11)/60)*.48)
    return b

@lru_cache(48)
def font(key,size):
    f,i=TYPE[key];return ImageFont.truetype(str(FONTS[f]),size,index=i)

@lru_cache(210)
def text_image(text,key,px,gap,color,shadow=False,vertical=False,rough=False,stroke=0):
    k=2 if px<150 else 1;f=font(key,px*k);n=len(text);padding=round(max(10,px*.26))*k
    if vertical:
        dim=(px*k+2*padding,round((n*px+(n-1)*gap)*k)+2*padding)
    else:
        widths=[f.getlength(c) for c in text];dim=(round(sum(widths)+(n-1)*gap*k)+2*padding,px*k+2*padding)
    img=Image.new('L',dim);d=ImageDraw.Draw(img);x=padding
    for i,c in enumerate(text):
        if vertical:p=(dim[0]/2,padding+px*k/2+i*(px+gap)*k);anchor='mm'
        else:p=(round(x),dim[1]/2);anchor='lm';x+=widths[i]+gap*k
        d.text(p,c,font=f,fill=255,anchor=anchor,stroke_width=stroke*k)
    img=img.crop(img.getbbox());sz=tuple(max(1,round(n/k)) for n in img.size);img=img.resize(sz,Image.Resampling.LANCZOS)
    h,w=sz[1],sz[0];a=np.asarray(img).astype('f')/255;fg=const(sz,color)
    if rough:
        gen=np.random.default_rng(68+w);dust=gen.normal(size=(h,w)).astype('f')
        y,x=np.ogrid[:h,:w];v=(.94+.072*np.sin(x/57-y/92)+.10*np.cos(y/h*3.9)+.024*dust).astype('f')
        fg=cv.multiply(fg,fillmat(v),dtype=cv.CV_8U);a*=np.where(dust>2.1,.62,1).astype('f')
    if not shadow:return fg,a
    p=19;dest=np.zeros((h+2*p,w+2*p,3),np.uint8);mask=np.zeros(dest.shape[:2],'f');mask[p:p+h,p:p+w]=a
    soft=np.roll(cv.GaussianBlur(mask,(0,0),5.3),4,axis=0);outline=cv.GaussianBlur(mask,(0,0),1.45)
    alpha=1-(1-mask)*(1-.79*soft)*(1-.80*outline);premult=(mask/np.maximum(alpha,1e-8))[p:p+h,p:p+w]
    dest[p:p+h,p:p+w]=cv.multiply(fg,fillmat(premult),dtype=cv.CV_8U)
    return dest,alpha

def txt(a,s,x,y,key='song',px=42,gap=5,c=IVORY,o=1,align='c',shade=False,vert=False,rough=False,stroke=0,reveal=None):
    if o<.001:return
    q,m=text_image(s,key,px,gap,c,shade,vert,rough,stroke);h,w=m.shape
    if reveal is not None and reveal<1:m=m*ramp(np.float32(reveal)*1.28-np.linspace(0,1,w,dtype='f')[None,:],0,.28)
    x=x-{'c':.5,'l':0,'r':1}[align]*w;place(a,q,x,y-h/2,m,o)

@lru_cache(12)
def seal_image(letters,px):
    w=px;h=round(px*1.82);a=const((w,h),'#bb432d');alpha=np.zeros((h,w),'f');cv.rectangle(alpha,(2,2),(w-3,h-3),1,-1,cv.LINE_AA)
    cv.rectangle(a,(5,5),(w-6,h-6),bgr('#f7b593'),1,cv.LINE_AA)
    txt(a,letters,w/2,h/2,'seal',round(.72*w),1,'#fff1d8',vert=True)
    g=np.random.default_rng(35);n=g.normal(size=(h,w));alpha*=np.where(n>1.72,.49,1).astype('f')
    return a,alpha

def seal(a,x,y,px=48,word='衢州',o=1):
    b,m=seal_image(word,px);place(a,b,x-px*.5,y-m.shape[0]*.5,m,o)

def brand(a,x,y,amount,sz=1,ink=False,tag=True):
    c=INK if ink else GOLD
    for j,(ch,dx,dy,ps) in enumerate([('衢',-225,-8,246),('有',-1,22,213),('礼',210,-9,251)]):
        f=ramp(amount,.135*j,.43+.135*j);txt(a,ch,x+dx*sz,y+(dy+26*(1-f))*sz,'ink',round(ps*sz),0,c,f,rough=True,reveal=f)
    p=ramp(amount,.47,.87); seal(a,x+359*sz,y+49*sz,round(47*sz),'小礼',p)
    if tag:txt(a,'衢州文旅 AI 数字人',x+7*sz,y+179*sz,'song',round(40*sz),round(10*sz),INK if ink else IVORY,p)

@lru_cache(10)
def noise(seed,h=H,w=W):
    r=np.random.default_rng(seed);layers=np.zeros((h,w),'f')
    for factor,amp in ((.016,.51),(.037,.24),(.083,.15),(.27,.07),(1,.03)):
        v=r.normal(size=(max(3,int(h*factor)),max(4,int(w*factor)))).astype('f')
        layers+=amp*cv.resize(v,(w,h),interpolation=cv.INTER_CUBIC)
    return layers

@lru_cache(4)
def misting(seed):
    m=noise(seed,340,1250);return clip(.5+.68*m)

def mist(a,t,x,y,w,h,strength=.38,color='#f2ecdc',seed=21):
    n=misting(seed);u=round((t*.025+seed*.17)%1*n.shape[1]);n=np.roll(n,u,axis=1);n[:,:18]*=np.linspace(0,1,18)
    m=cv.resize(n,(w,h),interpolation=cv.INTER_LINEAR);m*=np.hanning(h).astype('f')[:,None];m*=np.hanning(w).astype('f')[None,:]
    x,y=int(x-w/2),int(y-h/2);x1=max(x,0);x2=min(x+w,W);y1=max(y,0);y2=min(y+h,H)
    if x2>x1 and y2>y1:
        z=a[y1:y2,x1:x2];z[:]=wash(z,color,m[y1-y:y2-y,x1-x:x2-x]*strength)

@lru_cache(1)
def parchment():
    a=const(SIZE,'#f0e9d9');g=np.random.default_rng(7)
    n=noise(501)*6+g.normal(0,2,(H,W)).astype('f')
    n+=cv.resize(g.normal(0,1.3,(H,80)).astype('f'),SIZE);n+=cv.resize(g.normal(0,.9,(78,W)).astype('f'),SIZE)
    n-=11*((X-965)**2/1000**2+(Y-450)**2/640**2);return cv.add(a,fillmat(n),dtype=cv.CV_8U)

def shine(a,x,y,r,amount=.45,c='#ffbf6f',ry=None):
    if amount<=0:return
    ry=r if ry is None else ry;x0=max(0,int(x-r*2.7));x1=min(W,int(x+r*2.7));y0=max(0,int(y-ry*2.7));y1=min(H,int(y+ry*2.7))
    if x1<=x0 or y1<=y0:return
    m=np.exp(-((X[:,x0:x1]-x)/r)**2-((Y[y0:y1]-y)/ry)**2)*np.float32(amount)
    v=a[y0:y1,x0:x1];v[:]=cv.add(v,cv.multiply(fillmat(m),tuple(map(float,bgr(c)))+(0.,),dtype=cv.CV_8U))

def flecks(a,t,number=46,strength=1,seed=396,wind=.7):
    rng=np.random.default_rng(seed);particles=rng.random((number,7));t=t+2
    for u,v,w,z,j,k,g in particles:
        x=int((W*u+wind*(10+50*w)*t+18*np.sin(t+20*v))%(W+24))-12
        y=int((H*v-(17+52*k)*t+7*np.sin(u*27+t))%(H+24))-12
        bright=strength*(.43+.42*np.sin(j*7+t*(.8+k)))*(.5+.5*w)
        if bright<.02:continue
        rad=1.1+g**3*3.5;shine(a,x,y,rad*2.6,.14*bright);shine(a,x,y,rad,bright*.88,c='#ffdd97',ry=rad*1.24)

def location(a,words,x=170,y=385,o=1,light=False):
    c=INK if light else IVORY
    txt(a,words,x,y,'song',60,11,c,o,shade=not light,vert=True)
    seal(a,x,y+len(words)*35.5+56,39,'衢州',o)

@lru_cache(3)
def vignette(level):
    d=((X-953)/1085)**2+((Y-530)/775)**2
    return fillmat((1-level*clip((d-.1)/1.2)**1.3).astype('f'))
@lru_cache(1)
def grain():
    return np.array(np.clip(np.random.default_rng(33).normal(size=(H+91,W+91))*1.27,-4,4).round(),dtype=np.int8)

def finish(a,t,level=.24):
    if level:a=cv.multiply(a,vignette(level),dtype=cv.CV_8U)
    # Just enough fine, monochrome grain to dither the sky gradients on projectors.
    n=round(t*25);dx=(29*n)%89;dy=(17*n)%91;v=grain()[dy:dy+H,dx:dx+W]
    a=cv.add(a,fillmat(v),dtype=cv.CV_8U)
    return a

def subtitles(a,t):
    for start,end in ((4.8,9.52),(12.8,31.61),(31.93,35.18),(38.4,46.4),(51.2,53.56)):
        if start<=t<=end:
            f=a[771:];m=.56*ramp(Y[771:],770,1045);f[:]=wash(f,'#041619',m*ramp(t,start-.08,start+.10)*ramp(t,end,end-.20))
            break
    for s,e,words in SUBS:
        if s<=t<e and s<54:
            o=min(ramp(t,s-.027,s+.026),ramp(e-t,0,.06))
            txt(a,words,960,972,'sans',48,3,WHITE,o,shade=True)
            return
