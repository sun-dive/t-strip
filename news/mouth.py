"""Lay spoken mouth shapes onto a presenter clip, timed to the speech.

usage: python3 news/mouth.py <clip.mp4> <clip-track.json> <avatar.json> <speech.json> <start> <plays> <out.mkv>

<avatar.json> describes the presenter: {"size": [W, H], her clips' size; "face": [x0, y0, x1, y1], the upper face's
box that track.py follows; "mouth": [cx, cy, rx, ry, soft], the lower-face ellipse the shapes are blended through,
and its soft edge, in the reference frame's pixels; "shapes": {"closed": ["shapes.mp4", "shapes-track.json", 44],
...}: each mouth shape a frame of a shapes clip, with that clip's track (paths beside avatar.json)}. <speech.json> is
speak.py's output; <start> is when the speech begins in the output, in seconds; <plays> is how many times the clip is
played in a row. Writes a lossless clip, still on its green.

Each frame shows the mouth shape of the sound being spoken 1 frame later (lips lead the sound), or the clip's own
mouth when nothing is spoken. A shape is moved and sized so its upper face matches this frame's (both tracked by
track.py), and blended in over the lower face, cheeks included, through the soft-edged ellipse.

Also a module: Mouth(avatar.json, sounds, centre).lay(frame, track, t) does the same to one frame.
"""
import json, os, subprocess, sys
import numpy as np
import torch
import torch.nn.functional as F

FPS = 24
LEAD = 1 / FPS
SOUND = {}
for shape, sounds in {
    'closed': 'mbp',
    'teeth': 'tdnszkgŋhɹʔ',
    'f': 'fv',
    'th': 'θðl',
    'sh': 'ʃʒʧʤ',
    'ee': 'iɪj',
    'eh': 'ɛeA',
    'uh': 'əɐɜᵊʌ',
    'ah': 'aæɑIW',
    'oh': 'ɔQOoɒ',
    'oo': 'uʊ',
    'w': 'w',
}.items():
    for s in sounds:
        SOUND[s] = shape
PAUSE = ',.!?;:—…'
MARK_NEXT, MARK_PREV = 'ˈˌ', 'ː'


def frames(path, size, pick=None):
    """All frames of path, or only the frames numbered in pick (returned as {number: frame})."""
    W, H = size
    sel = ['-vf', "select='" + '+'.join(f'eq(n,{k})' for k in sorted(pick)) + "'", '-fps_mode', 'vfr'] if pick else []
    p = subprocess.Popen(['ffmpeg', '-v', 'error', '-i', path, *sel, '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'],
                         stdout=subprocess.PIPE)
    out = []
    while (buf := p.stdout.read(W * H * 3)) and len(buf) == W * H * 3:
        out.append(np.frombuffer(buf, np.uint8).reshape(H, W, 3))
    p.wait()
    return dict(zip(sorted(pick), out)) if pick else out


def timeline(sounds):
    """[(start, end, shape or None)], marks folded into their neighbours, word gaps kept as the last shape."""
    spans, carry = [], 0.0
    for p, at, n in sounds:
        if p in MARK_NEXT:
            carry += n
            continue
        if p in MARK_PREV and spans:
            s, e, sh = spans[-1]
            spans[-1] = (s, e + n, sh)
            continue
        start, end = at - carry, at + n
        carry = 0.0
        if p == ' ':
            shape = spans[-1][2] if spans else None
        elif p in PAUSE:
            shape = None if n >= 0.1 else (spans[-1][2] if spans else None)
        else:
            shape = SOUND.get(p, 'uh')
        spans.append((start, end, shape))
    return spans


def shape_at(spans, t):
    for s, e, sh in spans:
        if s <= t < e:
            return sh
    return None


class Mouth:
    """The mouth shapes of one speech, laid on frames whose faces are tracked against the same reference."""

    def __init__(self, avatar_file, sounds, centre):
        av = json.load(open(avatar_file))
        self.size = self.W, self.H = av['size']
        self.cx, self.cy, self.rx, self.ry, self.soft = av['mouth']
        self.spans = timeline(sounds)
        self.C = np.array(centre)
        here = os.path.dirname(os.path.abspath(avatar_file))
        table = av['shapes']
        self.shapes = {}
        for path in {v[0] for v in table.values()}:
            picks = {name: v for name, v in table.items() if v[0] == path}
            got = frames(os.path.join(here, path), self.size, {v[2] for v in picks.values()})
            for name, (_, trk, k) in picks.items():
                self.shapes[name] = (got[k], json.load(open(os.path.join(here, trk)))['frames'][k])

    def box_for(self, trk):
        """The box holding the mouth's ellipse, soft edge and all, on this frame's tracked face (within the frame):
        it goes where her face is, so a clip with her further to one side gets her whole mouth."""
        dx, dy, ds = trk[:3]
        mx, my = dx + ds * (self.cx - self.C[0]), dy + ds * (self.cy - self.C[1])
        ex, ey = self.rx * (1 + self.soft / self.ry) * ds + 2, (self.ry + self.soft) * ds + 2
        return (max(0, int(mx - ex)), max(0, int(my - ey)),
                min(self.W, int(np.ceil(mx + ex))), min(self.H, int(np.ceil(my + ey))))

    def warp(self, src, src_trk, dst_trk, QX, QY):
        """src frame resampled so its tracked face lands on the dst frame's tracked face, at the pixels QX, QY."""
        C = self.C
        sx, sy, ss = src_trk[:3]
        dx, dy, ds = dst_trk[:3]
        # dst pixel q -> reference p = C + (q - D)/ds -> src pixel = S + ss*(p - C)
        px, py = C[0] + (QX - dx) / ds, C[1] + (QY - dy) / ds
        ux, uy = sx + ss * (px - C[0]), sy + ss * (py - C[1])
        grid = torch.from_numpy(np.stack([ux / (self.W - 1) * 2 - 1, uy / (self.H - 1) * 2 - 1], -1)).float()[None]
        img = torch.from_numpy(src.astype(np.float32)).permute(2, 0, 1)[None]
        return F.grid_sample(img, grid, mode='bicubic', padding_mode='border',
                             align_corners=True)[0].permute(1, 2, 0).numpy()

    def mask_for(self, dst_trk, QX, QY):
        """The ellipse, defined on the reference face, placed on this frame's tracked face, at the pixels QX, QY."""
        C = self.C
        dx, dy, ds = dst_trk[:3]
        px, py = C[0] + (QX - dx) / ds, C[1] + (QY - dy) / ds
        dd = np.sqrt(((px - self.cx) / self.rx) ** 2 + ((py - self.cy) / self.ry) ** 2)
        return np.clip((1 + self.soft / self.ry - dd) / (self.soft / self.ry), 0, 1)[..., None]

    def lay(self, frame, trk, t):
        """frame with the mouth of speech time t (seconds from the speech's start); returns (frame, shape or None)."""
        sh = shape_at(self.spans, t + LEAD)
        if not sh:
            return frame, None
        src, src_trk = self.shapes[sh]
        x0, y0, x1, y1 = self.box_for(trk)
        QY, QX = (a.astype(np.float32) for a in np.mgrid[y0:y1, x0:x1])
        patch = self.warp(src, src_trk, trk, QX, QY)
        m = self.mask_for(trk, QX, QY)
        f = frame.copy()
        region = f[y0:y1, x0:x1].astype(np.float32)
        f[y0:y1, x0:x1] = np.clip(region * (1 - m) + patch * m + 0.5, 0, 255).astype(np.uint8)
        return f, sh


def main():
    clip, clip_track, avatar, speech, start, plays, out = sys.argv[1:8]
    start, plays = float(start), int(plays)
    ct = json.load(open(clip_track))
    mouth = Mouth(avatar, json.load(open(speech))['sounds'], ct['centre'])
    base = frames(clip, mouth.size)
    enc = subprocess.Popen(['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s',
                            f'{mouth.W}x{mouth.H}', '-r', str(FPS), '-i', '-', '-c:v', 'ffv1', out],
                           stdin=subprocess.PIPE)
    shown = []
    for n in range(len(base) * plays):
        i = n % len(base)
        f, sh = mouth.lay(base[i], ct['frames'][i], n / FPS - start)
        shown.append(sh or '-')
        enc.stdin.write(f.tobytes())
    enc.stdin.close()
    enc.wait()
    print(' '.join(shown))


if __name__ == '__main__':
    main()
