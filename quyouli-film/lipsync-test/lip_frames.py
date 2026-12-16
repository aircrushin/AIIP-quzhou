"""Shared 25 fps QuYouli alignment, Wav2Lip mel features and mouth-only blending."""
import cv2
import numpy as np


def similarity(p):
    target = 512 * np.array([[.37691676,.46864664], [.62285697,.46912813], [.50123859,.61331904],
                            [.39308822,.725411], [.61150205,.72490465]])
    # Fit scale, roll and translation only. No deformation of the lips.
    a = np.zeros((10, 4))
    a[::2, 0], a[::2, 1], a[::2, 2] = p[:, 0], -p[:, 1], 1
    a[1::2, 0], a[1::2, 1], a[1::2, 3] = p[:, 1], p[:, 0], 1
    u,v,x,y = np.linalg.lstsq(a, target.ravel(), rcond=None)[0]
    return np.array([[u, -v, x], [v, u, y]])


def single_face_track(rows):
    """Keep the original landmarks, ignoring isolated extra Vision detections."""
    if not rows or any(not row for row in rows):
        raise ValueError('Missing face in source video')
    anchors = [i for i, row in enumerate(rows) if len(row) == 1]
    if not anchors:
        raise ValueError('No unambiguous face in source video')
    track = []
    for i, row in enumerate(rows):
        if len(row) == 1:
            track.append(row[0])
            continue
        # A sleeve detail can look like a second face. Require exactly one
        # mouth close to the track on either side; never guess by list order.
        pos = np.searchsorted(anchors, i)
        nearby = [rows[j][0]['outer'] for j in anchors[max(0, pos-1):pos+1] if abs(j-i) <= 3]
        candidates = [face for face in row if face['outer'] and nearby and all(
            np.linalg.norm(np.mean(face['outer'], axis=0) - np.mean(lips, axis=0))
            <= np.ptp(np.asarray(lips)[:, 0]) * .5 for lips in nearby
        )]
        if len(candidates) != 1:
            raise ValueError(f'Ambiguous face in source frame {i}')
        track.append(candidates[0])
    return track


def align(rows):
    from scipy.ndimage import gaussian_filter1d
    track = single_face_track(rows)
    marks = {k: gaussian_filter1d(np.array([face[k] for face in track]), .95, axis=0) for k in track[0]}
    warps, centers = [], []
    for j in range(len(rows)):
        p = {k:a[j] for k,a in marks.items()}
        lips = p['outer']
        c = (lips.min(0) + lips.max(0))/2
        width = np.ptp(lips[:, 0])
        left, right = sorted([p['left'].mean(0), p['right'].mean(0)], key=lambda pt: pt[0])
        points = np.array([left, right, p['crest'][3], lips[lips[:,0].argmin()], lips[lips[:,0].argmax()]])
        m = similarity(points)
        cloud = np.vstack([p[k] for k in ['jaw', 'brow1', 'brow2', 'outer', 'nose']])
        aligned = cloud @ m[:,:2].T + m[:,2]
        x1,y1 = aligned.min(0)
        x2,y2 = aligned.max(0)
        box = np.array([[96/(x2-x1),0,-96*x1/(x2-x1)], [0,96/(y2-y1),-96*y1/(y2-y1)]])
        warps.append([box @ np.vstack((m,[0,0,1])), m/2])
        centers.append([*c, width])
    return np.array(warps), np.array(centers)


def upstream_mel(sound, count, delay=0):
    # Wav2Lip authors' mel conventions, including the unscaled FFT and
    # area-normalized mel filters. Same PCM, frame clock and 16-bin windows.
    import librosa
    import soundfile as sf
    from scipy import signal
    x, sr = sf.read(sound, dtype='float32')
    if not len(x) or x.ndim != 1 or not 0 <= delay <= 5:
        raise ValueError('Expected mono audio and a 0–5 frame delay')
    y = signal.resample_poly(x, 16000, sr)
    y = np.pad(y, (0, max(0, count * 640 - len(y))))
    y = signal.lfilter([1., -.97], [1.], y)
    mag = np.abs(librosa.stft(np.pad(y, (0, 3200)), n_fft=800, hop_length=200, win_length=800))
    bank = librosa.filters.mel(sr=16000, n_fft=800, n_mels=80, fmin=55, fmax=7600, norm='slaney')
    db = 20 * np.log10(np.maximum(bank @ mag, 1.e-5)) - 20
    mel = np.clip(8 * (db+100)/100-4, -4, 4)
    indices = np.maximum(np.arange(count) - delay, 0) * 80 // 25
    return np.stack([mel[:,j:j+16] for j in indices])[:,None].astype(np.float32)


def patch_geometry(center):
    cx, cy, width = center
    x, y = round(cx)-76, round(cy)-56
    yy, xx = np.mgrid[:112, :152].astype('float32')
    dx, dy = xx+x-cx, yy+y-cy
    # More room for generated lower lips than for upper lips; leave nose and jaw alone.
    d = np.sqrt((dx/(width*.5+1.5))**2 + (dy/np.where(dy<0, 17., 28.))**2)
    u = np.clip((1.54-d)/.54,0,1).astype('float32')
    alpha = (u*u*(3-2*u))[:,:,None]
    flanks = (np.abs(dx)>40) & (np.abs(dx)<50) & (np.abs(dy)<14)
    return (np.s_[y:y+112,x:x+152], alpha, flanks, x, y)


def composite_patch(frame, prediction, warp, center):
    box, alpha, flanks, x, y = patch_geometry(center)
    original = frame[box].astype(np.float32)
    m = cv2.invertAffineTransform(warp)
    m[:,2] -= [x,y]
    generated = cv2.warpAffine(prediction, m, (152,112), flags=cv2.INTER_CUBIC,
                               borderMode=cv2.BORDER_REPLICATE).astype(np.float32)
    # Offset bounded to 8 levels in 8-bit BGR; use skin at the lateral edges only.
    offset = np.clip(np.median((original-generated)[flanks],axis=0),-8,8)
    patch = np.rint(original + (generated+offset-original)*alpha).clip(0,255).astype(np.uint8)
    assert np.array_equal(patch[alpha[:,:,0]==0],frame[box][alpha[:,:,0]==0])
    frame[box] = patch
    return patch
