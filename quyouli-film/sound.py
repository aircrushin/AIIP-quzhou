"""Make two timing-guide voices and all-original instrumental and foley stems, locally."""
import math, subprocess, hashlib, csv
import numpy as np
from scipy import signal
import soundfile as sf
from cut import *

S=48000;N=60*S;step=S//25
rng=np.random.default_rng(216)
def time(d):return np.arange(round(S*d))/S
def norm(x):return x/(np.max(np.abs(x))+1e-8)
def gain(x,db):return x*10**(db/20)
def fade(x,in_s=.007,out_s=.024):
    x=x.copy();n=min(round(S*in_s),len(x)//2);m=min(round(S*out_s),len(x)//2)
    if n:x[:n]*=np.linspace(0,1,n)**2
    if m:x[-m:]*=np.linspace(1,0,m)**2
    return x
def save(path,x):
    assert np.isfinite(x).all() and abs(x).max()<=1.0,(path,abs(x).max())
    sf.write(path,x,S,subtype='PCM_16')

def speech(n,who,txt,span):
    name='Tingting' if who=='小礼' else 'Reed (中文（中国大陆）)'
    speed={1:185,3:164,5:183,6:158,10:163,13:150,18:148,19:142}.get(n,170)
    # Use the standard Mandarin homophone only for the synthetic pronunciation of the surname.
    spoken=txt.replace('衢州','渠州').replace('衢有礼','渠有礼')
    recorded=Path('recordings')/f'{n:02d}.wav'
    if recorded.is_file():
        x,r=sf.read(recorded,always_2d=True);x=x.mean(axis=1)
    else:
        key=hashlib.sha256((name+str(speed)+spoken).encode()).hexdigest()[:10];p=work/f'voice_{n:02d}_{key}.aiff'
        if not p.is_file():subprocess.run(['say','-v',name,'-r',str(speed),'-o',str(p),spoken],check=True)
        x,r=sf.read(p,always_2d=True);x=x.mean(axis=1)
    assert np.max(abs(x))>.005
    x=signal.resample_poly(x,S//math.gcd(r,S),r//math.gcd(r,S));x=signal.sosfilt(signal.butter(2,82,btype='highpass',fs=S,output='sos'),x)
    active=np.flatnonzero(abs(x)>np.max(abs(x))*.009);x=x[max(0,active[0]-480):active[-1]+1176]
    target=span-1104;ratio=len(x)/target
    if ratio>1 or ratio<.84:
        tempo=ratio*1.018 if ratio>1 else max(.86,ratio/.89)
        cmd=['ffmpeg','-nostdin','-v','error','-f','f32le','-ar',str(S),'-ac','1','-i','pipe:0','-af',f'atempo={tempo:.6f}','-f','f32le','-ac','1','pipe:1']
        x=np.frombuffer(subprocess.check_output(cmd,input=x.astype('<f4').tobytes()),'<f4').astype(float)
    if len(x)>target:x=signal.resample(x,target)
    a=.141/(np.sqrt(np.mean(x*x))+1e-9);x=fade(.81*np.tanh(a*x/.81))
    pad=min(round(.08*S),(span-len(x))//2);result=np.zeros(span);result[pad:pad+len(x)]=x
    assert len(x)>S*.32 and len(x)+pad<=span
    return result, len(x)/S,ratio


def pluck(midi,duration=2.8):
    t=time(duration);f=440*2**((midi-69)/12);wave=np.zeros_like(t)
    for k,a in enumerate([1,.58,.37,.21,.14,.08,.05,.03],1):
        ph=2*np.pi*f*k*(1+.00009*k*k)*(t+.00032*(1-np.exp(-t*33)))
        wave+=a*np.exp(-t*(1.45+.44*k))*(np.sin(ph)+.26*np.sin(ph*1.0019))
    wave+=.14*rng.normal(0,1,len(t))*np.exp(-t*113)
    return fade(norm(wave),.0018,.076)
def air(d,lo=270,hi=4700):
    t=time(d);return norm(signal.sosfilt(signal.butter(3,(lo,hi),btype='bandpass',fs=S,output='sos'),rng.normal(0,1,len(t))))
def knock(pitch,d=.35):
    t=time(d);x=0
    for k,g,l in [(1,1,44),(2.85,.7,76),(4.15,.6,95),(5.76,.37,147)]:x+=g*np.cos(2*np.pi*t*pitch*k)*np.exp(-t*l)
    return norm(x+1.65*air(d,1200,7900)*np.exp(-t*180))
def add(bus,x,at,level=1.,pan=0):
    index=round(at*S);m=min(len(x),len(bus)-index);x=x[:m];v=bus[index:index+m]
    if v.ndim==1:v+=x*level
    else:
        p=np.asarray(pan)*.72;p=p[:m] if p.ndim else p;v[:,0]+=x*level*np.sqrt(1-p);v[:,1]+=x*level*np.sqrt(1+p)

def voices():
    voice={'小礼':np.zeros(N),'游客':np.zeros(N)}
    with (extras/'录音单.csv').open('w',encoding='utf-8-sig',newline='') as st:
        writer=csv.writer(st);writer.writerow(['序号','角色','入点（时:分:秒:帧）','出点（不含）','时长秒','台词','录音提示','替换文件名'])
        tips=['抬眼，像听见个有趣的传说','作揖，温和地纠正','笑着邀请，句中留停顿','突然看手机，微急','叫住对方','真诚地问，不要故意逗笑','小心翼翼地问','转身向摊主点单','多葱稍重','我那个后停半拍，双倍辣忍着笑','像递给朋友一样','舍不得走','轻声，两句对仗','走回熟悉的摊位','抢答，学第9句','接话，学第10句','小礼后停顿，带笑','轻松回应第一句','轻声邀请，你先说慢些']
        for n,a,b,who,txt in cues:
            x,d,ratio=speech(n,who,txt,(b-a)*step);voice[who][a*step:b*step]=x
            save(lines/f'{n:02d}_{who}.wav',x);writer.writerow([n,who,timecode(a),timecode(b),(b-a)/25,txt,tips[n-1],f'{n:02d}.wav'])
            print(n,who,txt,f'{d:.2f}s / {(b-a)/25:.2f}s; source ratio {ratio:.2f}')
    for i,key in enumerate(voice,1):save(tracks/f'0{i}_{key}试配.wav',voice[key]);
    return voice['小礼']+voice['游客']

def score():
    bed=np.zeros((N,2),np.float32)
    for at,midi,level,pan in [(4.08,62,.095,-.22),(5.04,69,.075,.16),(6.34,74,.088,.36),(7.55,57,.064,-.18),(8.1,66,.044,.11),(15.15,76,.05,-.25),(16.78,69,.084,.26),(17.64,62,.061,-.15),(28.25,57,.068,-.2),(29.04,66,.065,.22),(30.08,69,.046,.19),(31.7,50,.095,-.22),(32.33,57,.068,-.36),(33.52,62,.066,.19),(34.47,69,.071,.17),(35.8,74,.067,.4),(37.2,78,.081,-.25),(38.27,76,.038,.13),(43.66,69,.052,.24),(45,74,.052,-.22),(46.57,64,.07,.24),(47.24,62,.09,-.26),(48.20,69,.078,.22)]:
        add(bed,pluck(midi),at,level,pan)
    for k,note in enumerate([62,69,74,76,78,76,69,64,62,69,71,74,78,81,78,74,71,69,64,62]):
        at=18.0+k*.48
        add(bed,pluck(note,1.41),at,.085 if k%4==0 else .046,(-1)**k*.37)
        if not k%4:add(bed,pluck([50,47,45,50,47][k//4],2.09),at,.095,-.16)
    for at,midi,d in [(4.01,50,5.19),(18,50,3.80),(21.8,47,3.75),(25.53,45,2.53),(28,50,3.50),(31.60,47,3.40),(35.00,52,3.95),(44.00,45,3.07),(47.08,50,5.6)]:
        t=time(d);f=440*2**((midi-69)/12);x=np.sin(np.pi*t/d)**.62*(np.sin(2*np.pi*t*f)+.43*np.sin(2*np.pi*t*f*1.502)+.37*np.sin(2*np.pi*t*f*2.006))
        add(bed,x,at,.019,.08)
    for off in [.087,.171,.313]:
        n=round(S*off);bed[n:]+=bed[:-n,::-1]*.113
    bed[round(S*53):]=0
    return bed

def fx():
    bus=np.zeros((N,2),np.float32);log=[]
    def cue(label,x,at,level,pan=0):
        x=fade(norm(x),.0002,.027);add(bus,x,at,level,pan);n=len(log)+1
        save(sfx/f'{n:02d}_{label}.wav',x*.76);log.append((label,at,len(x)/S))
    r=np.zeros(round(1.12*S));
    for offset,ph,l in [(0,1480,.7),(.064,1980,.64),(.15,1630,.45),(.214,1830,.22),(.367,1996,.27),(.433,1420,.36),(.818,1650,.19)]:add(r,knock(ph,.19),offset,l)
    cue('罐中黑子',r,.08,.14,.36)
    t=time(.65);x=np.sin(2*np.pi*t*151)+.25*np.sin(2*np.pi*t*302);cue('手机两振',x*((t<.21)+((t>.31)&(t<.54))),9.86,.054,.45)
    t=time(2.18);cue('行李轮',air(2.18,95,1240)*np.sin(np.pi*t/2.18)**.8*(.6+.4*np.sin(2*np.pi*(12*t-2*t**2))),12.12,.082,np.linspace(-.7,.4,len(t)))
    x=knock(1955,.32);add(x,knock(1715,.13),.104,.81);cue('炉边铁夹',x,17.63,.12,.2)
    t=time(10.7);x=air(10.7,1200,8500)*.17
    for at in rng.uniform(0,10.43,168):add(x,knock(rng.uniform(430,1750),.06),at,rng.uniform(.018,.09))
    cue('炉火',x*np.sin(np.pi*t/10.7)**.55,17.52,.052,-.36)
    x=knock(181,.57);add(x,knock(135,.32),.181,.77);cue('拍面',x,20.99,.13,.12)
    t=time(.98);x=air(.98,1745,9500)*np.sin(pi*t/.98)**.7*(.62+.37*np.cos(t*40+np.sin(t*42)));cue('撒葱',x,23.96,.049,-.13)
    t=time(1.44);x=air(1.44,620,6900)*np.sin(pi*t/1.44)**.6*(.58+.33*np.sin(43*t+.56*np.cos(127*t)));cue('纸袋',x,27.78,.11,.17)
    t=time(2.97);x=1.1*air(2.97,68,790)+.27*air(2.97,1200,3300)+.12*np.sin(2*pi*(228*t-19*t*t));cue('过车',x*np.sin(pi*t/2.97)**2,35.52,.126,np.linspace(-.91,.91,len(t)))
    cue('熟悉的铁夹',knock(1930),38.83,.119,.2)
    t=time(1.83);x=np.zeros_like(t);add(x,knock(531),0,.9);add(x,knock(224,.66),0,1.1);add(x,knock(2100),0,.37);x+=.13*pluck(74,1.83)*np.exp(-t*1.3)
    for a,b in [(.044,.117),(.095,.08),(.166,.05),(.275,.046)]:
        m=round(a*S);x[m:]+=b*x[:-m]
    cue('第一手_落子',x,56,.46,0)
    t=time(60);x=air(60,100,950)+.32*air(60,2100,5300);mask=np.interp(t,[0,.12,12,16,18,27,34,37,42,51,54,56.69,57.4,59.2,60],[.1,1,.73,.54,.24,.18,.37,.42,.64,.23,0,0,.6,.63,0]);add(bus,x*mask,0,.029,.12)
    with (extras/'音效点位.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.writer(f);w.writerow(['音效','入点秒','时长秒']);w.writerows(log)
    return bus

if __name__=='__main__':
    pi=np.pi;v=voices();bed=score();effects=fx();save(tracks/'03_原创拨弦.wav',bed);save(tracks/'04_音效和环境.wav',effects)
    dialogue=np.repeat(v[:,None],2,axis=1);live=bed+effects;mix=dialogue+live
    for label,x in [('guide',mix),('live',live)]:
        print(label,'peak',abs(x).max());sf.write(work/(label+'.wav'),x,S,subtype='FLOAT')
