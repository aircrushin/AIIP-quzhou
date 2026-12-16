"""One clock for the edit, cue sheet, mix and exports. Run from quyouli-film."""
from pathlib import Path
import re,json
fps=25
root=Path('../..');work=Path('work');pkg=Path('package')
version=Path('v2');edit=work/'v2';clips=version/'01_分镜'
tracks=pkg/'02_音轨';extras=pkg/'04_制作单';sfx=tracks/'单条音效';lines=tracks/'逐句试配'
for d in (work,edit,clips,tracks,extras,sfx,lines):d.mkdir(exist_ok=True,parents=True)
script=root/'docs/finals/quyouli_60s.md';srt=script.with_suffix('.srt')
frames=[(round(float(a)*fps),round(float(b)*fps)) for a,b in re.findall(r'^\| \d\d \| (\d+\.\d+)–(\d+\.\d+)',script.read_text(),re.M)]
assert len(frames)==17 and frames[0][0]==0 and frames[-1][1]==1500 and all(c==b for (_,b),(c,_) in zip(frames,frames[1:]))
names='水亭门作揖 簪与邀棋 赶车 你能吃辣吗 烤饼摊 不辣多葱 双倍辣 递饼 留一子 一年后 老地方 认出你 接上半句 还一子 等你落子 第一手 衢有礼'.split()
def clip(i):return clips/f'{i:02d}_{names[i-1]}.mp4'
def timecode(t):return f'{t//90000:02d}:{t//1500%60:02d}:{t//25%60:02d}:{t%25:02d}'
def stamp(s):
 h,m,t,ms=[int(v) for v in re.split(r'[:,]',s)];return (h*3600+m*60+t)*25+ms//40
cues=[]
for block in srt.read_text().strip().split('\n\n'):
 n,t,text=block.splitlines();a,b=map(stamp,t.split(' --> '));n=int(n);cues.append((n,a,b,'游客' if n in (1,4,7,12,14,16,17) else '小礼',text))
assert len(cues)==19
if __name__=='__main__':print(frames,cues)
