"""25.6 s conform of the v2 recordings to the v2 mix: creation module, then AI live slicing."""
import bisect,json,subprocess as sp,tempfile,shutil,sys
from pathlib import Path
from functools import lru_cache
import numpy as np,cv2 as cv
from finish import txt,W,H,WHITE,GOLD,ramp,warp,dissolve,bgr,seal,wash,Y
from cut import WORK,FPS
TAKE=WORK/'live/take-v2-6irmFb'; D=WORK/'live/v2'; D.mkdir(exist_ok=True,parents=True)
lines=json.loads((Path(__file__).parent/'lines_v2.json').read_text())
LOG={n:json.loads((TAKE/n/'log.json').read_text()) for n in 'AB'}
CUR={n:(np.array([m[0] for m in LOG[n]['mouse']]),np.array([m[1] for m in LOG[n]['mouse']]),np.array([m[2] for m in LOG[n]['mouse']]),np.array([m[3] for m in LOG[n]['mouse']])) for n in 'AB'}
@lru_cache(6)
def src(n,i):a=cv.imread(str(TAKE/n/LOG[n]['frames'][i][1]));assert a.shape==(1800,2720,3);return a
def at(n,t):ts=[f[0] for f in LOG[n]['frames']];return src(n,max(0,bisect.bisect_right(ts,t)-1))
# crop boxes in browser pixels (left, top, width)
A1=(0,0,1170);A2=(0,0,1360);A3=(283,248,985);A4=(0,0,1230);A5=(200,330,1000)
B1=(30,0,1220);B2=(0,0,1230);B3=(0,0,1120);B4=(180,350,1240);B5=(180,330,1300)
SHOTS=[(0,'A',.25,A1),(3.55,'A',1.2,A1),(5.56,'A',3.6,A2),(9.0,'B',30.2,B1),(10.3,'B',31.25,B2),
       (12.2,'B',32.6,B3),(14.6,'B',33.5,B3),(16.9,'B',35.3,B3),(19.4,'B',36.7,B4),(21.6,'B',41.2,B5),(23.6,'B',42.7,B5)]
END=25.6
def box(t):
 i=max(k for k,s in enumerate(SHOTS) if s[0]<=t);a=SHOTS[i];b=SHOTS[i+1] if i+1<len(SHOTS) else a
 u=1.0 if b is a else min(1.0,ramp(t,a[0],b[0]));p=np.array(a[3],float)+(np.array(b[3],float)-np.array(a[3]))*u
 return p
def cursor(img,t,box,n):
 tm,x,y,cl=CUR[n];j=bisect.bisect_right(tm,t)-1;k=W/box[2]
 if j<0 or t-tm[j]>=.85:return img
 cx,cy=round((x[j]-box[0])*k),round((y[j]-box[1])*k);z=img.copy()
 for c in tm[cl>0]:
  if 0<=t-c<.30:cv.circle(z,(cx,cy),round(11+65*(t-c)),bgr(GOLD),3,cv.LINE_AA)
 s=np.int32([[0,0],[1,30],[9,23],[15,36],[21,33],[15,21],[27,20]])+[cx,cy]
 cv.polylines(z,[s],True,(16,16,16),4,cv.LINE_AA);cv.fillPoly(z,[s],bgr(WHITE),cv.LINE_AA)
 return dissolve(img,z,1-ramp(t-tm[j],.56,.85))
S=2  # capture is 2720x1800 at dpr 2 for a 1360x900 viewport
def view(b):
 """16:9 crop of browser width b[2], every plate exactly 1920x1080."""
 k=W/b[2];return k/S,-b[0]*k,-b[1]*k
@lru_cache(1)
def next_shot():
 b=box(END);return warp(at('B',42.4),*view(b))
def frame(n):
 t=n/FPS;i=max(k for k,s in enumerate(SHOTS) if s[0]<=t);st,who,s0,_=SHOTS[i];en=SHOTS[i+1][0] if i+1<len(SHOTS) else END
 s1=SHOTS[i+1][2] if i+1<len(SHOTS) else s0
 a=warp(at(who,s0+(s1-s0)*(t-st)/(en-st)),*view(box(t)))
 a=cursor(a,t,box(t),who)
 a[816:]=wash(a[816:],'#03181b',ramp(Y[816:],816,1008)*.87)
 for on,off,w in lines:
  if on<=t<=off:txt(a,w.rstrip('。，'),960,971,'sans',48,3,WHITE,min(ramp(t,on,on+.09),ramp(t,off,off-.10)),shade=True)
 if t>25.24:a=dissolve(a,next_shot(),ramp(t,25.24,25.59))
 return a
def ff(*a):sp.run(['ffmpeg','-nostdin','-v','error','-xerror','-n',*map(str,a)],check=True)
OPTS='-color_primaries bt709 -colorspace bt709 -color_trc bt709 -color_range tv -c:v libx264 -threads 4 -video_track_timescale 12800 -an'.split()
def render():
 p=sp.Popen(['ffmpeg','-v','error','-n','-f','rawvideo','-s','1920x1080','-pixel_format','bgr24','-framerate','25','-i','pipe:0','-vf','scale=iw:ih:in_range=pc:out_range=tv:out_color_matrix=bt709:flags=bicubic+accurate_rnd,format=yuv420p,setsar=1',*OPTS,'-profile:v','high','-level:v','4.1','-g','50','-crf','14','-maxrate','22M','-bufsize','33M',str(D/'screen.mp4')],stdin=sp.PIPE)
 try:
  for k in range(640):p.stdin.write(np.ascontiguousarray(frame(k)).tobytes())
 finally:p.stdin.close()
 assert p.wait()==0
def preview(times):
 ims=[]
 for t in times:
  a=cv.resize(frame(round(t*FPS)),(640,360),interpolation=cv.INTER_AREA);cv.putText(a,f'{t:.2f}',(10,348),0,.6,(120,240,255));ims.append(a)
 cv.imwrite(str(D/'preview.jpg'),np.vstack([np.hstack(ims[k:k+3]) for k in range(0,len(ims),3)]))
if __name__=='__main__':
 preview([.5,3.8,5.0,7.6,8.8,10.8,13.0,16.4,19.4,21.4,23.9,25.5]) if 'preview' in sys.argv else render()
