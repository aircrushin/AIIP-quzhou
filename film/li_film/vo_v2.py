"""Generate the eight narration lines for the creation/live edition, local MeloTTS."""
import json,sys
from pathlib import Path
import numpy as np,soundfile as sf,sherpa_onnx as sh
ROOT=Path(__file__).resolve().parents[2];W=ROOT/'output/li-cut/extended';D=ROOT/'output/li-cut/v2-vo'
def take(tts,line,speed):
 w=tts.generate(line,sid=0,speed=speed);x=np.array(w.samples,'f');r=w.sample_rate
 i=np.flatnonzero(abs(x)>x.max()*.006);return x[max(0,i[0]-int(.047*r)):i[-1]+int(r*.084)],r
if __name__=='__main__':
 p=W/'voice-data';v=sh.OfflineTtsVitsModelConfig(model=str(p/'model.onnx'),lexicon=str(p/'lexicon.txt'),tokens=str(p/'tokens.txt'),dict_dir=str(p/'dict'),noise_scale=.52,noise_scale_w=.53,length_scale=1.)
 tts=sh.OfflineTts(sh.OfflineTtsConfig(model=sh.OfflineTtsModelConfig(vits=v,num_threads=3,provider='cpu')))
 D.mkdir(parents=True,exist_ok=True)
 for i,(start,end,line) in enumerate(json.loads(Path(sys.argv[1]).read_text())):
  target=end-start-.06
  x,r=take(tts,line,1.);factor=(len(x)/r)/target
  if factor>1.05 or factor<.86: x,r=take(tts,line,max(.82,min(1.22,factor)))
  sf.write(D/f'{i}.wav',x,r,subtype='FLOAT');print(i,line,round(len(x)/r,2),'of',round(end-start,2),flush=True)
