"""Amber emulsion, braised duck, steam, and the cross section of a glazed bowl."""
import math

import cv2 as cv
import numpy as np

from optics import bell, byte, luma, mix, ramp, rgb, sample, smooth, soft, source, unit, wash


def droplets(g, im, count, red):
    # Each lens has a dark occluded centre, a caustic, skylight and two softbox glints.
    for i in range(count):
        x = g.rng.uniform(-1000, 1000)
        rad = g.rng.uniform(2, 8) if i < count*.93 else g.rng.uniform(15, 55)
        local = g.rng.exponential(58) + rad*.36
        y = local + 519 + .000157*x*x
        if i < count*.93:
            y += g.rng.uniform(-rad, 304)
        x, y = int((x+960)*g.s), int(y*g.s)
        rx, ry = rad*g.s, rad*g.s*g.rng.uniform(.57, .96)
        lt, rt = max(0, int(x-rx-4)), min(g.w, int(x+rx+4))
        tp, bt = max(0, int(y-ry-4)), min(g.h, int(y+ry+4))
        if lt >= rt or tp >= bt:
            continue
        u = (np.arange(lt, rt, dtype='f')[None, :]-x)/rx
        v = (np.arange(tp, bt, dtype='f')[:, None]-y)/ry
        u = u + .17*v + g.fibre[tp:bt, lt:rt]*.037
        r = np.hypot(u, v)
        light = .175+.24*v+.14*u+.17*r+.55*bell((r-.91)/.08)+.13*bell((r-.62)/.15)
        body = ramp(light, *(['3a000c','b2061a','ed231b','fd7644','fed99f'] if red else
                             ['210f0f','6b3011','d3701b','ffc54d','fff3cf']))
        spec = 1.4*bell((u+.43)/.26)*bell((v+.53)/.095)+.94*bell((u+.69)/.13)*bell((v+.28)/.16)
        body += wash(spec, 'fffbe7')
        patch = im[tp:bt, lt:rt]
        patch[:] = mix(patch, body, smooth((1.06-r)*min(12, rx)))
    return im


def oil(g):
    d = g.d + 2*g.fibre
    flora = g.fbm(107, 6, .66)
    light = .24 + .39*bell((d-130)/179) + .055*flora + .13*np.sin(d*.033+flora*.28)
    broth = ramp(light+.019*g.silver, '2e0b07', '833011', 'cf5c10', 'f2a424', 'ffdc60', 'fff193')
    broth += wash(bell((d-10)/10)+.4*bell((d-62)/4), 'e0d2a4')
    back = rgb('0b0f12') + g.light((g.x+560)/430, (g.y-465)/276, '462621')
    im = mix(back, broth, smooth(d/6))
    return g.lens(droplets(g, im, 850, False), (g.d-70)/229, 15)


def bowl(g):
    x, y = g.x, g.y
    back = rgb('090f11') + g.light((x+192)/704, (y-405)/440, '324e49')
    back += g.light((x-840)/650, (y-481)/506, '531d0e')
    back += wash(bell((y-860)/147), '180b05')
    for _ in range(18):
        cx, cy = g.rng.choice([-1,1])*g.rng.uniform(590,1099), g.rng.uniform(50,698)
        rad = g.rng.uniform(15, 90)
        disc = smooth(1.2-np.hypot((x-cx)/rad,(y-cy)/rad))
        back += wash(disc*g.rng.uniform(.09,.4), 'e89449')
    # Elliptical porcelain lip. The front of the lip occludes the food and steam.
    r = np.hypot(x/839, (y-737)/239)
    side = np.sqrt(np.maximum(0, 1-(x/850)**2))
    front = y-737-239*side
    brine = source('duck')
    food = sample(brine, 794+x*.903, 764+1.61*(y-743), cv.INTER_CUBIC).astype('f')
    value = luma(food)
    grade = ramp(value, '130906','420f07','a03311','d77723','ffcc74','fff0ce')
    food = mix(grade, food, .32)
    food *= (.48+.54*bell((y-671)/244))[:, :, None]
    food += wash(unit((value-.66)*3)*(.5+.5*g.silver), 'e78742')
    food = g.lens(food,(y-734)/320,11)
    # Broken silhouette against the back rim echoes the spices.
    fill = (1-r)*230 + unit((709-y)/80)*(29+11*g.fbm(96,6,.59,line=True))
    body = (np.abs(x)-844+np.maximum(0, y-739)**1.46*.035)
    china = ramp(.43+.37*np.cos((x+232)/421) - .0021*(front+24)+g.fibre*.019,
                 '090f15', '10282c', '2c6062', '699691', 'cbd8bb','fbf2d8')
    china += wash(bell((front-34)/6), '081e26')-wash(bell((front-43)/5), '30565e')
    china += wash(bell((front-68)/4), '71806d')
    im = mix(back, china, smooth(-body/4)*smooth((y-722)/15))
    rim = ramp((1.063-r)*10+.22*g.fibre*.1,'724a2c','f9d899','fffce7','abc5b1','52696a','2c2720')
    im = mix(im, rim, smooth((1.021-r)*169))
    im = mix(im, food, smooth((fill-10)/7))
    im += g.light((x+494)/376, (y-603)/228, '301003')
    return im


def porcelain(g):
    x, d = g.x, g.d+1.5*g.fibre
    seams = g.craquelure(92)
    a = x*(1+.00025*d) + g.pools*2
    glaze = .75 - .12*bell((d-115)/54) + g.fibre*.038 + g.silver*.025
    body = ramp(glaze, '102027', '285353', '599290', 'b9d7bc', 'ffeed7')
    # Seigaiha-like rows rolled from a repeating carved block onto the ceramic.
    marks = np.zeros_like(d)
    for k in range(6):
        shift = (a + 94*(k%2))%188 - 94
        h = d-217-62*k
        radius = np.hypot(shift, h)
        ink = bell(((radius+7.5)%15-7.5)/4.7)
        marks = np.where((radius<103)&(h<2), ink, marks)
    marks += bell((d-80)/9)+bell((d-57)/4)+bell((d-112)/3)
    body = mix(body,'0d3844',marks*unit(.95+g.silver*.14+g.pools*.13))
    body -= wash(seams*.29, '4c725a')
    body += wash(bell((d-39)/10), 'e7f9dc')
    body = mix(body,ramp(.5+g.pools*.18+g.silver*.13,'2e1911','c27a3a','fce49c'), smooth((30-d)/7))
    return mix(rgb('121717') + g.paper[..., None]*.24, body, smooth(d/4))


def spice(g):
    im = sample(source('duck'), 378+g.x*.304, 371+g.d*.52)
    grain = luma(im)
    paprika = ramp(.02+.96*grain+.091*g.pools+.031*g.silver,
                   '310618','690719','b40b1d','ea301b','ff8137','ffed88')
    edge = g.d + 7*g.fbm(75,6,.63,line=True)
    im = mix(rgb('0d1719')+g.paper[..., None]*.25, paprika, smooth(edge/4))
    return droplets(g, im, 335, True)


def vapour(g):
    d = g.d + g.fibre*2
    strata = .46+g.pools*.14 + g.silver*.055 + .13*np.sin(d*.075+g.fibre)
    top = ramp(strata, '300817','781419','ce3713','fd9637','ffefba')
    rim = mix(rgb('061517')+g.light((g.x+455)/596, (d+26)/258,'29514d'), top, smooth(d/7))
    return rim+wash(bell((d-5)/7), 'ffdbab')


class Steam:
    """Domain-warped density, advected upwards independently from the plate."""
    def __init__(self, g):
        self.w = min(840, g.w)
        self.h = self.w*9//16
        self.x = np.linspace(-960,960,self.w,dtype='f')[None,:]
        self.y = np.linspace(0,1080,self.h,dtype='f')[:,None]
        self.field = cv.resize(g.fbm(102, 6, .62), (self.w, self.h))
        self.flow = cv.resize(g.fbm(271, 6, .57), (self.w, self.h))

    def exposure(self, im, time, name):
        x, y = self.x, self.y
        z = (y + 182*time)*self.h/1080
        drift = sample(self.flow,(x+960-40*time)*self.w/1920,z*.74)
        u = x+960+83*drift+69*np.sin(.009*y+time*2) - time*73
        f = sample(self.field,u*self.w/1920,z + 28*drift)
        high = soft(f, 2)
        smoke = unit(.36 + .29*f) + .39*bell((high-.57)/.26)
        smoke *= unit(.6 + .38*drift)
        plume = bell((x+315+106*drift)/188)+.87*bell((x-226+71*drift)/156)
        mask = plume*smooth((815-y)/304)*smooth(y/213)
        density = soft(smoke*mask, 2.4)
        if name=='vapour':
            density *= 1.35
        opacity = cv.resize(density, (im.shape[1], im.shape[0]))
        return byte(mix(im,'fdf0d5',opacity*.69))


PLATES = {'oil':oil, 'bowl':bowl, 'porcelain':porcelain, 'spice':spice, 'vapour':vapour}
