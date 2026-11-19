"""Speech bubbles: each character has its own, sized to its words and placed by one rule.

A character's character.toml chooses a style the kit draws (round or square) and its colours and font. The rule: a
character's bubbles stand in a column above it, the last said lowest, ending at the character's `bubble_bottom`; the
column keeps 40 px from the panel's edge on the character's side; each tail points at the character's `aim`. A line
too long wraps; " / " in the words breaks the line there.
"""
import math

from fonts import text_width
from parts import WIDTH, Part, StripError, esc, num

GUTTER = 40      # from the panel's edge to a bubble
GAP = 8          # between one character's bubbles


class Round:
    """Round, with an edge, and a line inside it along the top and the right (`line`, if given)."""
    size, bold = 36, True
    pad, radius, first, leading, max_text = 40, 26, 75, 44, 600

    def __init__(self, c):
        self.font, self.ink, self.fill, self.edge, self.line = c['font'], c['ink'], c['fill'], c['edge'], c.get('line')

    def height(self, lines):
        return 122 + self.leading * (len(lines) - 1)

    def tail(self, aim, x0, x1, y1):
        right = min(max(aim - 60, x0 + self.radius + 40), x1 - self.radius - 4)
        return right - 36, (right - 40, y1 + 50), right

    def draw(self, x0, y0, w, h, lines, aim):
        r, x1, y1 = self.radius, x0 + w, y0 + h
        left, (tx, ty), right = self.tail(aim, x0, x1, y1)
        outline = (f'M{num(x0 + r)} {num(y0)} h{num(w - 2 * r)} a{r} {r} 0 0 1 {r} {r} v{num(h - 2 * r)} '
                   f'a{r} {r} 0 0 1 -{r} {r} h{num(right - (x1 - r))} l{num(tx - right)} {num(ty - y1)} '
                   f'l{num(left - tx)} {num(y1 - ty)} h{num(x0 + r - left)} a{r} {r} 0 0 1 -{r} -{r} '
                   f'v-{num(h - 2 * r)} a{r} {r} 0 0 1 {r} -{r} z')
        inner = (f'M{num(x0 + r + 4)} {num(y0 + 4)} h{num(w - 2 * r - 8)} a22 22 0 0 1 22 22 v{num(h - 2 * r)} '
                 f'a22 22 0 0 1 -22 22')
        body = [f'    <path d="{outline}" fill="{self.fill}" stroke="{self.edge}" stroke-width="6"/>']
        if self.line:
            body.append(f'    <path d="{inner}" fill="none" stroke="{self.line}" stroke-width="4"/>')
        body += self.words(x0 + w / 2, y0, lines)
        reach = 12   # the outline's sharp point at the tail's tip: up to 4 x half the stroke past the tip
        return body, (min(x0, tx - reach), y0, x1, ty + reach), (tx, ty)

    def words(self, cx, y0, lines):
        return [f'    <text x="{num(cx)}" y="{num(y0 + self.first + self.leading * i)}" font-family="{self.font}" '
                f'font-weight="700" font-size="{self.size}" fill="{self.ink}" text-anchor="middle">{esc(line)}</text>'
                for i, line in enumerate(lines)]


class Square(Round):
    """Square, with an edge, its tail a sharp wedge."""
    size, bold = 34, True
    pad, radius, first, leading, max_text = 40, 4, 55, 42, 560

    def height(self, lines):
        return 86 + self.leading * (len(lines) - 1)

    def tail(self, aim, x0, x1, y1):
        left = min(max(aim - 60, x0 + 8), x1 - 44)
        return left, (left + 24, y1 + 70), left + 36

    def draw(self, x0, y0, w, h, lines, aim):
        y1 = y0 + h
        left, (tx, ty), _ = self.tail(aim, x0, x0 + w, y1)
        body = [f'    <rect x="{num(x0)}" y="{num(y0)}" width="{num(w)}" height="{num(h)}" rx="{self.radius}" '
                f'fill="{self.fill}" stroke="{self.edge}" stroke-width="4"/>',
                f'    <path d="M{num(left)} {num(y1)} l24 70 l12 -70 z" fill="{self.fill}" stroke="{self.edge}" '
                f'stroke-width="4" stroke-linejoin="round"/>',
                f'    <rect x="{num(left + 2)}" y="{num(y1 - 4)}" width="32" height="8" fill="{self.fill}"/>']
        body += self.words(x0 + w / 2, y0, lines)
        return body, (x0, y0, x0 + w, ty), (tx, ty)


STYLES = {'round': Round, 'square': Square}


def style(c, where):
    """The bubble style a character's [bubble] table asks for."""
    if c.get('style') not in STYLES:
        raise StripError(f'{where}: [bubble] style is one of {", ".join(STYLES)}')
    return STYLES[c['style']](c)


def wrap(style, text):
    """Lines no wider than the style allows, broken between words, and wherever the words say " / "."""
    lines = []
    for part in text.split(' / '):
        line = ''
        for word in part.split():
            trial = f'{line} {word}'.strip()
            if line and text_width(trial, style.font, style.size, style.bold) > style.max_text:
                lines.append(line)
                line = word
            else:
                line = trial
        lines.append(line)
    return lines


def overlaps(a, b, margin=8):
    return a[0] < b[2] + margin and b[0] < a[2] + margin and a[1] < b[3] + margin and b[1] < a[3] + margin


def lay_out(speeches, keep_clear=(), top=0):
    """speeches: (character, spot name, x, words) in the order said. Returns (Part, box) for each, in that order.

    keep_clear: (name, box) the set needs seen, such as a sign. A bubble covering one, or another speaker's bubble,
    stops the build: fewer words, or a different line break, is the writer's call. top: no bubble above this.
    """
    placed = [None] * len(speeches)
    speakers = {}
    for i, (who, spot, x, words) in enumerate(speeches):
        speakers.setdefault(id(who), []).append(i)
    for indexes in speakers.values():
        bottom = None
        for i in reversed(indexes):              # the last said sits lowest
            who, spot, x, words = speeches[i]
            style = who.kind.bubble
            lines = wrap(style, words)
            widest = max(text_width(l, style.font, style.size, style.bold) for l in lines)
            w = math.ceil(widest + 2 * style.pad)
            h = style.height(lines)
            y1 = who.bubble_bottom if bottom is None else bottom - GAP
            y0 = y1 - h
            if y0 < top:
                raise StripError(f'too many words above {who.name.lower()}: its bubbles reach past the top')
            x0 = GUTTER if spot == 'left' else WIDTH - GUTTER - w
            body, box, tip = style.draw(x0, y0, w, h, lines, who.aim(x))
            part = Part('  <g>\n' + '\n'.join(body) + '\n  </g>')
            part.tip = tip                  # where it grows from when it pops in
            placed[i] = (part, box)
            bottom = y0
            for name, clear in keep_clear:
                if overlaps((x0, y0, x0 + w, y1), clear):
                    raise StripError(f'{who.name.lower()}\'s bubble "{words}" covers the {name}')
    for i, (part, box) in enumerate(placed):
        for j in range(i):
            if speeches[i][0] is not speeches[j][0] and overlaps(box, placed[j][1], 0):
                raise StripError(f'the bubbles "{speeches[j][3]}" and "{speeches[i][3]}" overlap')
    return placed
