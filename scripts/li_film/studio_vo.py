"""Generate separate voice-over takes locally. Run with python3 -I."""
from pathlib import Path
import json,sys
import numpy as np
import sherpa_onnx as sh
import soundfile as sf

# Times relative to the cut following the four greetings. Each cue has its own take.
SCRIPT=[
 (0.18,3.52,'小礼的背后，是一站式文旅工作台。'),
 (3.65,5.56,'这次，选水亭门夜游。'),
 (5.68,8.84,'看封面、复制文案、预览视频。'),
 (9.00,12.53,'点击时间轴，就能找到对应的镜头。'),
 (12.83,15.20,'本地预览，不用上传素材，'),
 (15.27,17.58,'也不产生云端调用费。'),
 (17.79,21.14,'想把白天的城门，换成夜里的灯会？'),
 (21.37,25.35,'原来的配音和字幕，都能留下来接着用。'),
]

def main(w):
    p=w/'voice-data'
    v=sh.OfflineTtsVitsModelConfig(model=str(p/'model.onnx'),lexicon=str(p/'lexicon.txt'),tokens=str(p/'tokens.txt'),dict_dir=str(p/'dict'),noise_scale=.52,noise_scale_w=.53,length_scale=1.)
    model=sh.OfflineTtsModelConfig(vits=v,num_threads=3,provider='cpu')
    tts=sh.OfflineTts(sh.OfflineTtsConfig(model=model))
    dest=w/'takes';dest.mkdir(parents=True,exist_ok=True)
    for i,(start,end,line) in enumerate(SCRIPT):
        target=end-start-.06
        def take(speed):
            wave=tts.generate(line,sid=0,speed=speed)
            x=np.array(wave.samples,dtype='f');r=wave.sample_rate
            idx=np.flatnonzero(abs(x)>x.max()*.006)
            return x[max(0,idx[0]-int(.047*r)):idx[-1]+int(r*.084)],r
        x,r=take(1.)
        factor=(len(x)/r)/target
        if factor>1.055 or factor<.86:
            x,r=take(max(.82,min(1.22,factor)))
        sf.write(dest/('studio_%02d.wav'%i),x,r,subtype='FLOAT')
        print(i,line,round(len(x)/r,2),'sec in',round(end-start,2),flush=True)
    (dest/'lines.json').write_text(json.dumps(SCRIPT,ensure_ascii=False))

if __name__=='__main__': main(Path(sys.argv[1]).resolve())
