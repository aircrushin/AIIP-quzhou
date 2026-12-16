"""Stream the frame-accurate edit to a BT.709 H.264 master; no frame cache on disk."""
import argparse
import json
import subprocess
from pathlib import Path

import cv2 as cv
import numpy as np

import city
import kitchen
import mountain
import stones
from lettering import Endcard, INK, PAPER, Letterpress
from optics import CUT, EDIT, FPS, Glass, sample

PLATES = city.PLATES | kitchen.PLATES | mountain.PLATES | stones.PLATES
LIGHT = {'tile', 'temple', 'moss', 'wave', 'mountain', 'etching', 'pine', 'board', 'manual', 'carbon', 'seal'}
MOTION = {'river': (.050, 1.7), 'wave': (.068, 4), 'glints': (.075, 5),
          'oil': (.038, 1.8), 'bowl': (.027, 0), 'mountain': (.037, 0)}


def picture(g, edit=EDIT):
    text = Letterpress(g.w)
    end = Endcard(g, text)
    steam = kitchen.Steam(g)
    shots = edit['shots'] + [[edit['frames'], None]]
    gather = {name: frame for frame, name in edit['shots']}['gather']
    end_speed = (EDIT['frames'] - CUT['gather']) / (edit['frames'] - gather)
    end_beat = edit.get('endcardBeat')
    flashes = edit.get('flashes') or []
    for shot_idx, ((start, name), (stop, _)) in enumerate(zip(shots, shots[1:])):
        print(f'{start/FPS:05.2f}s {name}', flush=True)
        plate = None
        if name in PLATES:
            g.rng = np.random.default_rng(1839 + CUT[name] + shot_idx * 17)
            plate = g.develop(PLATES[name](g))
        zoom, ripple = MOTION.get(name, (.042, 0))
        for frame in range(start, stop):
            if plate is None:
                if end_beat is not None:
                    im = end.frame((frame - gather) / FPS, beat_t=(end_beat - gather) / FPS)
                else:
                    im = end.frame((frame - gather)*end_speed/FPS)
            else:
                t = (frame - start)/FPS
                phase = (frame - start)/max(1, stop-start-1)
                direction = -1 if shot_idx % 2 else 1
                z = 1.027 + zoom*phase
                u = 960 + (g.x + direction*(phase-.5)*25)/z
                v = 520 + (g.y-520+4*np.sin(phase*np.pi))/z
                if ripple:
                    depth = np.clip((g.d+9)/310, 0, 1)
                    u = u + ripple*3*depth*np.sin(g.y*.052+3.4*t+g.x*.003)
                    v = v + ripple*depth*np.sin(g.y*.082-5.2*t+g.x*.011)
                im = sample(plate, u*g.s-.5, v*g.s-.5)
                if name in {'bowl', 'vapour'}:
                    im = steam.exposure(im,.3+t+(.94 if name=='vapour' else 0),name)
                if flashes:
                    ev = None
                    for idx_f, item in enumerate(flashes):
                        f0 = item['frame']
                        f1 = flashes[idx_f + 1]['frame'] if idx_f + 1 < len(flashes) else gather
                        if f0 <= frame < f1:
                            ev = (item, f0, f1)
                            break
                    if ev is not None:
                        item, f0, f1 = ev
                        if item.get('text'):
                            age = frame - f0
                            dur = f1 - f0
                            # Rhythmic flash envelope: crisp instant snap on beat, brief dark breath
                            # at the end of longer beats so each melody pulse flashes anew.
                            if dur >= 10:
                                alpha = 0.0 if age >= dur - 2 else (0.35 if age == dur - 3 else 1.0)
                            elif dur >= 7:
                                alpha = 0.0 if age >= dur - 1 else 1.0
                            else:
                                alpha = 1.0
                            if alpha > 0:
                                punch = 1.08 if age == 0 else (1.02 if age == 1 else 1.0)
                                flash = 1.0 if age == 0 else (0.45 if age == 1 else 0.0)
                                col = INK if name in LIGHT else PAPER
                                text.exposed(
                                    im,
                                    item['text'],
                                    item['size'] * punch,
                                    item.get('y', 426),
                                    col,
                                    alpha=alpha,
                                    spacing=item.get('spacing', 12),
                                    shadow=not item.get('outline', False),
                                    style=item.get('style', 'noto'),
                                    outline=item.get('outline', False),
                                    tilt=item.get('tilt', 0.0),
                                    flash=flash,
                                    x_shift=item.get('x', 0.0),
                                )
                else:
                    word = next(((s,w) for s,w in reversed(edit['words']) if s <= frame),(0,''))
                    if word[1]:
                        center = (392 if name in {'mountain','relief','etching','pine','strata'} else 450)
                        text.exposed(im,word[1],66+(frame-word[0])*.39,center,
                                     INK if name in LIGHT else PAPER,spacing=8,shadow=True)
            yield frame, g.frame_grain(im, frame)


def render(path, audio, poster, edit=EDIT):
    g = Glass(1920)
    cmd = ['ffmpeg','-nostdin','-hide_banner','-loglevel','error','-y',
           '-thread_queue_size','16','-f','rawvideo','-pixel_format','rgb24',
           '-video_size',f'{g.w}x{g.h}','-framerate',str(FPS),'-i','pipe:0','-i',audio,
           '-vf','scale=out_color_matrix=bt709:out_range=tv,format=yuv420p',
           '-map','0:v:0','-map','1:a:0','-c:v','libx264','-preset','veryfast','-crf','18',
           '-threads:v','5','-colorspace','bt709','-color_primaries','bt709','-color_trc','bt709',
           '-color_range','tv','-c:a','aac','-b:a','256k','-movflags','+faststart',
           '-t',str(edit['frames']/FPS),
           '-metadata','title=衢州',
           '-metadata',('comment=Uses reference film audio for local comparison only; see CREDITS.'
                        if edit is not EDIT else
                        'comment=Photo attributions and licensing: see accompanying CREDITS.'),path]
    poster_at = edit.get('posterFrame', 363)
    with subprocess.Popen(cmd, stdin=subprocess.PIPE) as ff:
        try:
            for index, im in picture(g, edit):
                if index == poster_at:
                    if not cv.imwrite(poster, cv.cvtColor(im, cv.COLOR_RGB2BGR), [cv.IMWRITE_JPEG_QUALITY,96]):
                        raise OSError(f'Cannot write {poster}')
                ff.stdin.write(im.tobytes())
        finally:
            ff.stdin.close()
        if ff.wait():
            raise SystemExit('FFmpeg could not complete the film')


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('film')
    cli.add_argument('audio')
    cli.add_argument('poster')
    cli.add_argument('--timeline', type=Path, help='alternate cut schedule at the same frame rate')
    a = cli.parse_args()
    edit = EDIT if a.timeline is None else json.loads(a.timeline.read_text(encoding='utf-8'))
    if edit['fps'] != FPS:
        cli.error(f'The timeline must use {FPS} fps')
    render(a.film, a.audio, a.poster, edit)
