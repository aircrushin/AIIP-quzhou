"""Encode a single high-quality 1080p show copy for local playback."""
import subprocess as sp
import json, time
from scenes import *


def screen_copy():
    start=time.monotonic()
    DELIVERY.mkdir(parents=True,exist_ok=True)
    target=DELIVERY/(TITLE+'.mp4')
    if target.exists():raise FileExistsError(target)
    tmp=WORK/'li_1080_encode.mp4'
    command=['ffmpeg','-hide_banner','-loglevel','error','-y','-f','rawvideo','-s','1920x1080','-pixel_format','bgr24','-framerate','25','-i','pipe:0',
        '-i',str(WORK/'mix.wav'),'-map','0:v','-map','1:a','-vf','scale=iw:ih:in_range=pc:out_range=tv:out_color_matrix=bt709:flags=bicubic+accurate_rnd,format=yuv420p,setsar=1',
        '-color_primaries','bt709','-colorspace','bt709','-color_trc','bt709','-color_range','tv',
        '-c:v','libx264','-preset','medium','-profile:v','high','-level:v','4.1','-threads','4','-g','50','-crf','15.5','-maxrate','22M','-bufsize','33M',
        '-c:a','aac','-b:a','256k','-ar','48000','-ac','2','-movflags','+faststart','-metadata','title=衢有礼 · 一揖入衢州',
        '-metadata','comment=AI 文旅数字人衢有礼，含 AI 合成画面与语音。照片出处及改编说明见随片素材署名。',str(tmp)]
    with sp.Popen(command,stdin=sp.PIPE) as encoder:
        for f in range(1500):
            a=render(f/25)
            if a.shape!=(1080,1920,3) or a.dtype!=np.uint8:raise ValueError((f,a.shape,a.dtype))
            encoder.stdin.write(memoryview(np.ascontiguousarray(a)))
            if (f+1)%125==0:print(f'{f+1}/1500  {time.monotonic()-start:.1f}s',flush=True)
        encoder.stdin.close()
        if encoder.wait():raise RuntimeError('Encode failed')
    info=json.loads(sp.check_output(['ffprobe','-v','error','-show_streams','-of','json',str(tmp)]))
    v,s=info['streams'];assert v['nb_frames']=='1500' and float(v['duration'])==60 and abs(float(s['duration'])-60)<.03,info
    sp.run(['ffmpeg','-nostdin','-v','error','-xerror','-i',str(tmp),'-f','null','-'],check=True)
    tmp.rename(target)
    (DELIVERY/'对白字幕_备用.srt').write_text(srt(),encoding='utf-8-sig')
    print(target, target.stat().st_size,flush=True)

if __name__=='__main__':screen_copy()
