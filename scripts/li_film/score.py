"""Local mix for the 60 s cut. 75 bpm, four phrase variations, no external music."""
import subprocess as sp
from functools import lru_cache
import numpy as np
import soundfile as sf
from scipy import signal as sg, ndimage as nd
from cut import *

R=44100
N=R*60
rng=np.random.default_rng(92)
tau=2*np.pi

def samples(s): return int(round(s*R))
def T(s): return np.arange(samples(s))/R
def amp(db): return 10**(db/20)
def rms(x): return np.mean(np.square(x))**.5+1e-10
def norm(x,db): return amp(db)*x/rms(x)
def filt(x,hz,kind='lowpass',order=2):
    return sg.sosfilt(sg.butter(order,hz,btype=kind,fs=R,output='sos'),x,axis=0)
def fade(x,a=.01,b=.02):
    for z,d in ((x,a),(x[::-1],b)):
        n=min(len(x),samples(d)); shape=(n,)+(1,)*(x.ndim-1)
        z[:n]*=np.sin(np.linspace(0,np.pi*.5,n)).reshape(shape)**2
    return x
def write(file,a): sf.write(str(WORK/file),np.asarray(a,'f'),R,subtype='FLOAT')
def ff(args,data=None):
    return np.frombuffer(sp.check_output(['ffmpeg','-v','error',*args,'-vn','-ar',str(R),'-ac','1','-f','f32le','pipe:1'],input=data),'<f4').copy()

def clean(k,ref):
    # Original amplitude automation follows the dialogue. Estimate it robustly
    # from reference-dominant STFT bins; don't filter harmonics of speech.
    x=ff(['-i',str(VIDEO[k])]); b=np.resize(ref,len(x));b=np.roll(b,219); b[:219]=0
    fade(b,.61,1.20)
    n=4096;hop=441
    def tf(a): return sg.stft(a,nperseg=n,noverlap=n-hop)[2]
    B=tf(b.astype('f'));X=tf(x)
    roi=np.abs(B[:480]); gate=roi>np.maximum(.003,.19*roi.max(axis=0))
    G=np.real(X[:480]*np.conj(B[:480]))/(roi*roi+1e-10)
    G=np.where(gate & (G<.415) & (G>.005),G,np.nan)
    import warnings
    with warnings.catch_warnings():
        warnings.simplefilter('ignore',RuntimeWarning); gain=np.nanmedian(G,axis=0)
    valid=np.flatnonzero(np.isfinite(gain));gain=np.interp(np.arange(len(gain)),valid,gain[valid]);gain=nd.gaussian_filter1d(nd.median_filter(gain,size=5),1.4).clip(.04,.29)
    # Only suppress the small residual where the known backing dominates.
    est=B*gain[None,:];Y=X-est
    Y*=np.maximum(.30,np.abs(Y)**2/(np.abs(Y)**2+.13*np.abs(est)**2+1e-11))
    y=sg.istft(Y,nperseg=n,noverlap=n-hop)[1][:len(x)]
    y=filt(y,100,'highpass',3)
    return y

def dialogue():
    result=np.zeros(N)
    ref=sf.read(str(ASSETS/'audio/guofeng_elegant.wav'))[0].mean(axis=1)
    for k in PLAT:
        track=clean(k,ref)
        for to,key,a,b,v in LINES:
            if key!=k: continue
            x=track[samples(a):samples(b)].copy()
            if v!=1:x=ff(['-f','f32le','-ar',str(R),'-ac','1','-i','pipe:0','-af','atempo='+str(v)],x.astype('f').tobytes()).astype(float)
            x=fade(x,.013,.034);x+=.066*filt(x,[1900,3800],'bandpass')
            x=norm(x,-19.3 if k!='d' else -19.6)
            # soft, broadband peak compression
            x=np.tanh(x*1.28)/1.21
            i=samples(to); result[i:i+len(x)]=x
    write('dialogue.wav',result)
    return result

inst=np.zeros((N,2)); air=np.zeros_like(inst); fx=np.zeros_like(inst)

def panadd(dst,at,x,pan=0):
    i=samples(at);z=max(0,-i);i=max(i,0);x=x[z:][:N-i]
    if not len(x):return
    dst[i:i+len(x)]+=x[:,None]*np.sqrt([1-pan,1+pan])

def pitch(m):return 440*2**((m-69)/12)

def pluck(at,m,level=-17,pan=0,bend=0,glass=False):
    f=pitch(m);t=T(4.1 if m<=60 else 3.5);decay=.74*(340/f)**.27
    if glass:decay*=1.35
    phase=tau*f*(t-.00024*np.exp(-100*t)+.000055*np.sin(tau*4*t))
    if bend:phase+=tau*f*(2**(bend/12)-1)*np.cumsum(np.exp(-((t-.38)/.16)**2))/R
    wave=0
    for j in range(1,13 if not glass else 7):
        mult=j*np.sqrt(1+.00022*j*j) if not glass else [1,2.006,2.991,4.196,5.405,7.62][j-1]
        wave+=np.sin(j*.76+.19)*j**(-1.06 if not glass else -1.77)*np.sin(mult*phase+rng.uniform(0,1))*np.exp(-t*(.6+.38*j)/decay)
    wave+=.19*np.exp(-6*t)*np.sin(phase*1.002)
    wave+=.09*filt(rng.normal(size=len(t)),[2100,7700],'bandpass')*np.exp(-t*70)
    wave=fade(wave,.002 if not glass else .009,.38)
    panadd(inst,at,norm(wave,-19) * amp(level+10),pan)

def ensemble(at,notes,dur,level):
    t=T(dur+1.55)
    for j,m in enumerate(notes):
        for side in [-1,1]:
            f=pitch(m)*2**((side*rng.uniform(1.5,4.2))/1200)
            ph=tau*f*t+rng.uniform(0,tau)+.13*np.sin(tau*rng.uniform(3.4,4.5)*t+rng.uniform(0,tau))
            layer=sum(np.sin(k*ph+rng.uniform(0,6))*(k**-1.64) for k in range(1,6))
            env=.92+.08*np.sin(t*3.1+j)+.08*np.sin(t*4.9+side)
            a=fade(layer*env,rng.uniform(.62,1.18),1.65)
            panadd(air,at-.21+j*.043,norm(a,level-9.2+(-1 if j>1 else 0)),side*.67)

def drum(at,db,pan=0):
    t=T(1.3);theta=tau*(55*t-.51*np.exp(-41*t)-.45*np.exp(-10*t));x=np.sin(theta)+.28*np.sin(1.53*theta)+.24*np.sin(2.10*theta)*np.exp(-5*t)
    x+=filt(rng.normal(size=len(t)),1300)*2*np.exp(-24*t)
    panadd(fx,at,fade(x*np.exp(-4.5*t),.002,.24)*amp(db),pan)

def stone(at,db,pan):
    t=T(.46);x=0
    for f,a,life in [(533,.29,.04),(973,.33,.037),(1567,.55,.04),(2324,.28,.046),(4311,.15,.014),(5928,.12,.021)]:
        x+=a*np.sin(tau*t*f)*np.exp(-t/life)
    x+=.61*filt(rng.normal(size=len(t)),7500)*np.exp(-t*150)
    x=fade(x,.0004,.1)*amp(db)
    panadd(fx,at,x,pan);panadd(fx,at+.032,.22*x,pan*.5)

def sweep(at,dur,lo,hi,db,p=.5):
    t=T(dur);x=filt(rng.normal(size=len(t)),[lo,hi],'bandpass')
    x=norm(x,db)*np.exp(-((t/dur-.67)/.227)**2)
    panadd(fx,at-.66*dur,fade(x,.14,.23),p);panadd(fx,at-.66*dur+.028,fade(x*.67,.14,.23),-p)

def room(x,dur=2.4,low=280,high=4600):
    outs=[];t=T(dur)
    for j in [0,1]:
        h=filt(rng.normal(size=len(t)),[low,high],'bandpass')*np.exp(-6.2*t/dur)
        h[:samples(.033)]=0;h/=np.linalg.norm(h)
        outs.append(sg.oaconvolve(.65*x[:,j]+.35*x[:,1-j],h)[:N])
    return np.column_stack(outs)

def score():
    # D pentatonic, changing bass. Leave gaps around the first salutation and the question.
    for bar,(ch,lev) in enumerate([
       ([38,45,57,64],-29),([35,47,54,62],-29),([31,43,54,59],-30),([38,45,54,64],-25),
       ([35,42,50,61],-29),([31,43,50,59],-28),([38,45,54,64],-27),([33,45,52,59],-27),
       ([35,47,54,62],-28),([31,43,50,59],-26),([33,45,52,62],-27),([38,45,54,64],-23),
       ([35,47,54,62],-31),([31,43,50,59],-30),([33,45,52,59],-27),([38,45,54,64],-24),
       ([31,43,50,59],-32),([33,45,52,62],-27),([38,45,54,62],-24)]):
        ensemble(bar*3.2,ch,3.2 if bar!=18 else 1.65,lev)
    # Each phrase, expressed in half-beats. Repeat the same D-A-E curve under the seal.
    lines=[[(0,50),(2,69),(3,71),(4,76),(6,74)],[(0,59),(2,66),(3,69)],[(1,62),(4,59),(5,57),(6,54)],
      [(0,50),(.08,57),(.16,64),(.29,69),(.43,76),(3,74),(5,71),(6.5,69)],
      [(0,59),(2,66),(5,62)],[(0,55),(3,59),(4,62),(6,69)],[(0,57),(2,62),(4,66),(6,64),(7,62)],
      [(0,57),(1,64),(3,69),(4,71),(6,76),(7,74)],[(0,59),(3,62),(5,66)],
      [(0,55),(1,62),(2,69),(3.5,71),(5,74),(6,78)],[(0,57),(2,64),(4,71),(6.5,69)],
      [(0,50),(.12,57),(.24,62),(.34,69),(.5,76),(2,74),(3,71),(4,69),(5,66),(6,64),(7,62)],
      [(0,59),(4,66),(6.5,69)],[(0,55),(2,62),(4,69),(7,71)],[(0,57),(2,64),(3,69),(4,76),(5,74),(6,71),(7,76)],
      [(0,50),(1,57),(2,62),(3,66),(4,69),(5,74),(6,76),(7,78)],[(0,67),(4,62),(5,59),(6,57)],
      [(0,57),(3,64),(5,69),(6,71),(7,76)],[(0,50),(.11,57),(.23,62),(.35,66),(.46,74)]]
    for j,phrase in enumerate(lines):
        for k,(off,n) in enumerate(phrase):
            lev=(-14 if j in (0,3,9,11,15,18) else -18)-rng.uniform(0,2)
            if off==0:lev+=1
            if n>72:lev-=2
            pluck(j*3.2+off*.4+rng.uniform(-.008,.008),n,lev,rng.uniform(-.45,.45),bend=1.6 if (j,k) in [(0,4),(3,5),(9,4),(11,5),(17,1)] else 0,glass=n>=76 or (j,k)==(18,4))
    for a in [0,9.6,16,20.8,22.8,28.8,32,35.2,38.4,46.4,48,51.2,54.4,57.6]: drum(a,-13 if a in [0,9.6,32,35.2,46.4,54.4] else -18)
    for a in [20,23.6,24.4,25.2,29.6,30.4,31.2,31.6,36.8,37.6,40,42,44.8,47.2,48.8,49.6,50,50.4,50.8]: drum(a,-23+rng.uniform(-1,1),rng.uniform(-.21,.21))
    for at,vol,p in [(.22,-12,-.22),(1.60,-18,.28),(20.81,-19,.19),(22.44,-22,-.32),(38.4,-24,-.45),(40,-23,-.17),(42,-23,.14),(44.8,-24,.39),(57.63,-16,.02)]: stone(at,vol,p)
    for a,d,lev in [(1.6,.9,-38),(3.2,1.5,-38),(4.8,1.3,-37),(7.6,.86,-40),(9.59,2.2,-32),(12.8,1.4,-38),(16,1.4,-37),(20.8,.7,-38),(22.8,.85,-38),(25.6,1,-39),(28.8,1.6,-36),(32,1.8,-33),(35.2,1.9,-33),(38.4,1.5,-34),(46.4,1.8,-34),(51.2,1.7,-34),(54.4,1.8,-34),(57.6,1.2,-40)]:
        sweep(a,d,150,2400,lev);sweep(a,d*1.25,58,430,lev+3,-.4)
    # Distant breeze and courtyard birds; sizzle gives way to the orange grove.
    for side in [-.8,.8]:
        t=T(10); x=filt(rng.normal(size=len(t)),[440,4100],'bandpass');panadd(fx,8.7,fade(norm(x,-50),1.5,1.6),side)
    for at,f,du,pan in [(10.45,2400,.21,-.6),(10.72,3170,.15,-.6),(12.98,2780,.18,.44),(13.28,3230,.10,.44)]:
        t=T(du);panadd(fx,at,.009*sg.chirp(t,f,du,f*.77,method='quadratic',vertex_zero=False)*np.sin(np.pi*t/du)**2,pan)
    t=T(2.7);x=filt(rng.normal(size=len(t)),[1700,8600],'bandpass');i=rng.integers(0,len(t)-120,175)
    for idx in i:x[idx:idx+120]+=rng.normal(size=120)*rng.uniform(1.5,9)*np.exp(-np.arange(120)/23)
    panadd(fx,22.68,fade(norm(x,-41),.31,.67),-.27)
    return air+inst+room(inst)*.235,fx+room(fx,1.68,160,4900)*.19

if __name__=='__main__':
    voice=dialogue();music,effects=score()
    dt=np.arange(N)/R
    present=np.zeros(N)
    for a,key,i,o,rate in LINES:
        present=np.maximum(present,np.interp(dt,[a-.33,a+.02,a+(o-i)/rate-.09,a+(o-i)/rate+.55],[0,1,1,0]))
    music=norm(music,-24.35)*(1-.31*present[:,None]);effects=norm(effects,-31)
    voice=np.column_stack([voice,voice]);voice=voice+room(voice,.79,390,4200)*.029
    for a in [voice,music,effects]:fade(a,.015,1.16)
    write('score.wav',music);write('foley.wav',effects)
    result=voice+music+effects
    result=filt(result,32,'highpass')
    gain=1.21; result=.87*np.tanh(result*gain/.87)
    write('mix.wav',result)
    for key,arr in [('speech',voice),('music',music),('effects',effects),('master',result)]:
        print(key,'rms / peak dB',round(20*np.log10(rms(arr)),2),round(20*np.log10(np.abs(arr).max()),2))
    print('audio ready',len(result)/R,flush=True)
