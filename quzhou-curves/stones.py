"""Go, seen first on the board and then as stone, shell, paper and ink."""
import cv2 as cv
import numpy as np

from optics import bell, luma, mix, ramp, rgb, sample, smooth, soft, source, unit, wash


def board(g):
    # This photograph is a study of Go, not a claim of footage from Lanke Mountain.
    x, y = g.x, g.y
    image = sample(source('lanke_weiqi'), 967+.854*x, 804+.822*(y-519), cv.INTER_CUBIC)
    val = luma(image)
    grade = ramp(val, '061416', '21302f', '565140', '9d7445', 'e5b474', 'ffebce')
    image = mix(grade, image*rgb([1.04,.94,.8]), .61)
    image += g.light((x+668)/576, (y-575)/472, '2c2415')
    return image


def stone(g, kind):
    # Render the rounded shoulder as a curved exposure, rather than draw an outline.
    x = g.x
    d = g.d + g.fbm(77, 6, .6, line=True)*1.7
    z = g.fbm(196, 7, .6, ratio=4)
    curvature = bell((d-82)/139)
    reflection = (.71+.29*bell((x+210)/604))*bell((d-22+z*4)/22)
    if kind == 'slate':
        light = .05+.23*curvature+.29*reflection+.09*g.fibre+.072*g.silver
        surface = ramp(light, '031012', '112929', '255050', '568d8c', 'e7e7c6')
        surface += wash(bell((d-3.5)/6)*unit(.85+.25*g.silver), 'b0c7a8')
        surface -= wash(bell((d-55+z*18)/5)*unit(.62+g.fibre*.38),'1b3736')
        field = rgb('0b1017') + g.light((x+121)/618,(d+120)/203,'40322d')
    elif kind == 'night':
        gleam = (bell((d-24+12*z)/12)+.58*bell((d-74+18*z)/24)) * bell((x-375)/659)
        light = .10+.24*curvature+.055*g.pools+.34*gleam+.035*g.silver
        surface = ramp(light, '080d17', '182831', '405062', '8f7480', 'dd9a89', 'f2d5b2')
        field = rgb('1b1422') + g.light((x-400)/837, (d+55)/295, '743a2e')
    elif kind == 'carbon':
        pores = smooth((g.silver-.67)*1.45)*smooth(.58+g.fibre*.3)
        light = .10+.29*reflection+.26*curvature+.15*z+.18*pores
        surface = ramp(light,'090e18','151f2e','40505c','7b9a9c','d2e1ca','fff4d8')
        field = rgb('e1d5b9') + g.paper[..., None]*.71
    elif kind == 'rim':
        light = .07+.34*reflection+.15*curvature+.12*z+.033*g.silver
        surface = ramp(light, '041519', '11232a', '2b565b', '6f8a83', 'e6d7ae')
        field = rgb('0b1318') + g.light((x-55)/767,(d+62)/128,'163446')
        surface += wash(bell((d-1)/8)*.84, 'bfc3a2')
        surface += wash(bell((d-13)/11)*.52, '9e6442')
    else:
        raise ValueError(kind)
    rim = mix(field,surface,smooth((d+2)/5))
    return g.lens(rim,(d-24)/460,10)


def shell(g, pearl=False):
    y, x, d = g.y, g.x, g.d
    f = g.fbm(110, 5, .58, ratio=2.4)
    vein = d+28*np.sin(x/310)+11*g.fbm(190, 5, ratio=2.2)+1.4*f
    stripe = .54+.24*np.sin(vein*.125)+.10*np.sin(vein*.295)+.045*g.silver
    cos = unit(.76+.24*bell((x+298)/604)-.0028*np.abs(d-108))
    if pearl:
        # Cool moonlight over warm, slightly iridescent nacre.
        ivory = ramp(.38+.44*cos+.15*stripe+.035*f, '37262c','725962','ac8192','cbb1a3','f6dfb7','ffffdc')
        sky = rgb('170e22') + g.light((x+170)/864, (d+200)/455, '552638')
    else:
        ivory = ramp(.26+.42*cos+.28*stripe+.035*f, '262e36','716d71','a5978c','d9cbb0','ffedca')
        sky = rgb('1b3c51') + g.paper[...,None]*.62 + g.light((x-334)/800,(d+380)/400,'254956')
    ivory += wash(bell((d-13)/11)*(.66+.10*f),'fff7d8')
    ivory -= wash(bell((d-32+f*.9)/6),'554744')
    return mix(sky,ivory,smooth((d+f*1.4)/4))


def manual(g):
    x, d = g.x, g.d + g.fibre*.9
    # The board is an original composition, printed in black on a buckled page.
    px = x*(1-.0006*d) + 64 + .27*d
    py = d*.74 + .00016*x*x + 37*np.sin(x/829)
    a = (px+59)%118-59
    b = (py+40)%80-40
    ix = np.floor((px+59)/118).astype('int16')
    iy = np.floor((py+40)/80).astype('int16')
    grid = unit(bell(a/2.4)+bell(b/2.1))
    ink = unit(.81+g.silver*.3+g.pools*.115)
    stock = rgb('f1deba') + g.paper[...,None] - wash(bell((d-13)/29), '392719')
    sheet = mix(stock, '252621', grid*ink)
    ro = np.hypot(a,b*1.43)+g.fibre*1.2
    for i,j,w in [(-6,2,1),(-5,4,0),(-4,1,0),(-3,2,1),(-2,4,0),(-1,1,0),(0,2,1),
                  (1,2,0),(2,1,1),(2,3,0),(3,3,0),(4,2,1),(5,1,1),(6,3,0),(7,3,1)]:
        spot = (ix==i)&(iy==j)
        if w:
            sheet = mix(sheet,stock,smooth((34-ro)/3)*spot)
            sheet = mix(sheet,'252621',bell((ro-34)/3.2)*ink*spot)
        else:
            sheet = mix(sheet,'252621',smooth((36-ro)/3)*ink*spot)
    back = rgb('e3d5ad') + g.paper[...,None]*1.2
    back -= wash(bell((d+21)/25), '604632')
    return mix(back,sheet,smooth(d/3.3))


def wood(g):
    d = g.d + g.fbm(85, 5, .59, line=True)*4.7
    x, y = g.x, g.y
    knot = np.hypot((x+328)*.54, y-880)
    z = knot+21*g.fbm(125, 8, .62, ratio=2.4)+3.2*g.fibre
    fig = .134*np.sin(z*.089)+.14*np.cos(z*.142)+.12*np.sin(z*.217)
    fig += .108*g.fbm(46, 7, .67, ratio=.2)+.025*g.silver
    body = ramp(.53+fig,'311b16','664124','b06a31','e6a352','ffce7d','fff3bb')
    stain = np.sin(z*.091)+.32*g.pools
    body -= wash(smooth((stain-.58)*2)*.32,'7d522f')
    ground = rgb('6e4129')+g.light((x+120)/1100,(d+491)/505,'713420')
    ground += g.paper[...,None]*.89
    return mix(ground,body,smooth(d/4.8))


def seal(g):
    d = g.d + 5*g.fbm(124,7,.62,line=True) + 1.4*g.fibre
    stock = rgb('eee1c6')+g.paper[...,None]*.84
    weave = g.fbm(38,6,.62,ratio=.85)+.38*g.silver
    clogged = .44+.09*g.pools+.08*g.fibre+.12*weave
    vermilion = ramp(clogged,'3a141c','781e24','b42d28','d54d39','ea8961','fae2c4')
    vermilion = mix(vermilion, stock, smooth((weave-.96)*2.4)*.56)
    arc = (d-19 + g.fibre*1.4)
    vermilion = mix(vermilion, '521e26', bell(arc/6.5)*unit(.71+g.silver*.26))
    return mix(stock, vermilion, smooth(d/3.3))


PLATES = {'board':board, 'slate':lambda g: stone(g,'slate'), 'shell':shell, 'manual':manual, 'wood':wood,
          'night':lambda g: stone(g,'night'), 'pearl':lambda g: shell(g,True),
          'carbon':lambda g: stone(g,'carbon'), 'seal':seal, 'rim':lambda g: stone(g,'rim')}
