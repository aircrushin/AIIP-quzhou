"""The sixty-second edit. All source and screen times below are seconds at 25 fps."""
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
PACKAGE = ROOT / '衢有礼_AI文旅数字人IP'
MEDIA = PACKAGE / '02_六端成品与发布包/media'
WORK = ROOT / 'output/li-cut'
DELIVERY = PACKAGE / '01_60秒路演总宣传片/一揖入衢州_决赛版'
TITLE = '衢有礼_一揖入衢州_60秒决赛版'
ASSETS = ROOT / 'assets'
WORK.mkdir(parents=True,exist_ok=True)
FPS = 25
PLAT = dict(s='shipinhao', x='xiaohongshu', d='douyin', b='bilibili')
VIDEO = {k: MEDIA / v / (v+'_final.mp4') for k,v in PLAT.items()}
VIDEO.update({v:ASSETS / 'avatar/actions' / ('action_'+v+'_25fps.mp4') for v in ['zuoyi','explain','idle','recommend']})
# Voice edits: TL in, source, source in/out, tempo. All sync cuts are 1:1.
LINES = [
    (4.80, 's', 1.16, 5.60, 1),
    (12.80, 'b', 13.34, 20.87, .967),
    (20.80, 'b', 20.91, 25.10, .943),
    (25.60, 'x', 53.52, 56.44, 1),
    (28.99, 's', 34.01, 36.10, .94),
    (32.00, 's', 38.13, 40.62, .95),
    (38.40, 's', 0, 1.195, 1),
    (40.00, 'x', 0, 1.785, 1),
    (42.00, 'b', 0, 2.712, 1),
    (44.80, 'd', 0, 1.146, 1),
    (51.20, 'd', 38.88, 40.665, 1),
    (54.40, 'd', 33.50, 35.64, .92),
]
SUBS = [
    (4.80,7.44,'我是衢州文旅推荐官，衢有礼'),
    (7.48,9.24,'先给您行个作揖礼'),
    (12.84,15.60,'很多人只知道浙江温婉江南'),
    (15.68,17.08,'但衢州藏着'),
    (17.12,19.32,'全国仅存两座孔氏家庙之一的'),
    (19.36,20.64,'南孔文脉'),
    (20.84,22.84,'还有围棋烂柯传说'),
    (22.88,25.32,'和实打实的浙西鲜辣江湖'),
    (25.60,28.48,'辣度可以提前跟老板说，微辣哦'),
    (29.04,31.36,'水亭门历史文化街区'),
    (32.04,34.92,'老巷灯火与沉浸式夜游体验'),
    (38.48,39.88,'各位贵客，安好'),
    (40.08,41.84,'姐妹们，作揖有礼啦'),
    (42.08,44.72,'哈喽，各位观众老爷，作揖有礼啦'),
    (44.88,46.20,'作揖有礼啦'),
    (51.24,53.20,'你最想打卡哪一站？'),
    (54.56,56.96,'南孔圣地，衢州有礼'),
]
def tc(t):
    sec,ms=divmod(round(1000*t),1000);m,s=divmod(sec,60)
    return f'00:{m:02}:{s:02},{ms:03}'
def srt():
    return '\n'.join(f'{i}\n{tc(a)} --> {tc(b)}\n{s}\n' for i,(a,b,s) in enumerate(SUBS,1))
