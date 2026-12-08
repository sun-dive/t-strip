"""Coins spinning, on moves measured from a reference clip, equally spaced
across the frame, left to right in the order given.
Each coin is drawn two-sided, with a rim that follows its outline, so it never vanishes edge-on and its back is not
mirrored.
usage: python3 -I news/spin.py <coin> [<coin> ...] <out.mkv> [--strength k1,k2,...] [--size WxH]
           [--lead S] [--hold S] [--tail S]
A coin is an .svg or any image ffmpeg reads; it is fitted to a square. --strength scales each coin's colour
away from grey (1 = as drawn). --size is the frame (default 1920x1080); the coins' height in it scales with its
height, their size with its height or, in a frame narrower than 16:9, its width. The coins
unroll for 2.35 s after --lead seconds of nothing, stay --hold seconds, fold away for 2.35 s, and --tail seconds of
nothing end the clip (defaults 1.35, 10.85 and 1.1: 18 s in all). The video is transparent but for the
coins, at 24 fps, written lossless with its alpha: no backing colour ever touches a coin's edge, so none can show
through when it is laid over a scene."""
import math, subprocess, sys
import numpy as np

FPS = 24
D0 = 384                     # coin diameter in px, in a 1080-high frame
SS = 2                       # drawn at twice the size, then averaged down
RIM = 0.075                  # rim thickness, as a share of the diameter
CY0 = 835                    # coin centres' height, in a 1080-high frame
SPIN = math.radians(60)      # per second: a quarter turn every 1.5 s
ROLL = 2.35                  # seconds to unroll downward from its top edge (fading in), and to fold onto its bottom
FACE_ON = 1.65               # first moment face-on, in seconds after it starts unrolling


def load(path, size):
    if path.endswith('.svg'):
        data = subprocess.run(['rsvg-convert', '-w', str(size), '-h', str(size), path],
                              capture_output=True, check=True).stdout
        src = ['-f', 'png_pipe', '-i', '-']
    else:
        data, src = None, ['-i', path]
    raw = subprocess.run(['ffmpeg', '-v', 'error', *src, '-vf', f'scale={size}:{size}:flags=lanczos',
                          '-f', 'rawvideo', '-pix_fmt', 'rgba', '-'], input=data, capture_output=True,
                         check=True).stdout
    return np.frombuffer(raw, np.uint8).reshape(size, size, 4).astype(np.float32) / 255


def strengthen(face, k):
    grey = (face[..., :3] @ np.array([0.2126, 0.7152, 0.0722], np.float32))[..., None]
    face[..., :3] = np.clip(grey + (face[..., :3] - grey) * k, 0, 1)
    return face


def rim_colour(face):
    n = face.shape[0]
    y, x = np.mgrid[0:n, 0:n]
    r = np.hypot(x - n / 2 + 0.5, y - n / 2 + 0.5) / (n / 2)
    ring = (r > 0.93) & (r < 0.99) & (face[..., 3] > 0.9)
    return face[ring][:, :3].mean(0) * 0.72


def outline(face):
    """Each row's left and right edge of the coin, in px from the centre; rows the coin misses are marked off."""
    n = face.shape[0]
    solid = face[..., 3] > 0.5
    on = solid.any(1)
    first = solid.argmax(1)
    last = n - 1 - solid[:, ::-1].argmax(1)
    return first - n / 2, last + 1 - n / 2, on


def sample(img, u, v):
    n = img.shape[0]
    u = np.clip(u, 0, n - 1.001)
    v = np.clip(v, 0, n - 1.001)
    u0, v0 = u.astype(np.int32), v.astype(np.int32)
    fu, fv = (u - u0)[:, None], (v - v0)[:, None]
    return (img[v0, u0] * (1 - fu) * (1 - fv) + img[v0, u0 + 1] * fu * (1 - fv)
            + img[v0 + 1, u0] * (1 - fu) * fv + img[v0 + 1, u0 + 1] * fu * fv)


def draw_coin(face, rim, edges, theta):
    """The coin turned by theta about its upright axis, as premultiplied RGBA at final size, square, coin centred."""
    d = D * SS
    c, s = math.cos(theta), math.sin(theta)
    h = RIM * d / 2 * s                          # front face centre; the back face is at -h
    pad = int(RIM * d) + 2 * SS
    size = d + 2 * pad
    Y, X = np.mgrid[0:size, 0:size].astype(np.float32)
    X -= size / 2 - 0.5
    Y -= size / 2 - 0.5
    left, right, on = edges
    row = np.clip(np.round(Y[:, 0] + d / 2 - 0.5).astype(np.int32), 0, d - 1)
    inside = ((np.abs(Y[:, 0]) < d / 2) & on[row])[:, None]
    lo, hi = left[row][:, None] * abs(c), right[row][:, None] * abs(c)
    out = np.zeros((size, size, 4), np.float32)
    # the rim: every slice of the coin between its two faces, i.e. its outline swept from -h to +h
    rim_mask = inside & (X >= lo - abs(h)) & (X <= hi + abs(h))
    light = 0.65 + 0.35 * (1 - (2 * Y / d) ** 2)  # brighter across the middle of the edge
    out[rim_mask, :3] = rim * light[rim_mask][:, None]
    out[rim_mask, 3] = 1
    if abs(c) * d / 2 > 0.5:
        fc = h if c >= 0 else -h                 # the face turned toward the viewer
        fm = inside & (X >= fc + lo) & (X <= fc + hi)
        u = (X[fm] - fc) / abs(c) + d / 2 - 0.5
        v = Y[fm] + d / 2 - 0.5
        px = sample(face, u, v)
        px[:, :3] *= 0.8 + 0.2 * abs(c)          # a little darker as it turns away
        al = px[:, 3:4]
        out[fm, :3] = px[:, :3] * al + out[fm, :3] * (1 - al)
        out[fm, 3] = np.maximum(out[fm, 3], px[:, 3])
    n = size // SS
    return out[:n * SS, :n * SS].reshape(n, SS, n, SS, 4).mean((1, 3)), pad // SS


def ramp(t, t0, t1):
    return min(1.0, max(0.0, (t - t0) / (t1 - t0)))


def main():
    global D
    args = sys.argv[1:]
    strength, W, H = None, 1920, 1080
    if '--strength' in args:
        i = args.index('--strength')
        strength = [float(k) for k in args[i + 1].split(',')]
        del args[i:i + 2]
    if '--size' in args:
        i = args.index('--size')
        W, H = (int(v) for v in args[i + 1].split('x'))
        del args[i:i + 2]
    lead, hold, tail = 1.35, 10.85, 1.1
    for name in ('--lead', '--hold', '--tail'):
        if name in args:
            i = args.index(name)
            v = float(args[i + 1])
            lead, hold, tail = (v if name == '--lead' else lead, v if name == '--hold' else hold,
                                v if name == '--tail' else tail)
            del args[i:i + 2]
    IN = (lead, lead + ROLL)                 # unrolls downward from its top edge, fading in
    OUT = (IN[1] + hold, IN[1] + hold + ROLL)  # folds onto its bottom edge, fading out
    SECS = OUT[1] + tail
    D, CY = round(D0 * min(H / 1080, W / 1920)), round(CY0 * H / 1080)   # a narrow frame takes smaller coins
    *coins, out = args
    strength = strength or [1.0] * len(coins)
    faces = [strengthen(load(p, D * SS), k) for p, k in zip(coins, strength)]
    rims = [rim_colour(f) for f in faces]
    edges = [outline(f) for f in faces]
    centres = [round(W * (i + 1) / (len(coins) + 1)) for i in range(len(coins))]
    enc = subprocess.Popen(['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'rgba', '-s', f'{W}x{H}',
                            '-r', str(FPS), '-i', '-', '-c:v', 'ffv1', '-pix_fmt', 'bgra', out],
                           stdin=subprocess.PIPE)
    for n in range(round(FPS * SECS)):
        t = n / FPS
        frame = np.zeros((H, W, 4), np.float32)             # premultiplied
        entering = t < OUT[0]
        sy = ramp(t, *IN) if entering else 1 - ramp(t, *OUT)
        if sy > 0:
            theta = (t - IN[0] - FACE_ON) * SPIN
            for face, rim, edge, cx in zip(faces, rims, edges, centres):
                img, pad = draw_coin(face, rim, edge, theta)
                size = img.shape[0]
                hs = max(1, round(size * sy))
                rows = np.clip(((np.arange(hs) + 0.5) / sy - 0.5).astype(np.int32), 0, size - 1)
                img = img[rows]
                # entry keeps the coin's top edge in place; exit keeps its bottom edge
                edge_row = pad if entering else pad + D
                top = round(CY - D / 2 + (0 if entering else D) - edge_row * sy)
                x0 = cx - size // 2
                y0, y1 = max(top, 0), min(top + hs, H)
                if y1 <= y0:
                    continue
                part = img[y0 - top:y1 - top] * sy       # fades with the unroll
                region = frame[y0:y1, x0:x0 + size]
                region[:] = part + region * (1 - part[..., 3:4])
        a = frame[..., 3:4]
        frame[..., :3] = np.where(a > 0, frame[..., :3] / np.maximum(a, 1e-6), 0)
        enc.stdin.write((np.clip(frame, 0, 1) * 255 + 0.5).astype(np.uint8).tobytes())
    enc.stdin.close()
    enc.wait()


if __name__ == '__main__':
    main()
