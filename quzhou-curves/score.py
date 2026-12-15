"""Original stereo score: bowed partials, plucked strings and material impacts."""
import sys
from pathlib import Path

import numpy as np
from scipy import signal
from scipy.io.wavfile import write

from optics import EDIT, CUT, FPS, smooth

RATE = 48_000


def score():
    rng = np.random.default_rng(60904)
    t = np.arange(EDIT['frames'] * RATE // FPS) / RATE
    track = np.zeros((len(t), 2))
    fall = CUT['gather']/FPS

    def axis(seconds):
        return np.arange(round(seconds*RATE)) / RATE

    def at(shot):
        return CUT[shot]/FPS

    def add(wave, seconds, gain, pan=0):
        start = round(seconds*RATE)
        stop = min(len(track),start+len(wave))
        theta = (1+pan)*np.pi/4
        track[start:stop] += wave[:stop-start,None]*gain*np.array([np.cos(theta),np.sin(theta)])

    def noise(n, lo, hi):
        filt = signal.butter(2,(lo,hi),fs=RATE,btype='bandpass',output='sos')
        y = signal.sosfilt(filt,rng.standard_normal(n))
        return y/max(.001,np.sqrt(np.mean(y*y)))

    def string(note, length, bend):
        q = axis(length)
        f = 440*2**((note-69)/12)
        p = 2*np.pi/RATE*np.cumsum(f*2**((bend*np.exp(-13*q)+.045*np.sin(25*q))/12))
        x = sum(np.sin(k*(1+.000016*k*k)*p)*np.sin(k*.54)/k**.84*np.exp(-(1.2+k*.6)*q)
                for k in range(1,11))
        return x*smooth(q/.009)*smooth((length-q)/.22)

    for shot, note, level, pan in [
        ('tile',57,.094,-.29),('temple',64,.105,.18),('wing',69,.064,.36),
        ('gate',52,.148,-.28),('plan',59,.073,.23),('river',62,.112,-.17),
        ('wave',69,.098,.38),('glints',76,.073,.49),('bowl',64,.135,-.19),
        ('porcelain',71,.078,.29),('mountain',57,.103,-.33),('relief',64,.080,.25),
        ('strata',74,.079,.38),('board',69,.116,-.27),('shell',76,.086,.32),
        ('night',79,.09,-.38),('carbon',81,.083,.34),('card',57,.141,-.05)]:
        q = string(note,3.4 if shot=='card' else 1.85,-.13)
        for dt, v, p in [(0,1,pan),(.12,.16,-pan),(.29,.10,pan*.68)]:
            add(q,at(shot)+dt,level*v,p)

    for shot, seconds, lo, hi, gain, pan in [
        ('tile',1.95,146,1880,.019,-.33),('river',2.75,242,1460,.043,-.29),
        ('estuary',1.31,398,3570,.028,.47),('oil',.64,890,5530,.017,.39),
        ('bowl',2.1,510,4580,.031,.14),('vapour',1.55,194,2480,.029,-.37),
        ('mountain',2.35,105,1205,.031,-.2),('gather',1.1,242,2140,.038,.11)]:
        q = axis(seconds)
        x = noise(len(q),lo,hi)*(1+.26*np.sin((16 if shot=='oil' else 7)*q))
        add(x*smooth(q/.18)*smooth((seconds-q)/.34),at(shot),gain,pan)

    accents = {'gate':(153,.111), 'arch':(172,.087), 'bowl':(408,.087),
               'porcelain':(563,.077), 'board':(231,.192), 'slate':(316,.146), 'gather':(102,.121)}
    for shot, (base, level) in accents.items():
        q = axis(.65)
        x = sum(w*np.sin(2*np.pi*base*r*q)*np.exp(-d*q) for w,r,d in
                [(1,1,25),(.5,1.63,39),(.31,2.8,64),(.15,4.61,108)])
        x += .27*noise(len(q),440,6100)*np.exp(-q*135)
        add(x*smooth(q/.004),at(shot),level,.23 if shot=='slate' else -.22)

    swell = smooth((t-2.76)/9.7) * (1-.985*smooth((t-fall+.1)/.58))
    grow = (.36+.64*smooth((t-10.1)/6.5))*swell
    for f, level, phase in [(41.2,.28,0),(61.74,.105,1.4),(82.41,.16,.53),
                            (123.47,.064,.9),(185,.052,2.3),(246.94,.032,2)]:
        p = 2*np.pi*f*t+.27*np.sin(t*(.81+f*.01))
        bow = np.sin(p+phase)+.23*np.sin(2*p-.6)+.09*np.sin(3*p+.32)
        for ch in (0,1):
            track[:,ch] += (bow+.29*np.sin(p+phase+ch*1.4))*level*grow
    for frame, shot in EDIT['shots']:
        if at('board') < frame/FPS < fall and shot not in accents:
            q = axis(.28)
            x = noise(len(q),182,2400)*np.exp(-q*42) + .73*np.sin(2*np.pi*(160*q-104*q*q))*np.exp(-q*25)
            add(x*smooth(q/.006),frame/FPS,.062 if frame%2 else .045,.34 if frame%2 else -.36)

    track *= (smooth(t/.02)*smooth((t[-1]-t)/.56))[:,None]
    return np.int16(np.round(track*(28600/np.max(np.abs(track)))))


if __name__ == '__main__':
    write(Path(sys.argv[1]),RATE,score())
