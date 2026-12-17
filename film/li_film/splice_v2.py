"""Splice the v2 live studio segment into the 东方民乐版 master; 20 s intro, front and tail untouched."""
import json,subprocess as sp,numpy as np,tempfile,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).parent))
from cut_v2 import D,OPTS
ROOT=Path(__file__).resolve().parents[2]
SRC=ROOT/'衢有礼_AI文旅数字人IP/01_60秒路演总宣传片/衢州_一揖入衢州_完整宣传片_东方民乐版/衢州_一揖入衢州_完整宣传片_东方民乐版.mp4'
MIX=ROOT/'output/li-cut/v2-mix.wav'
CUT=1660;N=640;RESUME=2304;TOTAL=2640
def ff(*a):sp.run(['ffmpeg','-nostdin','-v','error','-xerror','-n',*map(str,a)],check=True)
def probe(f):return json.loads(sp.check_output(['ffprobe','-v','error','-of','json','-show_streams',str(f)]))['streams']
def build():
 d=Path(tempfile.mkdtemp(prefix='splice-',dir=D))
 ff('-i',SRC,'-map','0:v:0','-c:v','copy','-frames:v',CUT,d/'front.mp4')
 ff('-i',D/'screen.mp4','-c','copy',d/'screen.mp4')
 # 72.00-72.16 lies inside the GOP that starts at 66.40: re-encode exactly the 4 frames after the screen cut.
 ff('-ss',66.40,'-i',SRC,'-map','0:v:0','-vf','trim=start=5.6:end=5.76,setpts=PTS-STARTPTS,scale=iw:ih:in_range=tv:out_range=tv:out_color_matrix=bt709,format=yuv420p,setsar=1','-enc_time_base','1/25',*OPTS,'-crf','10','-preset','medium',d/'join.mp4')
 ff('-ss',92.16,'-copyts','-i',SRC,'-map','0:v:0','-c:v','copy','-bsf:v','setts=pts=PTS-STARTPTS:dts=DTS-STARTPTS',d/'tail.mp4')
 pieces=[('front',CUT),('screen',N),('join',4),('tail',TOTAL-RESUME)]
 for k,n in pieces:
  s=probe(d/f'{k}.mp4');assert int(s[0]['nb_frames'])==n and s[0]['start_time']=='0.000000',(k,s[0]['nb_frames'],s[0]['start_time'])
 (d/'list.ffconcat').write_text('ffconcat version 1.0\n'+''.join(f'file {k}.mp4\nduration {n/25:.3f}\n' for k,n in pieces))
 import soundfile as sf
 full=d/'full.wav'
 ff('-i',SRC,'-map','0:a','-ar','44100','-c:a','pcm_f32le',full)
 x,_=sf.read(full,dtype='float32',always_2d=True);x=x[:round(105.6*44100)]
 mix,_=sf.read(MIX,dtype='float32',always_2d=True);i0,i1=round(46.4*44100),round(72*44100)
 assert len(mix)>=i1
 y=np.concatenate([x[:i0],mix[i0:i1],x[i1:]])
 a=d/'audio.wav';sf.write(a,y,44100,subtype='FLOAT');print(len(x),len(y),flush=True)
 tmp=d/'out.mp4'
 # Video packets copied from the keyframe-aligned pieces; audio decoded straight from the source, trimmed at the same frame times.
 a1,a2=CUT/25,RESUME/25
 ff('-f','concat','-safe','1','-i',d/'list.ffconcat','-i',SRC,'-i',a,
    '-map','0:v:0',
    '-filter_complex',f"[1:a]atrim=end={a1:.3f},asetpts=PTS-STARTPTS[h];[2:a]atrim=start={a1:.3f}:end={a2:.3f},asetpts=PTS-STARTPTS[n];[1:a]atrim=start={a2:.3f},asetpts=PTS-STARTPTS[t];[h][n][t]concat=n=3:v=0:a=1[aout]",
    '-map','[aout]','-c:v','copy','-c:a','aac','-b:a','256k','-ar','48000','-ac','2',
    '-movflags','+faststart','-map_metadata','-1','-metadata','title=衢州 · 一揖入衢州｜创作与直播版',tmp)
 print(tmp,flush=True)
if __name__=='__main__':build()
