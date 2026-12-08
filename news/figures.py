"""The figures bar: the day's prices come out of a slanted gold line, one by one.

usage: python3 news/figures.py <cues.json> <width> <height> <out.mkv>

<cues.json>: {"prices": [["BTC", 6.653e-11], ["BSV", 2.804e-07], ["WAXP", null], ...], "in": 0.5,
"at": [1.5, 4.0, ...], "out": 9.0}: the coin's price counted in each ticker (null: unknown, shown "?"), and in
seconds: "in" starts the bar, "at" starts each value coming out, "out" starts the exit. The overlay is
<width> x <height>, transparent but for the bar and the line, at 24 fps, written lossless with its alpha.

A price is written as she says it (prices.py). The text mirrors at the line, so each ticker stands next to it:
"0.00665 sats BTC" on the left, "BSV 28 sats" on the right.

The bar wipes in from the left while the gold line grows out of the screen's centre. The line is slanted like
"\\" (top to the left). Values alternate sides: the first comes out of the line to its left and glides left, the
line tips over to "/", the second comes out to its right and glides right, the line tips back, the third comes out
to the left and pushes the first further left; and so on. Each value is hidden on the far side of the line until
it comes out. The exit: the left side's text slides back into the line, the line sweeps off to the right wiping
out the right side's text, then the bar leaves to the right.
"""
import json, os, subprocess, sys
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import fonts as tfonts                 # noqa: E402  t-strip's fonts: advance widths, rsvg-convert's fontconfig
tfonts.add(os.path.join(HERE, 'fonts'))  # draws with news/fonts only: the same on any computer
from prices import price               # noqa: E402  how a price is written

FPS = 24
ORANGE = np.array((250, 137, 0)) / 255     # measured from the reference
OPACITY = 0.8                              # the bar's orange; the chart and presenter show through (text and line solid)
GOLD = np.array((208, 171, 80)) / 255      # measured from the reference
BAR = 166 / 1080                           # bar height, as a share of the frame height (reference: 166 px of 1080)
TEXT = 0.66                                # font size, as a share of the bar height
FONT = os.path.join(HERE, 'fonts', 'OpenSans-Light.ttf')
SLANT = 0.573                              # the line's sideways step per pixel down (reference: 126 px over 220)
OVER = 30 / 166                            # how far the line reaches past the bar's top and bottom, of the bar height
LINE = 4 / 1080                            # line width, of the frame height
WIPE = 0.8                                 # seconds for the bar to grow in, and to leave
GROW = 0.5                                 # seconds for the line to grow to full length
FLIP = 0.3                                 # seconds for the line to tip over
SPEED = 0.6                                # a value comes out at about this many frame heights a second
RETRACT = 0.5                              # seconds for the left text to slide back into the line
SWEEP = 0.7                                # seconds for the line to sweep off to the right
GAP = 0.4                                  # a value at rest stands this far from the line, of the font size
def label(ticker, num, unit, side):
    """Mirrored at the line: the ticker stands next to it."""
    words = [num, unit, ticker] if side == 'L' else [ticker, num, unit]
    return ' '.join(w for w in words if w)


def ease(u):
    """0 to 1, smooth at both ends."""
    u = np.clip(u, 0, 1)
    return 0.5 - 0.5 * np.cos(np.pi * u)


def ease_out(u):
    """0 to 1, starting at speed and slowing to rest."""
    return np.sin(np.pi / 2 * np.clip(u, 0, 1))


def text_png(text, size, path):
    """One value in white Open Sans Light on transparent, its left edge at x=0, as RGBA floats."""
    w = int(tfonts.font(FONT).width(text, size)) + 2
    h = int(size * 1.4)
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}">'
           f'<text x="0" y="{size * 1.05:.1f}" font-family="Open Sans" font-weight="300" font-size="{size}" '
           f'fill="#ffffff">{text}</text></svg>')
    subprocess.run(['rsvg-convert', '-o', path], input=svg.encode(), check=True, env=tfonts.environment())
    raw = subprocess.run(['ffmpeg', '-v', 'error', '-i', path, '-f', 'rawvideo', '-pix_fmt', 'rgba', '-'],
                         capture_output=True, check=True).stdout
    os.remove(path)
    return np.frombuffer(raw, np.uint8).reshape(h, w, 4)[..., 3].astype(np.float32) / 255


def place(strip, x, width):
    """The strip's coverage on a row of the screen, its left edge at x (below a pixel: two whole-pixel copies
    blended)."""
    out = np.zeros((strip.shape[0], width), np.float32)
    xi = int(np.floor(x))
    frac = x - xi
    for dx, wgt in ((xi, 1 - frac), (xi + 1, frac)):
        a0, a1 = max(0, dx), min(width, dx + strip.shape[1])
        if a1 > a0 and wgt > 0:
            out[:, a0:a1] += strip[:, a0 - dx:a1 - dx] * wgt
    return out


def main():
    cues, W, H, out = json.load(open(sys.argv[1])), int(sys.argv[2]), int(sys.argv[3]), sys.argv[4]
    at, t_in, t_out = cues['at'], cues['in'], cues['out']
    bar_h = round(H * BAR) if W > H else round(1080 * BAR * W / 1080)
    size = round(bar_h * TEXT)
    values = [label(tk, *price(tk, v), 'L' if i % 2 == 0 else 'R')
              for i, (tk, v) in enumerate(cues['prices'])]
    # a value must fit between the line and the frame's edge: in a narrow frame the text is made smaller
    face = tfonts.font(FONT)
    room = W / 2 - size * GAP - W * 0.03
    widest = max(face.width(v, size) for v in values)
    if widest > room:
        size = int(size * room / widest)
    top = (H - bar_h) // 2
    cy, cx = top + bar_h / 2, W / 2
    reach = bar_h / 2 + bar_h * OVER                       # the line's half length, up and down
    lw = max(1.5, H * LINE)
    gap = size * GAP
    hidden = SLANT * size * 0.5                            # a value starts this far behind the line's centre
    sep = gap + hidden                                     # space between two values on the same side

    # each side's text as one strip, values in the order they come out (left: newest on the right;
    # right: newest on the left), and how far each value moves when it comes out
    sides = {'L': [], 'R': []}
    for i, (v, t) in enumerate(zip(values, at)):
        side = 'L' if i % 2 == 0 else 'R'
        a = text_png(v, size, out + '.text.png')
        first = not sides[side]
        move = (hidden + gap if first else sep) + a.shape[1]
        sides[side].append((a, t, move, max(0.5, move / (SPEED * H))))
    strips = {}
    for side, items in sides.items():
        if not items:
            continue
        parts = [a for a, *_ in items] if side == 'L' else [a for a, *_ in reversed(items)]
        h = parts[0].shape[0]
        pad = np.zeros((h, int(round(sep))), np.float32)
        joined = [parts[0]]
        for p in parts[1:]:
            joined += [pad, p]
        strips[side] = np.concatenate(joined, axis=1)

    def shown(side, t):
        """How far a side's strip has come out of the line at time t."""
        e = sum(move * ease_out((t - t0) / d) for _, t0, move, d in sides[side])
        if side == 'L' and t > t_out:
            e *= 1 - ease((t - t_out) / RETRACT)
        return e

    sweep0 = t_out + (RETRACT if sides['L'] else 0)
    bar_out = sweep0 + SWEEP
    end = bar_out + WIPE
    tilt_at = [(t, 1 if i % 2 == 0 else -1) for i, t in enumerate(at)]   # "\" is +1, "/" is -1

    def tilt(t):
        k = 1.0
        for t0, k1 in tilt_at[1:]:
            u = ease((t - (t0 - FLIP)) / FLIP)
            k = k + (k1 - k) * u
        return k

    y0, y1 = int(np.floor(cy - reach - lw)), int(np.ceil(cy + reach + lw))
    ys = (np.arange(y0, y1) + 0.5)[:, None]
    xs = (np.arange(W) + 0.5)[None, :]
    sh = strips[next(iter(strips))].shape[0]
    ty = top + (bar_h - sh) // 2 + round(size * 0.06)       # the text strip's top row
    frame = np.zeros((H, W, 4), np.uint8)
    enc = subprocess.Popen(['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'rgba', '-s', f'{W}x{H}',
                            '-r', str(FPS), '-i', '-', '-c:v', 'ffv1', '-pix_fmt', 'bgra', out], stdin=subprocess.PIPE)
    for f in range(int(np.ceil(end * FPS)) + 1):
        t = f / FPS
        rgb = np.zeros((y1 - y0, W, 3), np.float32)        # premultiplied
        alpha = np.zeros((y1 - y0, W, 1), np.float32)
        shape = np.zeros((y1 - y0, W), np.float32)         # where the bar is, whatever its opacity
        # the bar: grows from the left edge, then leaves to the right
        left = 0.0 if t < bar_out else min(1.0, (t - bar_out) / WIPE) * W
        right = min(1.0, max(0.0, (t - t_in) / WIPE)) * W
        b0, b1 = top - y0, top - y0 + bar_h
        if right > left:
            bar = np.clip(np.minimum(xs - left, right - xs) + 0.5, 0, 1)      # 1 x W
            shape[b0:b1] = bar
            rgb[b0:b1] = bar[..., None] * OPACITY * ORANGE
            alpha[b0:b1, :, 0] = bar * OPACITY
        # the line: where it stands, its tilt and its length now
        k = tilt(t) * SLANT
        lx = cx + (0 if t < sweep0 else ease((t - sweep0) / SWEEP) * (W / 2 + reach * SLANT + lw)) + k * (ys - cy)
        half = reach * ease((t - t_in) / GROW)
        # the text: on the bar only, each side only on its own side of the line
        for side, strip in strips.items():
            e = shown(side, t)
            if e <= 0:
                continue
            x = (cx + hidden - e) if side == 'L' else (cx - hidden + e - strip.shape[1])
            cov = place(strip, x, W)
            r0 = ty - y0
            edge = (lx[r0:r0 + sh] - lw / 2 - 1 - xs) if side == 'L' else (xs - lx[r0:r0 + sh] - lw / 2 - 1)
            cov = (cov * np.clip(edge + 0.5, 0, 1) * shape[r0:r0 + sh])[..., None]
            rgb[r0:r0 + sh] = rgb[r0:r0 + sh] * (1 - cov) + cov
            alpha[r0:r0 + sh] = alpha[r0:r0 + sh] * (1 - cov) + cov
        # the line on top, reaching past the bar
        if half > 0:
            dist = np.abs(xs - lx) / np.sqrt(1 + k * k)
            c = np.clip(lw / 2 + 0.5 - dist, 0, 1) * np.clip(half - np.abs(ys - cy) + 0.5, 0, 1)
            c = c[..., None]
            rgb = rgb * (1 - c) + GOLD * c
            alpha = alpha * (1 - c) + c
        straight = np.where(alpha > 0, rgb / np.maximum(alpha, 1e-6), 0)
        frame[y0:y1, :, :3] = (np.clip(straight, 0, 1) * 255 + 0.5).astype(np.uint8)
        frame[y0:y1, :, 3] = (np.clip(alpha[..., 0], 0, 1) * 255 + 0.5).astype(np.uint8)
        enc.stdin.write(frame.tobytes())
    enc.stdin.close()
    enc.wait()
    print(' | '.join(values))
    print(f'bar in {t_in:.2f} s; values at {", ".join(f"{t:.2f}" for t in at)} s; exit {t_out:.2f} s; '
          f'line sweeps {sweep0:.2f}-{bar_out:.2f} s; bar out {bar_out:.2f}-{end:.2f} s; text {size} px')


main()
