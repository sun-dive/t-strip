"""Track the presenter's face through a clip: position and size of her eyes, brows and nose in every frame.

usage: python3 news/track.py <clip.mp4> <reference.mp4> <avatar.json> <out.json>

<avatar.json> describes the presenter (see mouth.py): here its "size", the clips' width and height, and its "face",
[x0, y0, x1, y1]: the box of the upper face (brows to nose tip, which the mouth never moves) in the reference frame.
The reference is the first frame of <reference.mp4>; every clip starts on the same still, though not always in the
same place in the frame (a clip may have her further to one side). The face is first found anywhere in the clip's
first frame, at a quarter of the size; then in each frame it is matched at sizes 0.92 to 1.10 by normalised
cross-correlation, within 40 px of the previous frame's match (of that first find, for the first frame), and refined
below a pixel and below a size step by fitting a parabola through the best score and its neighbours.

out.json: {"centre": [cx, cy], "frames": [[x, y, size, score], ...]}: a point p in the reference lies at
(x, y) + size * (p - centre) in that frame.
"""
import json, subprocess, sys
import numpy as np
import torch
import torch.nn.functional as F

SIZES = np.round(np.arange(0.92, 1.1001, 0.01), 3)
REACH = 40


def frames(path, W, H, count=None):
    limit = ['-frames:v', str(count)] if count else []
    p = subprocess.Popen(['ffmpeg', '-v', 'error', '-i', path, *limit, '-f', 'rawvideo', '-pix_fmt', 'gray', '-'],
                         stdout=subprocess.PIPE)
    while (buf := p.stdout.read(W * H)) and len(buf) == W * H:
        yield torch.from_numpy(np.frombuffer(buf, np.uint8).reshape(H, W).astype(np.float32))
    p.wait()


def ncc(region, tmpl):
    """Normalised cross-correlation of tmpl over every position in region."""
    t = tmpl - tmpl.mean()
    tn = t.norm()
    n = t.numel()
    r = region[None, None]
    num = F.conv2d(r, t[None, None])[0, 0]
    ones = torch.ones_like(t)[None, None]
    s1 = F.conv2d(r, ones)[0, 0]
    s2 = F.conv2d(r * r, ones)[0, 0]
    den = torch.sqrt(torch.clamp(s2 - s1 * s1 / n, min=1e-6)) * tn
    return num / den


def peak(a, i):
    """Sub-step offset of the peak at i from a parabola through i-1, i, i+1."""
    if 0 < i < len(a) - 1:
        d = a[i - 1] - 2 * a[i] + a[i + 1]
        if d < 0:
            return 0.5 * (a[i - 1] - a[i + 1]) / d
    return 0.0


def locate(frame, face):
    """Roughly where face's centre is in frame: matched over the whole frame, both at a quarter of the size."""
    quarter = lambda a: F.avg_pool2d(a[None, None], 4)[0, 0]      # noqa: E731
    m = ncc(quarter(frame), quarter(face))
    j, i = divmod(m.flatten().argmax().item(), m.shape[1])
    th, tw = face.shape
    return i * 4 + tw / 2, j * 4 + th / 2


def main():
    clip, ref_path, avatar, out = sys.argv[1:5]
    av = json.load(open(avatar))
    W, H = av['size']
    x0, y0, x1, y1 = av['face']
    ref = next(frames(ref_path, W, H, 1))
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    base = ref[y0:y1, x0:x1]
    tmpls = {s: F.interpolate(base[None, None], scale_factor=float(s), mode='bilinear', antialias=True,
                              align_corners=False)[0, 0] for s in SIZES}
    px, py, rows = None, None, []
    for frame in frames(clip, W, H):
        if px is None:
            px, py = locate(frame, base)
        best = None
        scores = []
        for s in SIZES:
            t = tmpls[s]
            th, tw = t.shape
            # template top-left lies near (px - tw/2, py - th/2); search REACH around it
            ox, oy = int(round(px - tw / 2)) - REACH, int(round(py - th / 2)) - REACH
            region = frame[oy:oy + th + 2 * REACH, ox:ox + tw + 2 * REACH]
            m = ncc(region, t)
            v, k = m.flatten().max(0)
            j, i = divmod(k.item(), m.shape[1])
            scores.append(v.item())
            if best is None or v.item() > best[0]:
                mm = m.numpy()
                fx = i + peak(mm[j, :], i)
                fy = j + peak(mm[:, i], j)
                best = (v.item(), s, ox + fx + tw / 2, oy + fy + th / 2)
        k = int(np.argmax(scores))
        size = SIZES[k] + peak(np.array(scores), k) * 0.01
        score, _, x, y = best
        px, py = x, y
        rows.append([round(float(x), 2), round(float(y), 2), round(float(size), 4), round(float(score), 4)])
    json.dump({'centre': [cx, cy], 'frames': rows}, open(out, 'w'))
    a = np.array(rows)
    print(f'{len(rows)} frames  x {a[:,0].min():.1f}..{a[:,0].max():.1f}  y {a[:,1].min():.1f}..{a[:,1].max():.1f}  '
          f'size {a[:,2].min():.3f}..{a[:,2].max():.3f}  score {a[:,3].min():.3f}..{a[:,3].max():.3f}')


if __name__ == '__main__':
    main()
