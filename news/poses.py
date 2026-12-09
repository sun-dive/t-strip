"""Which frames of each presenter clip have her eyes closed, and which have a hand out, for choosing a thumbnail.

usage: python3 news/poses.py <avatar.json> <clip> <clip-track> [<clip> <clip-track> ...]

Writes into avatar.json, under "clips", for each clip by its file name: "blinks", the spans of frames (first and last,
counted from 0) in which her eyes are closed or closing, and "hand", the spans in which a hand is out from her side.

Her eyes: the dark share (pupils, irises, lashes) of avatar.json's "eyes" box, moved and scaled with her face as
track.py followed it, against the clip's median (her eyes are open most of the time). Under 0.8 of it is a blink,
widened by two frames at each end, where the lids are half down. Her hand: the pixels of her (not the green) outside
her outline in the clip's first frame, widened 24 px; each clip starts in her resting pose, so more than 0.07% of
the frame there is a hand out.
"""
import json, os, sys
import numpy as np
import torch
import torch.nn.functional as F

from mouth import frames

DARK = 80                              # luma below this, in the eye box: pupil, iris, lash
BLINK = 0.8                            # an eye box this much less dark than usual is a blink
WIDEN = 2                              # frames added at each end of a blink: lids half down
OUTLINE = 24                           # px her resting outline is widened by
HAND = 0.0007                          # of the frame outside that outline: a hand out


def spans(flags, widen=0):
    """[first, last] of each run of True, each widened by widen frames at both ends (within the clip), runs that then
    touch joined."""
    out = []
    for i in np.flatnonzero(flags).tolist():
        a, b = max(0, i - widen), min(len(flags) - 1, i + widen)
        if out and a <= out[-1][1] + 1:
            out[-1][1] = max(out[-1][1], b)
        else:
            out.append([a, b])
    return out


def poses(clip, track, size, eyes):
    trk = json.load(open(track))
    cx0, cy0 = trk['centre']
    dark, out, rest = [], [], None
    for i, f in enumerate(frames(clip, size)):
        cx, cy, scale, _ = trk['frames'][i]              # a reference point p lies at (cx, cy) + scale * (p - centre)
        x0, x1 = (round(cx + (x - cx0) * scale) for x in (eyes[0], eyes[2]))
        y0, y1 = (round(cy + (y - cy0) * scale) for y in (eyes[1], eyes[3]))
        dark.append(float(((f[y0:y1, x0:x1] @ np.array([0.299, 0.587, 0.114])) < DARK).mean()))
        g = f.astype(np.int16)
        her = torch.from_numpy((g[..., 1] - np.maximum(g[..., 0], g[..., 2])) < 60)
        if rest is None:
            rest = F.max_pool2d(her[None, None].float(), 2 * OUTLINE + 1, 1, OUTLINE)[0, 0] > 0
        out.append(float((her & ~rest).float().mean()))
    dark = np.array(dark)
    return {'blinks': spans(dark < BLINK * np.median(dark), WIDEN), 'hand': spans(np.array(out) > HAND)}


def dump(avatar):
    """avatar.json as it is kept: one line to each setting, and to each entry of a table."""
    lines = []
    for k, v in avatar.items():
        if isinstance(v, dict):
            rows = ',\n'.join(f'  {json.dumps(a)}: {json.dumps(b)}' for a, b in v.items())
            lines.append(f' {json.dumps(k)}: {{\n{rows}\n }}')
        else:
            lines.append(f' {json.dumps(k)}: {json.dumps(v)}')
    return '{\n' + ',\n'.join(lines) + '\n}\n'


def main():
    avatar_file, pairs = sys.argv[1], sys.argv[2:]
    avatar = json.load(open(avatar_file))
    clips = avatar.setdefault('clips', {})
    for clip, track in zip(pairs[::2], pairs[1::2]):
        clips[os.path.basename(clip)] = p = poses(clip, track, avatar['size'], avatar['eyes'])
        print(f"{os.path.basename(clip)}: blinks {p['blinks']}, hand out {p['hand']}")
    text = dump(avatar)
    open(avatar_file, 'w').write(text)


if __name__ == '__main__':
    main()
