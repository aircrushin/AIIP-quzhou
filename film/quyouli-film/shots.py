"""Layer compositor and 17 original shots for the QuYouli short. Native timebase 25 fps."""
import math,sys,subprocess,functools,json
import numpy as np, cv2
from PIL import Image, ImageDraw, ImageFilter, ImageOps
from cut import *
from art import W,H,font,center,new,paste,cast,props
from math import sin,cos,pi
from functools import lru_cache
cv2.setNumThreads(2)
size=W,H
A=root/'assets'
bg_path=A/'broll'
GOLD='#f8d89e';PAPER='#fff3cf';INK='#173a37'
def clamp(x):return max(0,min(1,x))
def ramp(x,a=0,b=1):
    u=clamp((x-a)/(b-a));return u*u*(3-2*u)
def mix(a,b,t):return a+(b-a)*t

def camera(img,z=1,x=0,y=0):
    if z==1 and not x and not y:return img.copy()
    m=np.float32([[z,0,W*(1-z)/2+x],[0,z,H*(1-z)/2+y]])
    return Image.fromarray(cv2.warpAffine(np.asarray(img),m,size,flags=cv2.INTER_LINEAR,borderMode=cv2.BORDER_REFLECT_101))

@lru_cache(72)
def load(name,shadow):
    o=Image.open(props/(name+'.png')).convert('RGBA')
    if shadow:
        r=max(3,o.width//51);o=cast(o,r,(r//3,r),143)
    return o

@lru_cache(98)
def rotate(name,width,angle,mirror,shadow):
    a=load(name,shadow);r=(a.width//57)*3 if shadow else 0
    if mirror:a=ImageOps.mirror(a)
    s=width/(a.width-2*r);a=a.resize((max(1,round(a.width*s)),max(1,round(a.height*s))),Image.Resampling.BICUBIC)
    if angle:a=a.rotate(angle,Image.Resampling.BICUBIC,expand=True)
    return a

def item(img,name,x,y,width,angle=0,mirror=False,shadow=True):
    o=rotate(name,round(width),angle,mirror,shadow);paste(img,o,round(x-o.width/2),round(y-o.height/2))

def text(im,xy,words,fs,color=PAPER,wt=1,stroke=0):center(ImageDraw.Draw(im),xy,words,color,fs,wt,stroke)

def stamp(im,x,y,txt='衢',w=69):
    d=ImageDraw.Draw(im);d.rounded_rectangle((x-w//2,y-w//2,x+w//2,y+w//2),w//10,'#b73622',outline='#fbda98',width=2);d.rounded_rectangle((x-w//2+5,y-w//2+5,x+w//2-5,y+w//2-5),3,outline='#ef9972',width=1);text(im,(x,y),txt,int(w*.68),PAPER,0)

def field(w,h,start,end,vertical=True):
    a=np.linspace(start,end,h if vertical else w).astype('uint8');a=a[:,None,:] if vertical else a[None,:,:];return Image.fromarray(cv2.resize(a,(w,h)))

@lru_cache(None)
def gate(mode):
    n='night' if mode=='night' else 'gate';raw=Image.open(bg_path/f'shuitingmen_{n}.jpg').convert('RGB');photo=ImageOps.fit(raw,size,method=Image.Resampling.LANCZOS,centering=(.5,.27 if n=='gate' else .29))
    if n=='gate':
        photo=Image.blend(photo,field(W,H,[69,134,142],[248,174,83]),.21)
    else:photo=Image.blend(photo,Image.new('RGB',size,'#0a3f43'),.16)
    return photo

def bokeh(base,seed,count,night=False):
    rg=np.random.default_rng(seed);o=new(W,H);d=ImageDraw.Draw(o)
    for i in range(count):
        x=int(rg.integers(-40,W+60));y=int(rg.integers(310,1100));r=int(rg.uniform(12,86));c=[(255,211,126),(255,153,64),(255,239,180),(251,150,94)][i%4];al=int(rg.uniform(45,150 if night else 92));d.ellipse((x-r,y-r,x+r,y+r),c+(al,),outline=c+(min(230,al+28),),width=4)
    paste(base,o.filter(ImageFilter.GaussianBlur(10)),0,0);return base

@lru_cache(None)
def scene(name):
    if name=='table':return Image.open(work/'table.jpg').convert('RGB').crop((170,110,2090,1190))
    if name=='still':
        im=gate('night').filter(ImageFilter.GaussianBlur(9));im=Image.blend(im,Image.new('RGB',size,'#082b30'),.38);return bokeh(im,33,40,True)
    if name=='dusk':
        # Trees and gate carry the eye outward, with no artificial portrait side bars.
        im=camera(gate('day'),1.39,-350,-34).filter(ImageFilter.GaussianBlur(14));im=Image.blend(im,field(W,H,[51,116,151],[17,47,43]),.44);return bokeh(im,51,27)
    if name=='warm':
        im=field(W,H,[53,28,22],[139,60,20]);o=new(W,H);d=ImageDraw.Draw(o)
        for x in [110,263,404,633,966,1210,1535,1825]:
            d.rectangle((x,0,x+51,H),(42,32,23,210));d.ellipse((x+5,106,x+158,347),(254,150,56,239));d.ellipse((x+14,374,x+135,518),(255,203,106,180))
        paste(im,o,0,0);return bokeh(im.filter(ImageFilter.GaussianBlur(49)),202,46,True)
    if name=='plate':
        im=scene('table').copy();d=ImageDraw.Draw(im)
        for r,c in [(507,'#392115'),(488,'#b88354'),(475,'#eddfbe'),(438,'#e7dbc2'),(427,'#244849'),(420,'#eedfb9'),(411,'#446960'),(405,'#e9d1a3')]:d.ellipse((912-r,563-r,912+r,563+r),c)
        for i in range(36):
            u=i*pi/18;d.ellipse((907+457*cos(u),558+457*sin(u),917+457*cos(u),568+457*sin(u)),'#4e7563')
        item(im,'面坯',912,552,814);item(im,'辣椒',1660,394,272,12);item(im,'辣椒',1605,526,233,-13)
        for x,y,ang in [(218,230,42),(330,151,18),(230,364,74),(382,734,0),(118,321,8),(1692,872,42),(341,800,-19),(150,819,103)]:item(im,'葱花',x,y,85,ang)
        return im
    if name=='bags':
        im=scene('table').copy();item(im,'棋盘',153,762,1310,-5);item(im,'双辣',1613,420,436,-15);item(im,'多葱',1133,449,435,8);return im
    if name=='title':
        im=camera(gate('night'),1.16,32,-48).filter(ImageFilter.GaussianBlur(4));im=Image.blend(im,field(W,H,[9,50,49],[8,32,35]),.55);return bokeh(im,90,25,True)
    raise ValueError(name)

@lru_cache(None)
def shade(name):
    yy,xx=np.mgrid[-1:1:270j,-1:1:480j];m=Image.new('RGBA',size,(4,18,18,255));v=15+65*(xx**2+yy**2)**1.45/2
    if name=='left':v+=156*np.clip(.84-xx,0,1)**2
    if name=='bottom':v+=125*np.maximum((yy-.36)/.64,0)
    if name=='rim':v-=11
    m.putalpha(Image.fromarray(np.clip(v,0,238).astype('uint8')).resize(size,2));return m

def air(im,t,quantity=15):
    d=ImageDraw.Draw(im,'RGBA')
    for k in range(quantity):
        x=(191*k+511+37*sin(k+t*.69))%W;y=(k*227+919-t*(16+15*(k%4)))%(H+100)-50;r=2.6+2.5*sin(k*51+t*1.8)
        d.ellipse((x-r,y-r,x+r,y+r),(255,219,147,int(74+66*sin(k+t))))

def steam(im,x,y,t):
    a=new(420,240);d=ImageDraw.Draw(a)
    for l in range(4):
        it=(t*.45+.24*l)%1;q=1-it
        pts=[(99+69*l+21*sin(j*.14+t*3+l),222-it*147-j*1.5)for j in range(62)]
        d.line(pts,fill=(255,246,210,round(135*sin(pi*it))),width=round(13+10*q))
    paste(im,a.filter(ImageFilter.GaussianBlur(10)),x-210,y-232)

def sprinkle(im,t):
    for i in range(24):
        f=(t-(i%5)*.08)/.63
        if f<=0:continue
        x=897+189*cos(i*2.33)*(i%8+2)/9;y=535+sin(i*2.33)*185*(i%7+2)/9
        if f<1:y-=844*(1-f*f);x+=168*(1-f)
        if 1<f<1.38:y-=25*sin(pi*(f-1)/.38)
        item(im,'葱花',x,y,62 if i%2 else 67,round(42*i+min(f,1.18)*174),False,False)

@lru_cache(None)
def reader(key):return cv2.VideoCapture(str(A/f'avatar/actions/action_{key}_25fps.mp4'))

# While Xiao Li speaks, only inserts can appear. A face always comes from
# a continuous run of unmodified action frames; never animate it from volume.
li_lines = [(a, b) for _, a, b, who, _ in cues if who == '小礼']

def person(key,idx):
    cap=reader(key)
    if int(cap.get(1))!=idx:cap.set(1,idx)
    ok,a=cap.read();assert ok,(key,idx)
    alpha=cv2.resize(cv2.imread(str(work/key/f'{idx:03}.png'),0),(768,1024),interpolation=cv2.INTER_AREA)
    # The segmentation model tends to omit slender pins. Recover non-blue pixels in the pin zone.
    patch=a[233:417,447:631].astype('float32');b,g,r=cv2.split(patch)
    sky=np.clip(np.minimum((b-g-8)/18,(g-r-10)/29),0,1)*np.clip((b-60)/56,0,1)
    pin=np.uint8((1-sky)*255);pin=cv2.medianBlur(pin,3);alpha[233:417,447:631]=np.maximum(alpha[233:417,447:631],pin)
    alpha=cv2.GaussianBlur(alpha,(3,3),.6)
    pic=cv2.cvtColor(a,cv2.COLOR_BGR2RGBA);pic[:,:,3]=alpha
    return Image.fromarray(pic)

def pose(im,k,j,f,x,eyeline,height):
    if any(a <= f < b for a,b in li_lines):
        raise ValueError(f'No talking face source for frame {f}: use a cutaway.')
    pic=person(k,j);sc=height/1024
    left=round(x-375*sc);top=round(eyeline-302*sc)
    # Resize only the visible extent of the raw layer, never stretch the subject.
    cropTop=max(0,math.floor(-top/sc)-2);cropBot=min(1024,math.ceil((H-top)/sc)+2)
    pic=pic.crop((0,cropTop,768,cropBot));pic=pic.resize((round(768*sc),round(pic.height*sc)),3)
    paste(im,pic,left,round(top+sc*cropTop))

@lru_cache(None)
def board_detail():
    bd=np.array(load('棋盘',False).convert('RGB'))
    # 1600,400 in a 2000-square board is the upper-right star. Warp it to the optical centre.
    m=np.float32([[2.03,.11,990-2.03*1600-.11*400],[-.13,1.83,461+.13*1600-1.83*400]])
    bd=cv2.warpAffine(bd,m,size,borderMode=cv2.BORDER_CONSTANT,borderValue=(84,47,28));return Image.fromarray(bd)

@lru_cache(None)
def opener():
    base=gate('day').copy();base=Image.blend(base,field(W,H,[97,159,179],[243,172,90]),.13)
    tab=scene('table').crop((0,0,W,460));paste(base,tab,0,620) if tab.mode=='RGBA' else base.paste(tab,(0,620))
    ImageDraw.Draw(base).line((0,620,W,620),'#f2c283',6)
    mat=cv2.getPerspectiveTransform(np.float32([(0,0),(1999,0),(1999,1999),(0,1999)]),np.float32([(238,654),(1107,654),(1500,1251),(-214,1251)]))
    board=Image.fromarray(cv2.warpPerspective(np.array(load('棋盘',False)),mat,size));paste(base,board,0,0);return base

@lru_cache(None)
def lower():
    im=new(451,95);d=ImageDraw.Draw(im);d.rounded_rectangle((0,0,429,88),7,(12,51,51,220));d.line((10,10,10,78),GOLD,3);text(im,(210,41),'衢州 · 水亭门',48,PAPER);return im

def place_title(im,time):
    paste(im,shade('left'),0,0);d=ImageDraw.Draw(im)
    d.line((183,330,286,330),GOLD,3);text(im,(519,326),'这 一 手 ，你 先',46,GOLD);d.line((748,330,855,330),GOLD,3)
    text(im,(505,523),'衢有礼',200,PAPER,0);stamp(im,879,478,'礼',74)
    text(im,(522,714),'南 孔 圣 地  ·  衢 州 有 礼',44,GOLD)

@lru_cache(None)
def portrait():
    return Image.open(A/'avatar/quyouli_real.png').convert('RGB')

def closeup(src,x,y,width):
    h=width*H/W
    return src.resize(size,Image.Resampling.BICUBIC,box=(x,y,x+width,y+h))

def gesture(key,index,top):
    # Full-width, uninterrupted camera crop below the chin. Face never enters the crop.
    if not 472<=top<=592: raise ValueError(top)
    cap=reader(key)
    if int(cap.get(1))!=index:cap.set(1,index)
    ok,bgr=cap.read(); assert ok
    return Image.fromarray(cv2.resize(cv2.cvtColor(bgr[top:top+432],cv2.COLOR_BGR2RGB),size,interpolation=cv2.INTER_CUBIC))

def reaction(key,idx,f,bg,x,h,drift):
    im=camera(scene(bg),1.05+.035*drift,28-41*drift,-8)
    air(im,f/25,16)
    pose(im,key,idx,f,x,332,h)
    return im

def invitation(f):
    if f<100:
        progress=ramp(f,32,100)
        im=reaction('zuoyi',f-22,f,'dusk',1154-46*progress,1216+42*progress,progress)
        tag=new(540,230)
        text(tag,(211,93),'衢有礼',113,PAPER,0,2)
        stamp(tag,434,85,'礼',58)
        ImageDraw.Draw(tag).line((43,182,460,182),GOLD,2)
        tag.putalpha(tag.getchannel('A').point(lambda a:round(a*ramp(f,42,55))))
        paste(im,tag,125,510-round(15*progress))
        return im
    if f<162:
        drift=ramp(f,100,161)
        return closeup(portrait(),967+32*drift,513+30*drift,777-70*drift)
    if f<207:
        return gesture('explain',f-162+27,537)
    im=scene('table').copy()
    item(im,'棋盘',1655,514,1570,-7)
    item(im,'棋罐',725,516,999)
    return camera(im,1.08-.08*ramp(f,207,229),0,0)

def spices(f):
    # Introduce one pepper and then two as Xiao Li reveals her order.
    im=scene('table').copy()
    if f<450:
        d=ramp(f,337,387)
        item(im,'棋盘',-124,199,1550,-13)
        item(im,'提醒',1288+982*d,517+436*d,404,-9)
        item(im,'摊手',1986-821*d,538,1222,0,True)
        item(im,'青黛袖',2610-821*d,540,799,0,True)
        if f>=382:
            im=scene('table').copy()
            item(im,'面坯',249,563,1109,11)
            item(im,'辣椒',1551-361*ramp(f,382,419),414,518,5)
            item(im,'葱花',1589,840,148,19)
            item(im,'葱花',1716,720,114,-21)
            im=camera(im,1+.12*ramp(f,382,430),0,0)
        return im
    item(im,'双辣',571,422,697,8)
    item(im,'辣椒',1126,836-431*ramp(f,631,659),412,9)
    item(im,'辣椒',1512,1317-746*ramp(f,658,679),457,-13)
    steam(im,583,230,f/25)
    return camera(im,1+.085*ramp(f,630,700),-26,0)

def frame(i,j):
    start,end=frames[i-1];f=start+j;t=j/25;u=j/(end-start-1);q=ramp(u)
    if i==1 and f<34:
        im=opener().copy();h=ramp(f,1,25);ret=ramp(f,21,36);d=ramp(f,0,38)
        item(im,'棋罐',1710-258*h,751+66*h,542)
        item(im,'摊手',2262-258*h+840*ret,748+67*h,762,0,True);item(im,'青黛袖',2668-258*h+840*ret,741+67*h,522,0,True)
        im=camera(im,1.14-.14*d,-70*(1-d),-70*(1-d));paste(im,lower(),95,86);air(im,t)
    if 34<=f<229: im=invitation(f)
    if i in (4,7):im=spices(f)
    if i==12:
        im=scene('warm').copy(); im.paste(scene('table').crop((0,0,W,485)),(0,595))
        item(im,'多葱',963,1120-610*ramp(j,0,28),624,6)
        steam(im,920,196,t)
    if i==13:
        im=reaction('idle',35+j,f,'still',1054,1615+66*q,q)
        p=ramp(t,.26,1.16)-ramp(t,2.15,2.9)
        item(im,'点单',-406+617*p,1030-431*p,767,19)
    if i==15:
        if j<68:
            im=camera(gate('night'),1.08+.11*q,-43,12)
        else:
            im=gesture('recommend',17+j-68,479)
    if i==17:
        im=reaction('idle',22+j,f,'title',1403,1383+33*q,q);place_title(im,t)
    if i==3:
        im=scene('table').copy();item(im,'棋盘',1662,487,1462,-7);item(im,'棋罐',832,445,604);phase=ramp(t,.05,.86)-ramp(t,1.34,2.17);gone=ramp(t,2.12,3.54)
        x=730+202*phase-882*gone;y=503-43*phase+513*gone
        item(im,'黑子',x,y,107);item(im,'拈棋',x-413,y-5,1030)
        vibrate=(sin(t*55)*14 if .70<t<1.52 else 0);item(im,'提醒',1491+vibrate,534,341,-6)
        im=camera(im,1.03+.115*q,-112*q,12)
    if i in (5,6):
        im=scene('plate').copy()
        if i==5:
            p=ramp(t,.12,.99);r=ramp(t,1.05,2.67);back=ramp(t,2.91,3.74)
            item(im,'摊手',2513-p*696-r*467+1251*back,581+130*r,978,0,True)
            im=camera(im,1.09+.16*q,-80+138*q,4)
        else:
            sprinkle(im,t-1.89);item(im,'青黛袖',2250-267*sin(q*pi),264,644,-19,True);im=camera(im,1.51-.26*q,68,35)
    if i==8:
        im=scene('table').copy();p=ramp(t,.10,1.63);item(im,'双辣',1482,341,399,-13)
        item(im,'摊手',1536-293*p,532+82*p,901,1,True);item(im,'青黛袖',2109-283*p,507+87*p,628,0,True)
        item(im,'多葱',1036-287*p,315+212*p,493+120*q,8);steam(im,812,265,t);im=camera(im,1.06+.036*q,41-66*q,0)
    if i in (9,10):
        v=t if i==9 else 4+t;hold=ramp(v,0,1.52);pull=ramp(v,1.68,2.84);z=ramp(v,2.97,4.6);switch=(v>=4.8);back=ramp(v,4.87,6.64)
        if not switch:
            im=scene('table').copy();item(im,'棋盘',1360,406,1350,0)
        else:im=camera(gate('night'),1.315-.275*back,-204+167*back,47-30*back)
        x=826-472*back;y=525+365*back
        item(im,'摊手',x-26,y,1786)
        ax=x+364*(1-hold);ay=y-277*(1-hold)
        item(im,'黑子',ax,ay,200)
        item(im,'拈棋',ax+743+2390*pull,ay-6,1850,0,True)
        item(im,'青黛袖',ax+1745+2390*pull,ay,1252,0,True)
        # Make the retained stone fill the frame, then exit its reflection into the second year.
        if z>.001 and back<1:
            s=z*(1-back);w=round(200+2430*s*s);p=load('黑子',False);m=np.float32([[w/480,0,ax-w/2+119*s],[0,w/480,ay-w/2+18*s]])
            paste(im,Image.fromarray(cv2.warpAffine(np.asarray(p),m,size)),0,0)
        if switch and v>5.24:
            layer=new(910,260);text(layer,(450,111),'一年后 · 水亭门',84,PAPER,1,3);ImageDraw.Draw(layer).line((146,190,726,190),GOLD,2)
            layer.putalpha(layer.getchannel('A').point(lambda n:round(n*ramp(v,5.24,5.57))));paste(im,layer,968,728)
    if i==11:
        im=scene('warm').copy();im.paste(scene('table').crop((0,0,W,490)),(0,654));item(im,'烤饼',1563,808,442);item(im,'烤饼',1249,899,334);steam(im,1410,683,t)
        h=ramp(t,.08,.95);item(im,'点单',482,1405-719*h,1060,46);air(im,t)
    if i==14:
        im=scene('bags').copy();p=ramp(t,.07,1.37);x=-835+1233*p;item(im,'摊手',x-20,542,1160);item(im,'黑子',x,542,155);im=camera(im,1.025+.055*q,23*q,-12*q)
    if i==16:
        im=board_detail().copy();p=ramp(t,.16,1);pull=ramp(t,1.005,1.79);x=990-125*(1-p);y=461-210*(1-p)
        item(im,'黑子',x,y,192+round(38*(1-p)));item(im,'拈棋',x-726-1424*pull,y+6-477*pull,1808);im=camera(im,1.03+.072*q,0,0)
    # Hold the listener's face through the visitor's replies. Leave two frames of air
    # before the next off-camera line, and keep each recorded action at 25 fps.
    if 286<=f<337:
        d=ramp(f,286,336)
        im=reaction('idle',f-281,f,'dusk',1010-58*d,1490+48*d,d)
    if 432<=f<490:
        d=ramp(f,432,489)
        im=reaction('explain',f-406,f,'warm',1085-49*d,1190+30*d,d)
    if 746<=f<790:
        d=ramp(f,746,789)
        im=reaction('recommend',f-722,f,'warm',1030+28*d,1395+29*d,d)
    paste(im,shade('rim'),0,0)
    return im

def sample():
    contact=Image.new('RGB',(1500,6*302+88),'#0e292b');d=ImageDraw.Draw(contact)
    d.text((34,15),'这一手，你先   /   衢有礼',PAPER,font=font(38,0));d.text((1462,40),'动 态 分 镜    ·    17 镜    /    60 秒',GOLD,font=font(26),anchor='rm')
    for i,(a,b) in enumerate(frames,1):
        j=round((b-a-1)*({2:.51,3:.36,6:.75,7:.7,9:.48,10:.85,12:.8,13:.62,15:.59,16:.59}.get(i,.57)))
        pic=frame(i,j)
        if i==17:pic.save(version/'poster.jpg',quality=96,subsampling=0)
        x=22+(i-1)%3*491;y=88+(i-1)//3*302;contact.paste(pic.resize((473,266),1),(x,y));d.text((x,y+270),f'{i:02d}    {names[i-1]}',PAPER,font=font(21));d.text((x+473,y+284),timecode(a)[3:],GOLD,font=font(20),anchor='rm')
    d.text((1241,1690),'棋子你带着，',PAPER,font=font(38),anchor='mm');d.text((1241,1758),'棋盘我留着。',PAPER,font=font(38),anchor='mm')
    contact.save(version/'contact.jpg',quality=93,subsampling=0)

def render(i):
    a,b=frames[i-1];out=clip(i);tmp=work/f'render{i:02d}.mp4'
    cmd=['ffmpeg','-v','error','-nostdin','-y','-f','rawvideo','-pixel_format','rgb24','-video_size','1920x1080','-framerate','25','-i','pipe:0','-vf','scale=out_color_matrix=bt709:out_range=tv,format=yuv420p','-c:v','libx264','-threads','4','-preset','veryfast','-crf','16','-colorspace','bt709','-color_trc','bt709','-color_primaries','bt709','-movflags','+faststart','-an',str(tmp)]
    with subprocess.Popen(cmd,stdin=subprocess.PIPE) as process:
        for j in range(b-a):process.stdin.write(frame(i,j).tobytes())
        process.stdin.close();assert process.wait()==0
    tmp.replace(out);print(out,b-a,'frames',flush=True)
if __name__=='__main__':
    if len(sys.argv)==1:sample()
    else:
        for k in (list(range(1,18)) if sys.argv[1]=='all' else map(int,sys.argv[1:])):render(k)
