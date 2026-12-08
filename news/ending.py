"""The orange end: a V wipe comes down over everything, then the end card: chevrons fall and "Please Comment Below".

usage: python3 news/ending.py <start> <end> <width> <height> <out.mkv> [R,G,B]

<start> is when the wipe begins (as soon as the dialogue ends), <end> when the video ends, in seconds. The overlay
is <width> x <height>, transparent until <start>, at 24 fps, written lossless with its alpha. [R,G,B] is the orange
(default the channel's end-card orange). Measured frame by frame from a 1920 x 1080 reference;
sizes and speeds below are in pixels of a 1080-high frame, times in seconds from <start>.

The wipe: an orange V, its point at the top centre moving straight down, its sides at a fixed slant; it covers the
frame in 1.5 s. The card: a white chevron falls from above the frame to rest low in the middle; every few seconds
faint copies fall after it, each vanishing as it reaches the resting one. The text grows from its baseline, past its
size, and settles.
"""
import os, subprocess, sys
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import fonts as tfonts                 # noqa: E402  t-strip's fonts: advance widths, rsvg-convert's fontconfig
tfonts.add(os.path.join(HERE, 'fonts'))  # draws with news/fonts only: the same on any computer

FPS = 24
ORANGE = (252, 158, 50)                # the end card's orange
V_WIPE, SLANT = 1087, 0.578            # the wipe's point moves down; its sides fall this far per pixel across
# the chevron, by its bottom point: its notch is 69 above it, its arms reach 294 across and 169 up
NOTCH, ARM, RISE = 69, 294, 169
SLANT_CHEV = RISE / ARM                # its outer edges: 169 up over 294 across
REST = 922                            # the resting chevron's bottom point
T_FALL, V_FALL = 2.01, 725             # the first chevron's bottom point crosses the top edge; its speed
BURSTS, EVERY, V_GHOST, GHOST = (0, 0.41, 0.83), 3.0, 765, 0.09   # each burst's chevrons, the first stays solid
TEXT, FONT, SIZE, BASE = 'Please Comment Below', 'DejaVu Serif', 67.5, 450
T_TEXT, T_PEAK, PEAK, T_SET = 3.32, 4.28, 1.086, 4.84    # the text grows from nothing to PEAK, then settles to 1
GROW = 3.5                             # how hard the growth eases out


def text_cover(scale, W, h, u):
    """The text's coverage on rows BASE-h..BASE+h/4 of the frame, centred, its baseline fixed, at this scale."""
    if scale <= 0.01:
        return np.zeros((h, W), np.float32)
    top = round(BASE * u) - int(h * 0.8)
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{h}"><text x="{W / 2:.2f}" '
           f'y="{BASE * u - top:.2f}" text-anchor="middle" font-family="{FONT}" font-weight="700" '
           f'font-size="{SIZE * u * scale:.2f}" fill="#fff">{TEXT}</text></svg>')
    png = subprocess.run(['rsvg-convert'], input=svg.encode(), capture_output=True, check=True,
                         env=tfonts.environment()).stdout
    raw = subprocess.run(['ffmpeg', '-v', 'error', '-f', 'png_pipe', '-i', '-', '-f', 'rawvideo', '-pix_fmt', 'rgba', '-'],
                         input=png, capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.uint8).reshape(h, W, 4)[..., 3].astype(np.float32) / 255


def text_scale(o):
    if o < T_TEXT:
        return 0.0
    if o < T_PEAK:
        return PEAK * (1 - (1 - (o - T_TEXT) / (T_PEAK - T_TEXT)) ** GROW)
    u = min(1.0, (o - T_PEAK) / (T_SET - T_PEAK))
    return PEAK + (1 - PEAK) * (0.5 - 0.5 * np.cos(np.pi * u))


def main():
    start, end, W, H, out = float(sys.argv[1]), float(sys.argv[2]), int(sys.argv[3]), int(sys.argv[4]), sys.argv[5]
    orange = np.array([int(v) for v in sys.argv[6].split(',')] if len(sys.argv) > 6 else ORANGE, np.float32) / 255
    u = H / 1080
    xs = (np.arange(W) + 0.5)[None, :] / u - W / 2 / u     # across from the centre, in 1080-frame pixels
    ys = (np.arange(H) + 0.5)[:, None] / u
    across = np.abs(xs)
    th = int(SIZE * u * PEAK * 1.6)                        # rows the text can reach
    t_top = round(BASE * u) - int(th * 0.8)
    still = text_cover(1.0, W, th, u)

    def chevron(bottom):
        """Coverage of a chevron whose bottom point is at this height."""
        lower = bottom - SLANT_CHEV * across               # its outer (lower) edges
        upper = bottom - NOTCH - (RISE - NOTCH) / ARM * across   # its notch (upper) edges
        return np.clip((np.minimum(ys - upper, lower - ys)) * u + 0.5, 0, 1)

    frame = np.zeros((H, W, 4), np.uint8)
    enc = subprocess.Popen(['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'rgba', '-s', f'{W}x{H}',
                            '-r', str(FPS), '-i', '-', '-c:v', 'ffv1', '-pix_fmt', 'bgra', out], stdin=subprocess.PIPE)
    for f in range(int(np.ceil(end * FPS))):
        o = f / FPS - start
        frame[:] = 0
        if o >= 0:
            # the wipe, then the card
            point = V_WIPE * o
            card = np.clip((point - SLANT * across - ys) * u + 0.5, 0, 1)
            rgb = card[..., None] * orange                 # premultiplied
            alpha = card.copy()
            # chevrons: the first stays; the others are faint and vanish at the resting one
            white = np.zeros((H, W), np.float32)
            n = 0
            while T_FALL + n * EVERY <= o:
                for k, lag in enumerate(BURSTS):
                    t0 = T_FALL + n * EVERY + lag
                    if o < t0:
                        continue
                    first = n == 0 and k == 0
                    bottom = min(REST, V_FALL * (o - t0)) if first else V_GHOST * (o - t0)
                    if not first and bottom >= REST:
                        continue
                    white = np.maximum(white, chevron(bottom) * (1.0 if first else GHOST))
                n += 1
            s = text_scale(o)
            if s > 0:
                cover = still if abs(s - 1) < 1e-6 else text_cover(s, W, th, u)
                white[t_top:t_top + th] = np.maximum(white[t_top:t_top + th], cover)
            white *= card
            rgb = rgb * (1 - white[..., None]) + white[..., None]
            straight = np.where(alpha[..., None] > 0, rgb / np.maximum(alpha[..., None], 1e-6), 0)
            frame[..., :3] = (np.clip(straight, 0, 1) * 255 + 0.5).astype(np.uint8)
            frame[..., 3] = (np.clip(alpha, 0, 1) * 255 + 0.5).astype(np.uint8)
        enc.stdin.write(frame.tobytes())
    enc.stdin.close()
    enc.wait()
    print(f'wipe {start:.2f}-{start + 1.5:.2f} s; first chevron at rest {start + T_FALL + REST / V_FALL:.2f} s; '
          f'text settled {start + T_SET:.2f} s; end {end:.2f} s')


main()
