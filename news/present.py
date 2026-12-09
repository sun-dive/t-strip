"""The presenter as one transparent layer: her clips played end to end, her mouth laid on, the green keyed out.

usage: python3 news/present.py <timeline.json> <out.mkv>

Reads the timeline's "presenter" entry: {"clips": [[clip.mp4, track.json, [R, G, B], frames], ...], "avatar":
avatar.json (see mouth.py), "speech": speech.json, "w": 750, "h": 1350, "length": seconds}. The clips play in order,
each from its first frame to its last (each starts and ends in the same pose, so the joins do not show); [R, G, B] is
the clip's green, as measured; frames, if given, is how many frames it takes: more than it has plays it slower
(frames repeated), fewer faster (frames skipped), first and last kept. The speech's times are the video's. Writes
<w> x <h> at 24 fps, lossless, with its alpha (not premultiplied).

A clip may have her further to one side than the reference: each is moved back by where her face is in its first
frame (its track's first point against its centre), so she stands in the same place in every clip. "margin", if
given, is columns of room at each side, in the clips' pixels, for a hand reaching past a moved clip's edge; <w> x <h>
is then the clip and its margins.

The key, per pixel: the green's strength d = G - max(R, B) sets the opacity, (140 - d) / 110, clipped, and below
0.08 none at all; the green's own share, (1 - opacity) times the measured green, is taken off each channel, and green
is kept no higher than red or blue. The outer 14 columns at each side fade out (a clip's edges are not clean). The
picture is resized premultiplied, so no green or black creeps in at the edges.
"""
import json, subprocess, sys
import numpy as np
import torch
import torch.nn.functional as F

from mouth import Mouth, FPS

CUT, SPAN, FLOOR = 140, 110, 0.08      # opacity = clip((CUT - d) / SPAN), none below FLOOR
EDGE = 14                              # columns faded out at each side


def key(f, green):
    """Premultiplied RGBA floats (0-1) of one green-screen frame."""
    rgb = f.astype(np.float32)
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    a = np.clip((CUT - (g - np.maximum(r, b))) / SPAN, 0, 1)
    a[a < FLOOR] = 0
    br, bg, bb = green
    pr = np.maximum(0, r - (1 - a) * br)
    pb = np.maximum(0, b - (1 - a) * bb)
    pg = np.clip(g - (1 - a) * bg, 0, np.maximum(pr, pb))
    W = f.shape[1]
    x = np.arange(W, dtype=np.float32)
    side = np.clip(x / EDGE, 0, 1) * np.clip((W - 1 - x) / EDGE, 0, 1)
    return np.stack([pr, pg, pb, a * 255], -1) * side[None, :, None] / 255


def main():
    tl, out = json.load(open(sys.argv[1])), sys.argv[2]
    p = tl['presenter']
    w, h, length = p['w'], p['h'], p['length']
    speech = json.load(open(p['speech']))
    tracks = {}
    for clip, trk, *_ in p['clips']:
        tracks[trk] = json.load(open(trk))
    mouth = Mouth(p['avatar'], speech['sounds'], tracks[p['clips'][0][1]]['centre'])
    W, H = mouth.size
    enc = subprocess.Popen(['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'rgba', '-s', f'{w}x{h}',
                            '-r', str(FPS), '-i', '-', '-c:v', 'ffv1', '-pix_fmt', 'bgra', out], stdin=subprocess.PIPE)
    m = p.get('margin', 0)
    n, total = 0, int(np.ceil(length * FPS))
    for clip, trk, green, *count in p['clips']:
        have = len(tracks[trk]['frames'])
        count = count[0] if count else have
        # where she stands in this clip against the reference (her face in its first frame): the clip is moved back
        # by that much, so she does not jump between clips
        first, centre = tracks[trk]['frames'][0], tracks[trk]['centre']
        dx, dy = round(first[0] - centre[0]), round(first[1] - centre[1])
        # for each frame wanted, the clip's frame it shows (first and last kept)
        pick = [round(j * (have - 1) / max(1, count - 1)) for j in range(count)]
        dec = subprocess.Popen(['ffmpeg', '-v', 'error', '-i', clip, '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'],
                               stdout=subprocess.PIPE)
        i, j = -1, 0
        while n < total and j < count:
            while i < pick[j] and (buf := dec.stdout.read(W * H * 3)) and len(buf) == W * H * 3:
                i += 1
                src = np.frombuffer(buf, np.uint8).reshape(H, W, 3)
            f, _ = mouth.lay(src, tracks[trk]['frames'][i], n / FPS)
            k = key(f, green)
            if m or dx or dy:                  # on a wider canvas, moved back by where she stands in this clip
                canvas = np.zeros((H, W + 2 * m, 4), np.float32)
                x0, y0 = m - dx, -dy
                cx0, cy0 = max(0, -x0), max(0, -y0)
                cx1, cy1 = min(W, W + 2 * m - x0), min(H, H - y0)
                canvas[cy0 + y0:cy1 + y0, cx0 + x0:cx1 + x0] = k[cy0:cy1, cx0:cx1]
                k = canvas
            k = torch.from_numpy(k).permute(2, 0, 1)[None]
            k = F.interpolate(k, size=(h, w), mode='bicubic', align_corners=False, antialias=True)[0]
            k = k.clamp(0, 1).permute(1, 2, 0).numpy()
            a = k[..., 3:4]
            rgb = np.where(a > 0, k[..., :3] / np.maximum(a, 1e-6), 0)
            enc.stdin.write((np.concatenate([np.clip(rgb, 0, 1), a], -1) * 255 + 0.5).astype(np.uint8).tobytes())
            n, j = n + 1, j + 1
        if n >= total or j < count:
            dec.kill()                 # stopped mid-clip: the rest of it is not wanted
        dec.stdout.close()
        dec.wait()
        if n >= total:
            break
    enc.stdin.close()
    enc.wait()
    print(f'presenter: {n} frames, {len(p["clips"])} clips')


if __name__ == '__main__':
    main()
