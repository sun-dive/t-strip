"""The lower third: "<coin> BREAKING NEWS" on a plate, a second line on a rust bar beneath it.

usage: python3 news/lowerthird.py "<coin name>" "<line 2>" <in> <out> <width> <height> <out.mkv>

<in> starts it coming in, <out> starts it going, in seconds. The overlay is <width> x <height>, transparent but for
the lower third, at 24 fps, written lossless with its alpha. Measured frame by frame from 1920 x 1080
references; sizes below are in pixels of a
1080-high frame, scaled to <height>.

The plate is as wide as line 1 needs; line 2 is centred beneath it. In a frame too narrow for it (a square), all of
it is drawn smaller, to fit between margins. Every move takes the same time whatever the
plate's width, so its speed is given in plate widths a second (a plate 16% wider keeps the same times).

In: a rust box grows from the left with line 1 in white. A transparent slot then runs through it left to right, a
second rust box close behind the slot, and the white plate behind that, slower, turning the text black. The rust bar
grows beneath, uncovering line 2, while a thin white glint runs left to right above the plate. Out: the bar shrinks
back to the left while the glint runs back right to left; the plate's in-sweep runs backwards; the rust box shrinks
back to the left.
"""
import os, subprocess, sys
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import fonts as tfonts                 # noqa: E402  t-strip's fonts: advance widths, rsvg-convert's fontconfig
tfonts.add(os.path.join(HERE, 'fonts'))  # draws with news/fonts: the same on any computer
tfonts.also('Noto Sans CJK SC')        # and a character those lack (a coin's Chinese name) with the computer's own

FPS = 24
RUST = np.array((189, 78, 17)) / 255
WHITE = np.array((1.0, 1.0, 1.0))
LIGHT = os.path.join(HERE, 'fonts', 'OpenSans-Light.ttf')
BOLD = os.path.join(HERE, 'fonts', 'OpenSans-Bold.ttf')
X0 = 150                               # the plate's and bar's left edge
PLATE = (667, 788)                     # plate rows, top and bottom edges
BAR = (794, 856)                       # the rust bar's rows
SIZE1, X_NAME, AFTER_NAME, BASE1 = 105, 187, 12.5, 768    # line 1: Light name, then "BREAKING NEWS" in Bold
RIGHT = 27.21                          # the plate's right edge, past the end of "BREAKING NEWS"
SIZE2, BASE2 = 52, 844                 # line 2: Light, centred
GLINT, GLINT_LEN = (659, 660), 146     # the glint's rows and length
SLOT = 122                             # the transparent slot's width
MARGIN = 0.04                          # in a frame too narrow for the plate, the space left at each side, of its width
# in, seconds from <in>; speeds in plate widths a second
BOX = 1.0517                           # the rust box grows
T_SLOT, V_SLOT = 1.073, 1.0652         # the first box's left edge starts moving right; the slot is just left of it
T_WHITE, V_WHITE = 1.079, 0.7726       # the white plate's edge (never past the slot)
T_BAR, V_BAR = 2.258, 0.5040           # the rust bar grows
T_GLINT_IN, V_GLINT_IN = 2.44, 0.6190  # the glint runs left to right, its left end starting 26 px in
UP = T_BAR + 1 / V_BAR                 # all of it is up: line 2 uncovered
# out, seconds from <out>
V_BAR_OUT = 0.6024                     # the bar shrinks
T_GLINT, V_GLINT = 0.244, 0.6563       # the glint runs right to left, its left end starting 7 px past the plate
T_BACK = 2.005                         # the plate's in-sweep runs backwards
V_BOX_OUT = 1.0638                     # then the rust box shrinks
T_WHITE_DONE = T_WHITE + 1 / V_WHITE   # the white plate is complete
SWEEP = T_WHITE_DONE - T_SLOT          # how long the plate's sweep takes


def strip(spans, base, rows, W, u, shift=0.0):
    """Coverage of a line of text on a band of rows: spans are (text, weight, size, x) in 1080-frame pixels, placed
    at x * u + shift."""
    top = round(rows[0] * u)
    h = round(rows[1] * u) - top
    body = ''.join(f'<text x="{x * u + shift:.2f}" y="{base * u - top:.2f}" font-family="Open Sans" font-weight="{wt}" '
                   f'font-size="{size * u:.2f}" fill="#fff" xml:space="preserve">{t}</text>' for t, wt, size, x in spans)
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{h}">{body}</svg>'
    png = subprocess.run(['rsvg-convert'], input=svg.encode(), capture_output=True, check=True,
                         env=tfonts.environment()).stdout
    raw = subprocess.run(['ffmpeg', '-v', 'error', '-f', 'png_pipe', '-i', '-', '-f', 'rawvideo', '-pix_fmt', 'rgba', '-'],
                         input=png, capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.uint8).reshape(h, W, 4)[..., 3].astype(np.float32) / 255


def main():
    name, line2, t_in, t_out = sys.argv[1], sys.argv[2], float(sys.argv[3]), float(sys.argv[4])
    W, H, out = int(sys.argv[5]), int(sys.argv[6]), sys.argv[7]
    u = H / 1080
    light, bold = tfonts.font(LIGHT), tfonts.font(BOLD)
    x_bold = X_NAME + light.width(name, SIZE1) + AFTER_NAME
    X1 = x_bold + bold.width('BREAKING NEWS', SIZE1) + RIGHT
    P = X1 - X0
    shift, margin = 0.0, W * MARGIN
    if P * u > W - 2 * margin:                             # a narrow frame: all of it smaller, to fit
        u = (W - 2 * margin) / P
        shift = margin - X0 * u
    text1 = strip([(name, 300, SIZE1, X_NAME), ('BREAKING NEWS', 700, SIZE1, x_bold)], BASE1, PLATE, W, u, shift)
    text2 = strip([(line2, 300, SIZE2, (X0 + X1) / 2 - light.width(line2, SIZE2) / 2)], BASE2, BAR, W, u, shift)

    def plate(s, right):
        """The plate's (white, rust) intervals at sweep time s, seconds from <in>."""
        if s < T_SLOT:
            return [], [(X0, right)]
        first = X0 + V_SLOT * P * (s - T_SLOT)             # the first rust box's left edge
        slot = first - SLOT                                # the second rust box's right edge
        white = min(max(min(X0 + V_WHITE * P * (s - T_WHITE), slot), X0), X1)
        return [(X0, white)], [(white, min(slot, X1)), (max(first, X0), right)]

    y0, y1 = round(GLINT[0] * u), round(BAR[1] * u)
    xs = (np.arange(W) + 0.5 - shift)[None, :] / u         # column centres, in 1080-frame x
    ys = (np.arange(y0, y1) + 0.5)[:, None] / u

    def inside(a, b):
        return np.clip((np.minimum(xs - a, b - xs) + 0.5 / u) * u, 0, 1)

    def rows(a, b):
        return np.clip((np.minimum(ys - a, b - ys) + 0.5 / u) * u, 0, 1)

    p_rows, b_rows, g_rows = rows(*PLATE), rows(*BAR), rows(*GLINT)
    p0 = round(PLATE[0] * u) - y0
    b0 = round(BAR[0] * u) - y0
    p1, b1 = p0 + text1.shape[0], b0 + text2.shape[0]
    end = t_out + T_BACK + SWEEP + 1 / V_BOX_OUT
    none = np.zeros_like(xs)
    frame = np.zeros((H, W, 4), np.uint8)
    enc = subprocess.Popen(['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'rgba', '-s', f'{W}x{H}',
                            '-r', str(FPS), '-i', '-', '-c:v', 'ffv1', '-pix_fmt', 'bgra', out], stdin=subprocess.PIPE)
    for f in range(int(np.ceil(end * FPS)) + 1):
        t = f / FPS
        # where each piece is now
        if t < t_out:
            s = t - t_in
            whites, rusts = plate(s, X0 + P * min(1, s / BOX)) if s > 0 else ([], [])
            bar = X0 + V_BAR * P * (s - T_BAR)
            tail = X0 + 26 + V_GLINT_IN * P * (s - T_GLINT_IN)
            glint = (tail, min(X1 + 7, tail + GLINT_LEN)) if s > T_GLINT_IN and tail < X1 + 7 else None
        else:
            o = t - t_out
            if o < T_BACK:
                whites, rusts = [(X0, X1)], []
            elif o < T_BACK + SWEEP:
                whites, rusts = plate(T_WHITE_DONE - (o - T_BACK), X1)
            else:
                whites, rusts = [], [(X0, X1 - V_BOX_OUT * P * (o - T_BACK - SWEEP))]
            bar = X1 - V_BAR_OUT * P * o
            head = X1 + 7 - V_GLINT * P * (o - T_GLINT)
            glint = (head, min(X1 + 7, head + GLINT_LEN)) if o > T_GLINT and head >= X0 else None
        white_c = sum((inside(a, b) for a, b in whites if b > a), none)
        rust_c = sum((inside(a, b) for a, b in rusts if b > a), none)
        bar_c = inside(X0, min(X1, bar)) if bar > X0 else none
        # the plate, its text white on rust and black on white; the bar, its text white
        cover = white_c + rust_c
        rgb = (p_rows * white_c)[..., None] * WHITE + (p_rows * rust_c)[..., None] * RUST
        alpha = (p_rows * cover)[..., None]
        t1 = text1[..., None] * cover[0, :, None]
        rgb[p0:p1] = rgb[p0:p1] * (1 - t1) + text1[..., None] * rust_c[0, :, None] * WHITE
        rgb += (b_rows * bar_c)[..., None] * RUST
        alpha += (b_rows * bar_c)[..., None]
        t2 = text2[..., None] * bar_c[0, :, None]
        rgb[b0:b1] = rgb[b0:b1] * (1 - t2) + t2 * WHITE
        if glint:
            g = (g_rows * inside(*glint))[..., None]
            rgb = rgb * (1 - g) + g * WHITE
            alpha = alpha * (1 - g) + g
        straight = np.where(alpha > 0, rgb / np.maximum(alpha, 1e-6), 0)
        frame[y0:y1, :, :3] = (np.clip(straight, 0, 1) * 255 + 0.5).astype(np.uint8)
        frame[y0:y1, :, 3] = (np.clip(alpha[..., 0], 0, 1) * 255 + 0.5).astype(np.uint8)
        enc.stdin.write(frame.tobytes())
    enc.stdin.close()
    enc.wait()
    print(f'plate {X0}-{X1:.0f} of 1920 x 1080; in {t_in:.2f}-{t_in + UP:.2f} s; '
          f'out {t_out:.2f}-{end:.2f} s; line 1 {SIZE1 * u:.0f} px, line 2 {SIZE2 * u:.0f} px')


if __name__ == '__main__':
    main()
