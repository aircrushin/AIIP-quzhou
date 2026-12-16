"""16:9 opening hold for the live show, composed from the full resolution portrait."""
from scenes import *


def cover():
    a=nightbase().copy();hills(a,20,True,1.23)
    b=warp(teal(photo('face')),.838,742,-157)
    alpha=ramp(X,747,1240)*(.80+.20*ramp(X,995,1314))
    a=blend(a,b,np.broadcast_to(alpha,(H,W)).copy())
    a=wash(a,'#041b1b',.27*ramp(Y,707,1094))
    shine(a,1610,164,571,.10);shine(a,994,822,347,.10);flecks(a,14,49,.46,608)
    a=finish(a,8,.21)
    brand(a,550,462,1,1.16,tag=False)
    txt(a,'衢州文旅 AI 数字人',544,219,'light',34,10,IVORY)
    txt(a,'一揖入衢州',544,741,'song',66,19,IVORY)
    for x0,x1 in [(230,307),(781,858)]:cv.line(a,(x0,743),(x1,743),bgr('#c29d6a'),1,cv.LINE_AA)
    return a

if __name__=='__main__':
    a=cover();p=DELIVERY/'一揖入衢州_路演封面.png'
    if p.exists():raise FileExistsError(p)
    assert cv.imwrite(str(p),a)
    assert cv.imwrite(str(WORK/'cover-proof.jpg'),cv.resize(a,(1120,630),interpolation=cv.INTER_AREA),[1,95])
