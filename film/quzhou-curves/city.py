"""Photography, architectural printing plates, and a river under changing light."""
import cv2 as cv
import numpy as np

from optics import bell, luma, mix, ramp, rgb, sample, smooth, soft, source, unit, wash


def tile(g):
    # Raking light along the broken glaze of a cylindrical roof tile.
    d = g.d + 1.5*g.fbm(47, 5, line=True)
    sky = ramp(1 + d/478, '060d12', '102634', '245065', '89a8a1', 'efac68', 'f45125')
    sky += wash(g.pools*.005 + g.fibre*.003, 'ffe7ba')
    fissure = g.craquelure(51) * unit(.66+g.pools*.33)
    flake = .48*g.pools + .14*g.paper
    enamel = ramp(.08 + .56*bell((d-37)/56) + .19*bell((d-91)/138) + flake*.04,
                  '060b0c', '0b191a', '173634', '41716a', '9db59a', 'ffd595')
    enamel -= wash(fissure * bell((d-78)/125), '365451')
    enamel += wash((.85+.25*flake)*bell((d-4)/8), 'ff6832')
    enamel += wash(bell((d-25 + g.pools*2)/2.3), 'efcb82')
    enamel += wash((.75+.4*g.fibre)*bell((d-126 + g.pools*4)/5), '37504b')
    return g.lens(mix(sky, enamel, smooth((d+3)/6)), (d-26)/150, 9)


def temple(g, detail=False):
    x, y = g.x, g.y
    photo = source('confucius_temple')
    if detail:
        # One corner runs out of the frame, like a woodcut pulled in two passes.
        u = 958 + .179*x
        v = 269 + .179*(y-515)
    else:
        u = 640 + x*.482
        v = 290 + (y-514)*.482 - .000046*x*x
    shot = sample(photo, u, v, cv.INTER_CUBIC, cv.BORDER_REPLICATE).astype('f')
    r, green, b = cv.split(shot)
    sky = smooth((b-r-26)/38)*smooth((b-119)/58)*unit((345-v)/35)
    gray = luma(shot)
    if detail:
        plate = g.print_photo(shot, 'e2bb80', '141e23', pitch=7.5)
        orange = unit((r-green+5)/25)*unit((320-v)/28)
        plate = mix(plate, plate*rgb([1.35, .54, .33]), orange*.78)
        bg = rgb('e85b32') + g.paper[..., None]*1.55
        return mix(plate, bg, sky)
    film = ramp(gray, '0f1517', '342926', '97613b', 'ecae6c', 'fff0c9')
    film = mix(film, shot*rgb([1.19, .89, .74]), .56)
    film += wash(unit((b-r-7)/30)*gray, '024351')
    sunset = ramp(.2+.8*y/665+.04*g.fbm(223, 6, ratio=3),
                  '135161', '417e86', 'a4bdb0', 'f6dcae', 'ffd098')
    sunset = sunset + g.paper[..., None]*.48
    im = mix(film, sunset, sky)
    return im + g.light((x+606)/450, (y-378)/260, '482308')


def gate(g, detail=False):
    if detail:
        # Flatten only the curvature of the inner arch for a match cut to the plan.
        u = 645 + g.x*.115
        v = 584 + .14*g.d + 107 - np.sqrt(np.maximum(1, 107**2-((u-645)*.91)**2))
    else:
        u = 644 + g.x*.285
        v = 513 + (g.y-520)*.285
    im = sample(source('lixian_gate'), u, v, cv.INTER_CUBIC).astype('f')
    lum = luma(im)
    shadow = ramp(lum, '040f14', '162a2c', '5b6250', 'bf9a69', 'ffdb9f', 'fff5dd')
    shadow += wash(smooth((im[..., 1]-im[..., 0])/23), '043323')
    if detail:
        z = soft(lum, 4*g.s)
        print_light = (.2 + lum*.84 + (lum-z)*1.3 + g.fibre*.023 + g.silver*.048)
        return ramp(print_light, '070b10', '382420', 'a13d27', 'ea7b3c', 'ffdb98', 'ffeed1')
    return mix(shadow, im, .16) + g.light((g.x+330)/610, (g.y-614)/606, '2e1306')


def plan(g):
    # Compass-and-straightedge construction of the vault on cyanotype stock.
    x, y = g.x, g.y
    dust = g.fibre*.85 + .55*g.pools
    r = np.hypot(x, y-3520) + dust
    a = np.arctan2(x, 3520-y) + dust*.00028
    border = np.zeros_like(g.d)
    for radius, width in [(3000,2.4),(3010,1.3),(3095,2),(3267,3.7),(3290,1.8),(3331,1.5),(3475,1)]:
        border += bell((r-radius)/width)
    ray = np.abs((a+.043)%.086-.043)*r
    border += bell(ray/2.7)*smooth((r-2945)/60)*smooth((3490-r)/100)
    border += .7*bell((ray-10)/1.6)*smooth((r-3010)/10)*smooth((3331-r)/10)
    hatch = (r>3267)*(r<3331)*bell(((x+y+dust)%13-6)/1.45)
    border += .62*hatch
    border += .78*bell(((r+6)%12-6)/1.55)*((r>2980)&(r<3010))
    border += bell(((r*a+9)%18-9)/1.7)*(r<3000)*(r>2968)
    border += .88*bell((x+.68*y-395+dust)/2)*smooth((660-y)/30)
    border += .64*bell((x+.68*y-370+dust)/1.2)*smooth((560-y)/30)
    bg = rgb('225888') + g.paper[..., None]*1.03 + wash(g.fbm(383, 6)*.069, '427987')
    return mix(bg, 'fcf6de', border*unit(.91+g.silver*.24))


def moss(g):
    # Silver-gelatin leaves clinging to the curve of the masonry.
    leaves = sample(source('lixian_gate'), 427+g.x*.209, 506+g.d*.22, cv.INTER_CUBIC)
    edge = g.d - g.fbm(80, 7, .74, line=True)*12 + (luma(leaves)-.28)*70
    plate = ramp((luma(leaves)-.055)*1.7+.035*g.silver,
                 '0d1f20', '23483b', '6b8d43', 'bbbe53', 'fcdf7f', 'fff2bb')
    return mix(rgb('f1dfbd')+g.paper[..., None], plate, smooth(edge/3))


def river(g):
    x, d = g.x, g.d
    # The real far bank and its reflected image share an animated waterline.
    skyline = source('qujiang_dusk')
    shore = 452 + d*.583
    u = 631 + .622*x
    sky = sample(skyline, u, np.minimum(shore, 455), cv.INTER_CUBIC).astype('f')
    shore_colour = ramp(luma(sky), '04161b', '103136', '2b5454', '5a8385', 'ebb387', 'ffdfaa')
    sky = mix(shore_colour, sky, .24)
    ripple = g.fbm(71, 6, .63, ratio=11)
    depth = 3 + np.maximum(0, d)*.063
    bank = sample(skyline, u + ripple*depth, 453 - d*.51 + ripple*depth)
    ref = ramp(luma(bank) + ripple*.091, '071a1c', '1a4146', '387078', 'f2995b', 'ffdaa7')
    actual = sample(skyline, u, 456+d*.183)
    ref += wash((luma(actual)-.66)*.43, 'ffdec1')
    return mix(sky, ref, smooth((d+ripple*4)/9)) + g.light((x+486)/580, (d+350)/410, '521803')


def estuary(g):
    # Aerial interpretation of water folding around a sandbar. Three tints of silt.
    x, y = g.x, g.y
    stream = g.fbm(170, 7, .63, ratio=2)
    bend = .00000044*x**3 - .00039*x*x + 47*np.sin(x*.006)
    h = y - 507 + bend + g.fbm(125, 7, .64, line=True)*10 + 3.2*g.fibre
    shelf = h + .43*(y-490) + 15*stream
    water = ramp(.34 + .058*stream + .018*g.paper + .48*bell((h+35)/78),
                 '07191d','0b454b','167374','55a69a','d0d6ad')
    sand = ramp(.6+.072*np.sin(shelf*.14)+.08*stream+.014*g.paper,
                '462719', 'a45127','cf854a','f4cb8e','ffecc0')
    trees = sample(source('qingyang_village'), 186+x*.185, 600+h*.41)
    forest = ramp(luma(trees)+.025*g.silver,'082425','1b4739','6c8034','afae5e','e4cf77')
    bar = mix(sand, forest, smooth((h-115+stream*15+g.fibre*5)/8))
    im = mix(water, bar, smooth((h+stream*3)/5))
    im += wash(bell((h+g.pools*4+12)/5)*unit(.77+g.silver*.25), 'e6e4bd')
    return im


def wave(g, gold=False):
    # Facets are derivatives of an anisotropic wave field. Only a few face the sun.
    x, d = g.x, g.d
    n = g.fbm(160, 7, .68, ratio=8)
    slope = cv.Sobel(n, cv.CV_32F, 0, 1, ksize=3) * .44
    edge = d+g.fbm(45, 6, .6, line=True)*4.5
    glare = unit((slope+.49)**2*.18)*bell((x+112+n*59)/517)
    crest = bell((edge-83)/129)
    if gold:
        shade = .04+.19*crest+.08*n+.48*glare
        ripples = ramp(shade, '110f14','351d24','9c4827','f0993b','ffdd87','ffffe1')
        ripples += wash(crest*glare*1.65, 'fff6cb')
        back = ramp(1+d/500, '0c151a', '13191e', '43232a', 'b75124')
    else:
        shade = .15+.145*n+.32*crest+.35*glare
        ripples = ramp(shade,'041319','08303b','146d73','48a6a1','cbe7ce','fffbd8')
        back = rgb('efd5aa') + g.paper[..., None]*.72
    surface = mix(back, ripples, smooth(edge/4))
    return g.lens(surface, (d-85)/265, 19 if gold else 9)


PLATES = {'tile':tile,'temple':temple,'wing':lambda g: temple(g, True), 'gate':gate,
          'arch':lambda g: gate(g, True), 'plan':plan, 'moss':moss, 'river':river,
          'estuary':estuary,'wave':wave,'glints':lambda g: wave(g, True)}
