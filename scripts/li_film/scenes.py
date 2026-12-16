"""Sequence, matched moves, paper landscapes, and portrait framing."""
from finish import *

@lru_cache(2)
def mountain_layers(dark):
    # Spare, original layered brush silhouettes. The paths are painted on a long strip.
    r=np.random.default_rng(737);xs=np.arange(2370);out=[]
    for j in range(4):
        ys=np.array([0,43,-10,-24,31,-2,-61,-87,-54,-98,-103,-47,-33,-72,-125,-170,-183,-120,-63,-41,0])
        ridge=np.interp(xs,np.linspace(0,2369,len(ys)),np.roll(ys,4*j))+j*91
        ridge=570+ridge*(1+.04*j)+np.sin(xs*.005+j*3)*43
        for scale,mag in [(36,16),(96,9),(252,4),(700,2.5),(2370,1.35)]:
            ridge+=np.interp(xs,np.linspace(0,2369,scale),r.normal(0,mag,scale))
        v=np.arange(1080,dtype='f')[:,None]-ridge[None,:].astype('f');m=clip(v/3+.1)*clip(1-v/(231+j*50))
        m*=clip(1+noise(49+j,1080,2370)*.5);out.append((m*255).astype('uint8'))
    return out

def hills(a,t,dark=False,opacity=1):
    for j,mask in enumerate(mountain_layers(dark)):
        x=int(63+(t*.57+2)*(3+j*2));m=mask[:,x:x+W].astype('f')/255
        a[:]=wash(a,['#53726a','#174040','#133e3b','#072625'][j] if not dark else ['#67918a','#57867f','#52817b','#527d74'][j],m*(.1+.065*j)*opacity*(.48 if dark else 1))

@lru_cache(1)
def nightbase():
    a=const(SIZE,'#092424');v=np.exp(-((X-1400)/890)**2-((Y-260)/610)**2)
    a=wash(a,'#537e82',.77*v)
    a=cv.add(a,fillmat(noise(673)*3.3),dtype=cv.CV_8U)
    return a

@lru_cache(1)
def backdrop():
    a=nightbase().copy();hills(a,7,True,.85);return a

def teal(a):
    b=grade(a,'skin');r=cv.subtract(a[:,:,0],a[:,:,2]);m=clip((r.astype('f')-22)/87)*clip((a[:,:,1].astype('f')-62)/71)
    return wash(b,'#366575',m*.72)

def star(a,x,y,f):
    if f<=0:return
    shine(a,x,y,42,.45*f);shine(a,x,y,5,1*f,c='#feefc9');shine(a,x,y,56,.48*f,ry=1.1)

def portrait(src,sec,t,zoom=1,cy=None,wide=False,moon=False,frac=False):
    # Only original clean image rectangles, never the old HUD or baked-in titles.
    frame=video(src,sec,frac); x1,y1,x2,y2={
         's':(27,153,1054,1514),'x':(28,128,1052,1170),'d':(29,152,1050,1510),'b':(1000,0,1920,949),
         'zuoyi':(0,0,768,1024),'idle':(0,0,768,1024),'explain':(0,0,768,1024),'recommend':(0,0,768,1024)}[src]
    body=teal(frame[y1:y2,x1:x2]);h,w=body.shape[:2];s=H/h*zoom
    if cy is None:cy=.45
    ty=(H-h*s)*cy
    tx=(W-w*s) if not wide else (W-w*s)*.91
    b=warp(body,s,tx,ty,edge=cv.BORDER_REPLICATE)
    a=backdrop().copy()
    if moon:
        # The arc brackets the figure, with an opening behind the calligraphic lockup.
        arc=a.copy()
        for start,end in ((102,142),(224,268)):
            cv.ellipse(arc,(1386,536),(593,593),0,start,end,bgr('#e5c587'),2,cv.LINE_AA)
        a=dissolve(a,arc,.55)
    d=180 if wide else 222
    m=ramp(X,tx+1,tx+d)*ramp(X,tx+w*s+1,tx+w*s-87) if wide else ramp(X,tx+1,tx+d)
    m=m*(1-.60*ramp(X,tx+473,tx+26))
    if wide:
        # Keep the gold cuff opaque through the bow, feather the sky only.
        cuff=ramp(Y,577,808)*ramp(X,tx+3,tx+53)*ramp(X,tx+w*s-6,tx+w*s-85)
        m=1-(1-m)*(1-cuff)
    a=blend(a,b,np.broadcast_to(m,(H,W)).copy())
    if wide:
        z=ramp(X,tx+w*s-122,tx+w*s+12)
        a=wash(a,'#0a2c32',z*.50)
    shine(a,1650,131,427,.085);flecks(a,t,29,.52)
    return a

def intro(t):
    if t<1.60:
        u=t/1.6;a=lens(plate('lanke_weiqi','dark'),1160-223*move(u),984-32*u,834+20*u)
        if t<.4:
            a=dissolve(cv.resize(cv.resize(a,(130,74),interpolation=cv.INTER_AREA),SIZE,interpolation=cv.INTER_CUBIC),a,ramp(t,0,.35))
        a=wash(a,'#071c1c',.4*ramp(X,1100,95)+.20*ramp(Y,666,62));shine(a,1690,460,621,.13)
        flecks(a,t,22,.50);return a
    if t<3.20:
        u=move((t-1.6)/1.6);a=lens(plate('face','skin'),1090-86*u,1058+51*u,689+36*u)
        a=wash(a,'#052524',.39*ramp(X,1430,1890))
        star(a,960+(1280-1058-51*u)*W/(1090-86*u),540+(714-689-36*u)*W/(1090-86*u),float(np.exp(-((t-2.36)/.28)**2)))
        label,at='棋子簪',1.6
    else:
        u=move((t-3.2)/1.6);a=lens(plate('face','skin'),1020+135*u,1028-44*u,1270+77*u)
        a=wash(a,'#042321',.45*ramp(X,1390,1900));shine(a,315,391,429,.12)
        label,at='青瓷黛',3.2
    f=ramp(t,at,at+.32)*ramp(t,at+1.60,at+1.39);txt(a,label,1735,463,'song',58,14,IVORY,f,shade=True,vert=True);seal(a,1735,624,39,'小礼',f)
    return a

def introduce(t):
    u=move((t-4.8)/2.72);a=portrait('s',1.16+t-4.8,t,1.30+.075*u,.28)
    f=ramp(t,4.83,5.94)
    brand(a,532,411,f,.99)
    return a

def bow(t):
    u=clip((t-7.48)/5.32);sec=.48+u*4.57
    a=portrait('zuoyi',sec,t,1.22-.132*move(u),.48,True,True,True)
    if t<9.6:
        z=ramp(t,7.48,7.86)*ramp(t,9.58,9.12)
        txt(a,'作揖礼',536,489,'song',108,25,IVORY,z);seal(a,785,510,47,'南孔',z)
    f=ramp(t,9.12,10.35);x=522
    txt(a,'一揖入衢州',x,467+22*(1-f),'ink',166,5,GOLD,rough=True,reveal=f,o=ramp(t,9.15,9.59))
    txt(a,'南孔圣地  ·  衢州有礼',x,653,'song',38,9,IVORY,ramp(t,9.85,10.44));seal(a,953,500,45,'衢州',ramp(t,10.22,10.5))
    flecks(a,t,25,.87,165);return a

@lru_cache(1)
def painted_peak():
    a=plate('jianglang_mountain','jade');gray=cv.cvtColor(a,cv.COLOR_BGR2GRAY).astype('f')
    mask=clip((199-gray)/98)*ramp(np.arange(len(a),dtype='f')[:,None],940,385)
    return a,mask

def water(a,t):
    # Reflection movement only below the pond's far bank.
    h,w=405,1900;y0=H-h
    y,x=np.mgrid[:h,:w].astype('f');k=ramp(y,0,180)*ramp(x,1030,495)
    dy=k*(2.2*np.sin(.11*y+.021*x+3.7*t)+1.2*np.sin(.25*y-.016*x+4.22*t)+.7*np.cos(.41*y+.2*t))
    a[y0:,:w]=cv.remap(a[y0:,:w],x+.5*dy,y+dy,cv.INTER_LINEAR,borderMode=cv.BORDER_REFLECT_101)

def garden(t):
    u=move(clip((t-12.8)/2.82));a=crop(plate('quzhou_garden','jade'),1.11+.105*u,.86-.46*u,.40+.10*u)
    water(a,t);a=wash(a,'#102821',.30*ramp(X,670,1));mist(a,t,450,720,1570,412,.28)
    shine(a,681-241*u,169,520,.18);flecks(a,t,25,.67,31,-1)
    return a

def travel(t):
    if t<15.68:return garden(t)
    if t<17.2:
        u=(t-15.68)/1.52;a=crop(plate('nianbadu_town','sun'),1.04+.23*move(u),.47,.70)
        shine(a,880,230,420,.23);mist(a,t,905,590,867,520,.27);return a
    if t<18.6:
        u=(t-17.2)/1.4;a=crop(plate('confucius_siluge','red'),1.64-.28*move(u),.51,.49)
        flecks(a,t,32,.46);return a
    if t<20.8:
        u=(t-18.6)/2.2;a=crop(plate('confucius_temple','sun'),1.14-.125*move(u),.52,.57-.31*u)
        a=wash(a,'#081f22',.52*ramp(X,536,0));shine(a,1610,112,481,.17);flecks(a,t,42,.78,56)
        location(a,'孔氏南宗家庙',174,427,ramp(t,18.61,18.99));return a
    if t<22.8:
        u=(t-20.8)/2;a=crop(plate('lanke_weiqi','dark'),1.03+.11*move(u),.43+.31*u,.80-.35*u)
        a=wash(a,'#100f0c',.57*ramp(X,534,0));location(a,'烂柯棋韵',174,430,ramp(t,20.81,21.10));return a
    u=clip((t-22.8)/2.8);a=crop(plate('xianla_braised','red'),1.52-.37*move(u),.68-.19*u,.59-.14*u)
    a=wash(a,'#1f110e',.64*ramp(X,565,0));shine(a,1410+70*u,238,444,.13)
    for i in range(3):mist(a,t*2,645+i*360+84*math.sin(2*t+i),398-80*u+59*i,640+122*i,1032,.27,'#ffe7c9',41+i)
    location(a,'三头一掌',174,430,ramp(t,22.81,23.11));return a

def foodie(t):
    u=move((t-25.6)/3.2);a=portrait('x',min(56.40,t-25.60+53.52),t,1.11+.055*u,.53)
    # The beginning of a sentence and its last word occupy different beats.
    f=ramp(t,25.65,26.1);txt(a,'怕辣？',463,373,'song',94,13,IVORY,f)
    f=ramp(t,27.1,27.65);txt(a,'微辣哦',475,583,'ink',157,7,GOLD,f,rough=True,reveal=f);seal(a,752,616,43,'小礼',f)
    return a

def gates(t,night=False):
    if not night:
        u=move(clip((t-28.8)/3.2));a=crop(plate('shuitingmen_gate','sun'),1.03+.30*u,.438,.45-.24*u)
        dusk=ramp(t,29.6,32.06);a=wash(a,'#072843',dusk*.46);shine(a,1470-240*u,140,712,.27*ramp(t,31.84,30.61));return a
    u=move(clip((t-31.6)/3.6));a=crop(plate('shuitingmen_night','dark'),1.15-.135*u,.6,.05+.18*u)
    # Lantern halation, not a new light source.
    l=cv.resize(a,(380,214),interpolation=cv.INTER_AREA);glow=cv.GaussianBlur(cv.subtract(l,(90.,93.,94.,0.)),(0,0),6)
    a=cv.addWeighted(a,1,cv.resize(glow,SIZE),.66+.08*np.sin(4*t),0)
    shine(a,931,344,532,.10+.022*np.cos(5*t));flecks(a,t,122,.65,68);flecks(a,t,26,.88,701,-.3)
    location(a,'水亭门',166,390,ramp(t,32.24,32.69));return a

def paper_scene(t,kind=0):
    a=parchment().copy();hills(a,t)
    u=clip((t-35.2)/3.2)
    # Moon window cut from paper. Clean source footage lives behind the cutout.
    cx,cy=1378,501;radius=389+30*move(u)
    m=(X-cx)**2+(Y-cy)**2;alpha=ramp(m,(radius+.75)**2,(radius-.75)**2)
    s=radius/344
    body=teal(video('explain',.33+t-35.2));body=warp(body,s,cx-383*s,cy-421*s)
    a=blend(a,body,alpha)
    cv.circle(a,(cx,cy),round(radius+13),bgr('#997238'),2,cv.LINE_AA)
    f=ramp(t,35.22,35.9);txt(a,'同一个小礼',513,351+22*(1-f),'song',89,17,INK,f)
    f=ramp(t,35.68,36.6);txt(a,'四声问候',515,551,'ink',161,8,INK,f,rough=True,reveal=f);seal(a,878,604,51,'衢州',f)
    return a

@lru_cache(4)
def edge_ill(k):
    bg=parchment().copy();hills(bg,2*k,False,1.14)
    p,m=painted_peak();s=.82;dy=212+20*k;b=warp(p,s,-391+51*k,dy);mask=warp(m,s,-391+51*k,dy,edge=cv.BORDER_CONSTANT)
    bg=blend(bg,b,mask*.37);return bg

def greetings(t):
    cuts=[38.4,40.,42.,44.8,46.4];j=sum(t>=s for s in cuts[1:-1]);start=cuts[j];u=clip((t-start)/(cuts[j+1]-start));e=move(u)
    name=['视频号','小红书','哔哩哔哩','抖音'][j];src='sxbd'[j]
    x1,y1,x2,y2=[(32,222,1048,1322),(33,129,1047,1173),(1040,14,1910,937),(37,166,1043,1265)][j]
    sec=t-start;head=video(src,sec)[y1:y2,x1:x2]
    b=crop(teal(head),1.018+.035*e,.5,.26,(975,H))
    photo_name=['quzhou_garden','nianbadu_town','lanke_weiqi','shuitingmen_night'][j];v=plate(photo_name,['jade','sun','dark','dark'][j]);a=edge_ill(j).copy()
    col=458;right=1920-975-col
    z=crop(v,1.12+.045*u,[.47,.42,.51,.50][j]+.105*e,[.4,.48,.89,.35][j],(right,H))
    z=wash(z,'#0c2724',np.full((H,right),.14,'f'))
    place(a,b,col,0);place(a,z,col+975,0)
    for i in [col,col+975]:cv.line(a,(i,0),(i,H),bgr('#ddc692'),2)
    txt(a,name,col/2,472-15*e,'bold',82,18,INK,vert=True);seal(a,col/2,473+49*len(name)+69,47,['其一','其二','其三','其四'][j]);return a

def examples(t):
    # Four originals continue playing on their own timelines; two intact graphic covers.
    u=clip((t-46.4)/4.8);m=move(u);a=nightbase().copy();hills(a,t,True,.88)
    for i,(k,x,y,w,h,off) in enumerate([('s',116,282,286,509,8.34),('x',423,282,382,509,10.30),('d',826,282,286,509,4.27),('b',1133,282,671,377,16.15)]):
        f=ramp(t,46.35+.098*i,46.94+.098*i);body=video(k,off+4.80*u)
        z=cv.resize(body,(w,h),interpolation=cv.INTER_AREA);top=int(y+(1-f)*68)
        place(a,z,x,top,opacity=f);txt(a,['视频号','小红书','抖音','哔哩哔哩'][i],x+w/2,(top+h)+48,'light',31,4,IVORY,f)
    # The two larger covers replace only the right-hand original after two beats.
    f=ramp(t,48.56,49.05)
    if f>0:
        right=nightbase()[:,1120:].copy()
        a[:,1120:]=dissolve(a[:,1120:],right,f)
        for i,(k,x,y,w,h) in enumerate([('wechat_mp',1134,333,391,167),('weibo',1550,286,260,260)]):
            z=cv.resize(photo(k),(w,h),interpolation=cv.INTER_AREA);place(a,z,x,y+int((1-f)*40),opacity=f)
            txt(a,['微信公众号','微博'][i],x+w/2,620,'light',31,4,IVORY,f)
        txt(a,'双端图文',1468,839,'light',31,4,IVORY,f)
    else:pass
    txt(a,'一个选题，六端相见',960,152+21*(1-ramp(t,46.4,46.84)),'song',74,14,IVORY,ramp(t,46.4,46.84))
    txt(a,'四支视频   ·   六套封面与文案',960,966,'song',38,6,GOLD,ramp(t,46.90,47.35));return a

def question(t):
    sec=38.88+t-51.20;u=clip((t-51.2)/2.4)
    # A direct cut to the viewer, followed by a breath on the original smile.
    a=portrait('d',min(sec,40.6),t,1.16+.07*move(u),.38)
    txt(a,'下一站',508,389,'song',78,14,IVORY,ramp(t,51.2,51.63))
    f=ramp(t,51.51,52.31);txt(a,'你来选',504,572,'ink',168,10,GOLD,f,rough=True,reveal=f);return a

def closer(t):
    u=clip((t-53.6)/6.4);sec=.09+u*5.01
    a=portrait('zuoyi',sec,t,1.06+.13*move(u),.51,True,True,True)
    f=ramp(t,53.76,55.32);brand(a,538,420,f,1.10,tag=False)
    f=ramp(t,54.14,54.88);txt(a,'南孔圣地',394,650,'song',53,8,IVORY,f)
    f=ramp(t,55.23,55.91);txt(a,'·',542,650,'song',54,0,GOLD,f);txt(a,'衢州有礼',688,650,'song',53,8,IVORY,f)
    txt(a,'衢州文旅 AI 数字人',541,783,'light',33,8,GOLD,ramp(t,56.40,57.23))
    flecks(a,t,39,.72,291);return a

CUTS=[(0.,intro),(4.8,introduce),(7.48,bow),(12.80,travel),(25.60,foodie),(28.8,gates),(32.,lambda t:gates(t,True)),(35.2,paper_scene),(38.4,greetings),(46.4,examples),(51.2,question),(53.6,closer)]

def render(t):
    fun=next(f for s,f in reversed(CUTS) if t>=s);a=fun(t)
    # Wide wipes are made by advecting the edge through paper fibres, never by dropping to black.
    if 12.48<=t<12.8:
        p=ramp(t,12.48,12.8);m=ramp(1-X/W+.14*noise(8)+1.8*p,1.30,1.53);a=blend(a,garden(t),m)
    if 31.56<=t<32:
        p=ramp(t,31.56,32);a=dissolve(a,gates(t,True),p);shine(a,947,392,1092,.235*math.sin(math.pi*p))
    if 34.84<=t<35.2:
        p=ramp(t,34.84,35.2);m=ramp(X/W+.16*noise(8)+1.8*p,1.32,1.58);a=blend(a,paper_scene(max(34.88,t)),m)
    level=.10 if 35.2<=t<46.4 else .24
    a=finish(a,t,level);subtitles(a,t)
    if t<.24:a=dissolve(const(SIZE,'#030807'),a,.21+.79*ramp(t,0,.24))
    if t>59.50:a=dissolve(a,const(SIZE,'#040f10'),ramp(t,59.5,59.95))
    return a
