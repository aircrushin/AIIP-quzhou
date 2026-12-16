"""25 fps conform of the local studio recording to the existing 85.60 s mix."""
from finish import *
import json,sys,bisect,subprocess as sp,tempfile,shutil
live=WORK/'live'; take=live/'take-oLdqGo'
old=DELIVERY.parent/'一揖入衢州_工作台加长版'; src=next(old.glob('*.mp4'))
new=DELIVERY.parent/'一揖入衢州_工作台实录版'; name='衢有礼_一揖入衢州_工作台实录版.mp4'
log=json.loads((take/'log.json').read_text()); timestamps,files=zip(*log['frames']); mt,mx,my,click=map(np.array,zip(*log['mouse']))
lines=json.loads((WORK/'extended/takes/lines.json').read_text())
# timeline start, source in/out (seconds), crop positions in browser coordinates (left,top,width)
cuts=[(0,1.15,3.55,(0,0,1170),(0,0,1220)),
 (2.32,3.94,5.34,(0,0,1360),(0,0,1360)),
 (3.6,5.35,7.76,(221,91,794),(245,130,684)),
 (5.64,9.71,11.8,(260,153,1098),(281,172,1050)),
 (7.32,12.88,14.68,(252,176,923),(279,201,824)),
 (8.96,15.42,17.63,(218,349,966),(246,420,832)),
 (10.72,18.21,20.66,(238,184,931),(265,206,839)),
 (12.72,22.15,24.65,(580,40,780),(608,86,752)),
 (15.03,24.65,27.95,(608,86,752),(450,135,910)),
 (17.72,30.36,34.85,(218,148,1142),(260,200,1098)),
 (21.44,37.92,41.73,(225,67,1135),(183,22,1177))]
@lru_cache(2)
def get(n):
 a=cv.imread(str(take/files[n]));assert a.shape==(1800,2720,3);return a
@lru_cache(1)
def tail():
 return cv.imdecode(np.frombuffer(sp.check_output(['ffmpeg','-v','error','-ss','72','-i',str(src),'-frames:v','1','-f','image2pipe','-vcodec','png','-']),np.uint8),1)
def frame(n):
 t=n/25;i=bisect.bisect_right([v[0] for v in cuts],t)-1
 s,lo,hi,A,B=cuts[i];end=cuts[i+1][0] if i+1<len(cuts) else 25.6;u=(t-s)/(end-s);st=lo+u*(hi-lo)
 x,y,w=np.array(A)+(np.array(B)-A)*move(u); k=W/w
 a=warp(get(bisect.bisect_right(timestamps,st)-1),k/2,-x*k,-y*k,method=cv.INTER_LINEAR)
 # Browser screencasts omit the hardware cursor. Restore it from recorded mouse events only.
 j=bisect.bisect_right(mt,st)-1
 if j>=0 and st-mt[j]<.85:
  cx,cy=round((mx[j]-x)*k),round((my[j]-y)*k)
  f=1-ramp(st-mt[j],.56,.85);z=a.copy()
  for tick in mt[click>0]:
   if 0<=st-tick<.30:cv.circle(z,(cx,cy),round(11+65*(st-tick)),bgr(GOLD),3,cv.LINE_AA)
  shape=np.int32([[0,0],[1,30],[9,23],[15,36],[21,33],[15,21],[27,20]])+[cx,cy];shape=shape.astype('int32')
  cv.polylines(z,[shape],True,(16,16,16),4,cv.LINE_AA);cv.fillPoly(z,[shape],bgr(WHITE),cv.LINE_AA);a=dissolve(a,z,f)
 a[816:]=wash(a[816:],'#03181b',ramp(Y[816:],816,1008)*.87)
 for on,off,words in lines:
  if on<=t<=off:txt(a,words.rstrip('。，'),960,971,'sans',48,3,WHITE,min(ramp(t,on,on+.09),ramp(t,off,off-.10)),shade=True)
 if t>25.29:a=dissolve(a,tail(),ramp(t,25.29,25.6))
 return a

def ff(*args):sp.run(['ffmpeg','-nostdin','-loglevel','error','-xerror','-n',*map(str,args)],check=True)
opts='-color_primaries bt709 -colorspace bt709 -color_trc bt709 -color_range tv -c:v libx264 -threads 4 -video_track_timescale 12800 -an'.split()
def assemble(d):
 ff('-i',src,'-map','0:v:0','-c:v','copy','-frames:v',1160,d/'front.mp4')
 ff('-ss',72.16,'-i',src,'-map','0:v:0','-c:v','copy',d/'end.mp4')
 from pcm_join import encode
 encode(src,d/'join.mp4')
 pieces=[('front',1160),('screen',640),('join',4),('end',336)]
 (d/'list.ffconcat').write_text('ffconcat version 1.0\n'+''.join(f'file {key}.mp4\nduration {num/25:.3f}\n' for key,num in pieces))
 ff('-f','concat','-safe',1,'-i',d/'list.ffconcat','-i',src,'-map','0:v:0','-map','1:a:0','-c','copy','-bsf:v','setts=pts=PTS:dts=(N-2)*512:duration=512','-video_track_timescale',12800,'-movflags','+faststart','-map_metadata','-1','-metadata','title=一揖入衢州 · 工作台实录版',d/name)

def render():
 d=Path(tempfile.mkdtemp(prefix='online-',dir=live));print(d,flush=True)
 proc=sp.Popen(['ffmpeg','-v','error','-n','-f','rawvideo','-s','1920x1080','-pixel_format','bgr24','-framerate','25','-i','pipe:0','-vf','scale=iw:ih:in_range=pc:out_range=tv:out_color_matrix=bt709:flags=bicubic+accurate_rnd,format=yuv420p,setsar=1',*opts,'-profile:v','high','-level:v','4.1','-g','50','-crf','14','-maxrate','22M','-bufsize','33M',str(d/'screen.mp4')],stdin=sp.PIPE)
 try:
  for n in range(640):proc.stdin.write(frame(n).tobytes())
 finally:proc.stdin.close()
 assert proc.wait()==0;assemble(d)
if __name__=='__main__':
 if 'render' in sys.argv:render()
 else:
  shots=[1,3,4.65,6.38,8.28,10.28,11.64,13.86,16.95,18.58,20.7,24.08];pics=[cv.resize(frame(round(t*25)),(544,306),interpolation=cv.INTER_AREA) for t in shots];cv.imwrite(str(live/'layout.jpg'),np.vstack([np.hstack(pics[i:i+3]) for i in range(0,len(pics),3)]))
