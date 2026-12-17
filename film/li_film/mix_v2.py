"""Mix the creation/live edition: 25.6 s insert + 0.64 s pre-roll, same orchestration as the extended cut."""
import json,math,sys
from pathlib import Path
import numpy as np,soundfile as sf
from scipy import signal
import score as music
from cut import WORK
R=music.R; sample=music.samples; SPLICE,INSERT=46.4,25.6; EX=WORK/'extended'; D=WORK/'v2-vo'
LINES=json.loads(Path(sys.argv[1]).read_text())
def build():
 old,sr=sf.read(WORK/'mix.wav',dtype='float32',always_2d=True);assert sr==R and old.shape==(60*R,2)
 offset=.64; length=INSERT+2*offset; L=sample(length)
 music.N=L; music.inst=np.zeros((L,2)); music.air=np.zeros((L,2)); music.fx=np.zeros((L,2)); music.rng=np.random.default_rng(1042)
 chords=[(38,45,54,64),(35,42,54,62),(31,43,50,59),(33,45,52,62),(38,45,54,64),(35,47,54,62),(31,43,50,59),(33,45,52,62)]
 motif=[(50,62,66,69),(59,66,64,62),(55,62,69,71),(57,64,69,62),(50,57,64,66),(59,66,69,64),(55,62,71,69),(57,64,69,76)]
 for j,chord in enumerate(chords):
  b=offset+j*3.2; music.ensemble(b,chord,3.12,-29)
  for k,n in enumerate(motif[j]): music.pluck(b+[0,.8,1.6,2.8][k],n,-18.6 if k in (0,2) else -21,(-1)**k*.26,glass=k==3)
  music.drum(b,-18 if j in (0,4,6) else -24)
 for t,pan in [(4.48,-.31),(6.92,.24),(7.75,-.23),(10.16,-.10),(12.8,.16),(21.18,-.14)]: music.stone(offset+t,-22,pan)
 for t,d,db in [(0,1,-39),(3.52,.75,-41),(5.6,.8,-42),(8.96,.8,-40),(12.8,1.25,-38),(17.6,1.15,-39),(20.12,2.2,-36),(21.15,.95,-39),(25.52,1.33,-37)]:
  music.sweep(t+offset,d,145,2300,db)
 score=music.norm(music.air+music.inst+.20*music.room(music.inst,2.0),-26.5)
 effects=music.norm(music.fx+.15*music.room(music.fx,1.45,160,4750),-34.1)
 vox=np.zeros(L);presence=np.zeros(L)
 for i,(start,end,_) in enumerate(LINES):
  x,rate=sf.read(D/f'{i}.wav');g=math.gcd(rate,R);x=signal.resample_poly(x,R//g,rate//g)
  room=sample(end-start)-sample(.015)
  if len(x)>room:
   up=min(1.12,len(x)/room*1.012);x=music.ff(['-f','f32le','-ar',str(R),'-ac','1','-i','pipe:0','-af',f'atempo={up:.6f}'],x.astype('<f4').tobytes()).astype(float)
  assert len(x)<=room+sample(.03),(i,len(x),room)
  x=music.filt(x,92,'highpass',3);x+=.045*music.filt(x,[1900,3800],'bandpass');x=music.fade(x,.009,.024)
  x=music.norm(x,-19.2);x=music.norm(.81*np.tanh(x/.81),-18.95)
  a=sample(offset+start);b=a+len(x);vox[a:b]+=x
  sf_=sample(.135);ef=sample(.32);env=np.ones(len(x)+sf_+ef);music.fade(env,.135,.32)
  np.maximum(presence[a-sf_:b+ef],env,out=presence[a-sf_:b+ef])
  print(i,round(len(x)/R,2),'of',round(end-start,2),flush=True)
 vox=np.column_stack([vox,vox]);vox+=.026*music.room(vox,.8,390,4200)
 bed=score*(1-.218*presence[:,None])+effects
 block=.89*np.tanh((bed+vox)*1.185/.89)
 head=sample(SPLICE);delta=sample(INSERT);start=head-sample(offset)
 master=np.zeros((len(old)+delta,2));master[:head]=old[:head];master[head+delta:]=old[head:]
 fade=sample(.26);theta=np.linspace(0,np.pi/2,fade)[:,None]
 master[head-fade:head]*=np.cos(theta)
 block[:sample(offset)-fade]=0;block[sample(offset)-fade:sample(offset)]*=np.sin(theta)
 master[head+delta-fade:head+delta]=old[head-fade:head]*np.sin(theta)
 block[sample(offset)+delta-fade:sample(offset)+delta]*=np.cos(theta);block[sample(offset)+delta:]=0
 master[start:start+L]+=block
 seg=slice(head,head+delta);master[seg]*=10**(-.25/20)
 assert np.max(abs(master))<.96 and len(master)==round(85.6*R)
 sf.write(str(WORK/'v2-mix.wav'),master,R,subtype='FLOAT')
 print('mix rms/peak',np.round(20*np.log10([music.rms(master),np.max(abs(master))]),2))
build()
