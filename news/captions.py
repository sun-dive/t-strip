"""Large captions of what is said, the word being said lit.

usage: python3 news/captions.py <captions.json> <out.mkv>

<captions.json>: {"words": [[text, start, end], ...], "size": [W, H], "length": seconds, "mode": "sentence" or
"chunks", "top": y, "bottom": y, "width": px, "font": px}: the words as written (punctuation on the word before it),
with when each is said; the layer is W x H, its captions centred between heights top and bottom, lines no wider than
width. Writes 24 fps, lossless, with its alpha.

sentence: each sentence while it is said, until the next begins, at font. A sentence too long for the box at font is
split in two, after the comma nearest its middle (or, with none near it, between the words nearest it), and each half
again until it fits; only a part that cannot fit (one long word) makes them all smaller. With "headline": true, the
first sentence is one line at the top of the box instead, as large as fits up to font. chunks: up to WORDS words at a time, as many as fit on LINES lines at font, a new
chunk also at a pause, punctuation left off; a chunk shows until the next starts (or a moment after its last word, at
a pause). Every caption is gone two frames before the end, so a video that loops starts and ends without one.
White Open Sans ExtraBold with a dark outline; the word being said is the channel's orange.
"""
import json, os, re, subprocess, sys
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import fonts as tfonts                 # noqa: E402  t-strip's fonts: advance widths, rsvg-convert's fontconfig
tfonts.add(os.path.join(HERE, 'fonts'))  # draws with news/fonts: the same on any computer
tfonts.also('Noto Sans CJK SC')        # and a character those lack (a coin's Chinese name) with the computer's own

FPS = 24
FONT = os.path.join(HERE, 'fonts', 'OpenSans-ExtraBold.ttf')
WORDS, LINES = 4, 2                    # chunks: most words in a chunk, and lines
PAUSE = 0.35                           # chunks: a gap this long between words starts a new chunk
LINGER = 0.4                           # chunks: at a pause, a chunk stays this long after its last word
LIT = '#fa8900'                        # the word being said: the figures bar's orange
OUTLINE = 0.09                         # the dark outline's width, of the font size
LEADING = 1.18                         # line spacing, of the font size


def lines_of(words, face, size, width, most=None):
    """The words broken into lines no wider than width; None if that takes more than most lines."""
    lines, line = [], []
    for w in words:
        if line and face.width(' '.join(line + [w]), size) > width:
            lines.append(line)
            line = []
        line.append(w)
    lines.append(line)
    return lines if most is None or len(lines) <= most else None


def bare(w):
    return re.sub(r'[.,!?;:]+$', '', w)


def halves(g, fits):
    """Words [text, start, end] in parts that fit: a part that does not is split in two, after the comma (or ; or :)
    nearest its middle in characters, among those in its middle half, or else between the words nearest its middle;
    then each half the same way."""
    if len(g) < 2 or fits(g):
        return [g]
    total, at, cuts = sum(len(w[0]) + 1 for w in g), 0, []
    for k in range(1, len(g)):
        at += len(g[k - 1][0]) + 1
        cuts.append((k, at, re.search(r'[,;:]$', g[k - 1][0]) and total / 4 <= at <= total * 3 / 4))
    k = min([c for c in cuts if c[2]] or cuts, key=lambda c: abs(c[1] - total / 2))[0]
    return halves(g[:k], fits) + halves(g[k:], fits)


def draw(lines, lit, W, H, centre, size):
    """The lines as an RGBA frame, word number lit (or -1) in orange."""
    gap = size * LEADING
    top = centre - gap * len(lines) / 2 + size * 0.82
    body, k = [], 0
    for n, line in enumerate(lines):
        spans = []
        for i, word in enumerate(line):
            spans.append(f'<tspan fill="{LIT if k == lit else "#ffffff"}">{word}</tspan>' + (' ' if i < len(line) - 1 else ''))
            k += 1
        body.append(f'<text x="{W / 2:.1f}" y="{top + n * gap:.1f}" text-anchor="middle" font-family="Open Sans" '
                    f'font-weight="800" font-size="{size}" stroke="#111111" stroke-width="{size * OUTLINE * 2:.1f}" '
                    f'stroke-linejoin="round" paint-order="stroke" xml:space="preserve">{"".join(spans)}</text>')
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}">{"".join(body)}</svg>'
    png = subprocess.run(['rsvg-convert'], input=svg.encode(), capture_output=True, check=True,
                         env=tfonts.environment()).stdout
    return subprocess.run(['ffmpeg', '-v', 'error', '-f', 'png_pipe', '-i', '-', '-f', 'rawvideo', '-pix_fmt', 'rgba',
                           '-'], input=png, capture_output=True, check=True).stdout


def main():
    c, out = json.load(open(sys.argv[1])), sys.argv[2]
    W, H = c['size']
    face = tfonts.font(FONT)
    width, box = c['width'], c['bottom'] - c['top']
    centre = (c['top'] + c['bottom']) / 2
    words = c['words']
    shown = []                                             # (from, until, words, lines, size, centre)
    if c.get('mode', 'chunks') == 'sentence':
        groups, cur = [], []
        for w in words:
            cur.append(w)
            if re.search(r'[.?!]$', w[0]):
                groups.append(cur)
                cur = []
        if cur:
            groups.append(cur)

        def fits(g, size=c['font']):
            return len(lines_of([w[0] for w in g], face, size, width)) * size * LEADING <= box
        head = groups.pop(0) if c.get('headline') and groups else None
        groups = [part for g in groups for part in halves(g, fits)]
        size = c['font']
        while size > 20 and not all(fits(g, size) for g in groups):
            size -= 2
        parts = [(g, lines_of([w[0] for w in g], face, size, width), size, centre) for g in groups]
        if head:                                           # one line at the top of the box, as large as fits
            line = [w[0] for w in head]
            hs = c['font']
            while hs > 20 and face.width(' '.join(line), hs) > width:
                hs -= 2
            parts.insert(0, (head, [line], hs, c['top'] + hs * LEADING / 2))
        for i, (g, ln, s, ctr) in enumerate(parts):
            until = parts[i + 1][0][0][1] if i + 1 < len(parts) else g[-1][2] + LINGER
            shown.append((g[0][1], until, g, ln, s, ctr))
    else:
        size = c['font']
        words = [[bare(w), a, b] for w, a, b in words]
        groups, cur = [], []
        for w in words:
            if cur and (len(cur) == WORDS or w[1] - cur[-1][2] >= PAUSE
                        or not lines_of([x[0] for x in cur + [w]], face, size, width, LINES)):
                groups.append(cur)
                cur = []
            cur.append(w)
        if cur:
            groups.append(cur)
        for i, g in enumerate(groups):
            nxt = groups[i + 1][0][1] if i + 1 < len(groups) else None
            until = nxt if nxt is not None and nxt - g[-1][2] < PAUSE else g[-1][2] + LINGER
            shown.append((g[0][1], until, g, lines_of([w[0] for w in g], face, size, width), size, centre))
    shown = [(a, min(b, c['length'] - 2 / FPS), *rest) for a, b, *rest in shown]   # none on the last frames
    blank = bytes(W * H * 4)
    cache = {}
    enc = subprocess.Popen(['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'rgba', '-s', f'{W}x{H}',
                            '-r', str(FPS), '-i', '-', '-c:v', 'ffv1', '-pix_fmt', 'bgra', out], stdin=subprocess.PIPE)
    for f in range(int(np.ceil(c['length'] * FPS))):
        t = f / FPS
        frame = blank
        for i, (a, b, g, ln, s, ctr) in enumerate(shown):
            if a <= t < b:
                lit = max((k for k, w in enumerate(g) if w[1] <= t), default=-1)
                if (i, lit) not in cache:
                    cache[(i, lit)] = draw(ln, lit, W, H, ctr, s)
                frame = cache[(i, lit)]
                break
        enc.stdin.write(frame)
    enc.stdin.close()
    enc.wait()
    sizes = sorted({s for *_, s, _ in shown})
    print(f'captions: {len(shown)} shown, {"/".join(map(str, sizes)) or 0} px')


if __name__ == '__main__':
    main()
