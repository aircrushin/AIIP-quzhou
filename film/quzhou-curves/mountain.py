"""Lanke's stone beam interpreted in relief, carved ink and mineral pigment."""
import cv2 as cv
import numpy as np

from optics import bell, luma, mix, ramp, rgb, sample, smooth, soft, source, unit, wash


def rock(g, kind):
    x, y, d = g.x, g.y, g.d
    fbm = g.fbm(146, 8, .72, ratio=1.5)
    ridge = g.fbm(152, 7, .64, line=True)
    ledge = d + 34*ridge + 5*g.fbm(17, 4, line=True)
    if kind=='mountain':
        # The Tiansheng stone beam is a motif, not a literal elevation survey.
        ledge += 43*bell((x+135)/348) - 86*bell((x-485)/325)
    lamina = y + 14*np.sin(x*.008) + 31*fbm + 58*ridge
    bands = np.sin(lamina*.049+g.fibre*.42) + .42*np.sin(lamina*.105+g.pools*.69)
    height = fbm*19 + g.fibre*1.65 + bands*6
    sx = cv.Sobel(height,cv.CV_32F,1,0,ksize=3)*(.15*g.s)
    sy = cv.Sobel(height,cv.CV_32F,0,1,ksize=3)*(.15*g.s)
    sun = unit((.72+sx*.54+sy*.44)/np.sqrt(1+sx*sx+sy*sy))
    shade = .24+.53*sun+.12*fbm+.012*g.paper
    shade -= bell((bands+.52)/.23)*.08
    if kind=='relief':
        ridge = ramp(shade,'090b15','323349','7d8290','d7d4bb','fff5d4')
        ridge += wash(bell(ledge/11)*(.42+.19*fbm),'f3f2cd')
        return mix(rgb('0b1015') + .25*g.paper[..., None], ridge, smooth(ledge/3))
    if kind=='strata':
        shade += .16*np.sin(lamina*.088+fbm*.82)
        ridge = ramp(shade,'27172a','5a263c','b74a41','f89d69','fbdc9e')
        return mix(rgb('213e49')+g.paper[..., None]*.76, ridge, smooth(ledge/4))
    # Long-distance hills are layered separately from the sunlit rock face.
    haze = ramp(.31+.68*y/798+g.fbm(259,5,ratio=4)*.028,'253642','3f6975','8ba6a6','dac4a2','f8d7a7')
    for i, col in enumerate(['87a7a2','678b8b','3d676d']):
        a = g.fbm(219+52*i,7,.61,line=True)
        z = y-(408+34*i)+a*(32-4*i)+23*np.sin(x*(.005-i*.00056)+i*1.3)-.000086*x*x
        distance = np.clip(z/(120-12*i),0,1)
        crest = rgb(col) + g.paper[..., None]*.37 - wash(distance*.55,'5a5e50')
        haze = mix(haze,crest,smooth(z/(3+i*3))*(1-bell((z-92-i*12)/(59+i*8))*.39))
    shade -= .24*bell((x-382)/585) + .095*bell((ledge-155)/119)
    ridge = ramp(shade,'112526','234345','394c44','718273','be9e74','f5d7a0')
    lichen = g.fbm(48,6,.54) + .08*g.silver
    shrubs = smooth((lichen+.12*fbm-.26)*2.2)*smooth(.7+.15*bands)*smooth((ledge-18)/22)
    ridge = mix(ridge, ramp(.28+.44*sun+.08*g.fibre,'0f201d','224035','436647','858a62','bba97d'),shrubs*.48)
    # Rough arch opening and the shaded undersurface of the sandstone bridge.
    xn = (x+104)/249
    bore = np.hypot(xn, (np.minimum(y,684)-684)/113)
    rock_edge = (1-bore)*126 - 4.2*fbm - 2.3*g.fibre
    inside = smooth(rock_edge/4)
    dark = smooth((rock_edge+54)/45)-inside
    ridge = mix(ridge, ridge*rgb([.47,.53,.56]), dark*.89)
    arch = smooth(ledge/4)*(1-inside)
    im = mix(haze,ridge,arch)
    # Forest softly obscures the feet of the beam without hiding the aperture.
    foret = y-731 + 84*bell((x+510)/500) + 29*ridge_profile(g) + 7*g.fibre + .000040*x*x
    bracken = ramp(.37+.31*sun+.18*lichen+.04*g.silver, '081c1d','1a3b35','355843','6b7e54','c6b687')
    im = mix(im,bracken,smooth(foret/4))
    return g.lens(im,(y-578)/575,9)


def ridge_profile(g):
    return g.fbm(110,8,.58,line=True)


def etching(g):
    x, d = g.x, g.d
    roll = g.fbm(177, 8, .58)
    crest = d + 28*g.fbm(150, 7, .64, line=True) + g.fibre*3
    field = .79*crest+13*np.sin(x/136)+23*roll+.49*g.paper
    contour = np.abs((field+7)%14-7)
    hatch = bell((contour+2.5*g.noise(19))/1.8)*(.74+.22*g.silver)
    hatch *= smooth((d+31)/51)*unit(.81+roll*.35)
    burin = bell(((.71*x+.93*d+8*roll)%16-8)/1.75)
    ink = unit(hatch+.45*burin*smooth((roll+.29)*1.67)*smooth((d+23)/92))
    body = mix('eac786','2f211f',ink)
    pool = smooth(.46+roll*.6)*smooth(crest/185)
    body = mix(body,'a7542f',pool*.44)
    tone = rgb('f0dbac')+g.paper[..., None]*1.06
    im = mix(tone,body,smooth(crest/5))
    im = mix(im,'352829',bell(crest/3.6)*unit(.88+g.silver*.19))
    return im + g.light((x-310)/676, (d+14)/289,'2e1c05')


def pine(g):
    # Needle fall is drawn as hundreds of separate bristles, with two focus planes.
    d = g.d + 28*g.fbm(122,7,.62,line=True)
    im = mix(rgb('ac552e')+g.light((g.x-110)/870,(g.y-630)/475,'8f6230')+g.paper[...,None],
             ramp(.21+.16*g.fibre+.15*g.pools,'112828','294434','5b6440','897d43'),smooth((d+7)/11))
    brush = np.zeros((g.h,g.w,3),'uint8')
    mask = np.zeros((g.h,g.w),'uint8')
    for _ in range(790):
        p = int(g.rng.integers(0,g.w))
        x = p/g.s-960
        y = 519+.000157*x*x+g.rng.exponential(181)+g.rng.uniform(-42,145)
        length = g.rng.uniform(13,130)
        angle = g.rng.uniform(-.94, .94) + .38*x/960
        q = (int(p+np.sin(angle)*length*g.s),int((y-np.cos(angle)*length)*g.s))
        p = (p,int(y*g.s))
        col = tuple(float(k) for k in ramp(np.float32(g.rng.uniform(.03,.96)), '081c1e','344c32','78844c','cad194'))
        cv.line(brush,p,q,col,max(1,int(g.s*g.rng.uniform(1.5,4))),cv.LINE_AA)
        cv.line(mask,p,q,255,max(1,int(g.s*3)),cv.LINE_AA)
    return mix(im,soft(brush,1.5*g.s),mask.astype('f')/275)


PLATES = {'mountain':lambda g: rock(g,'mountain'), 'relief':lambda g: rock(g,'relief'),
          'etching':etching, 'pine':pine, 'strata':lambda g: rock(g,'strata')}
