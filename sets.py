"""The sets: each place a strip happens, read from asset packs and drawn behind the cast.

A set is a folder in a pack's sets/: set.toml; scene.svg, its furniture in the scene (1080 x 1280); and a backdrop for
each stage, drawn to that stage's whole size. set.toml names the strip-script words the set takes and what each fills
in: a line of text (a sign), a board of lines in two columns, a clock, a crowd. A board line and the clock can change
during a scene.
"""
import os
import re
import tomllib

from fonts import text_width
from parts import FLOOR, Part, StripError, slug
from svg import Drawing, Rules

KINDS = ('text', 'board', 'clock', 'crowd')
CHANGES = ('board', 'clock')        # the kinds that can change during a scene


def columns(line):
    return re.split(r'\s{2,}', line.strip())


def board_change(board, line):
    """The board with one line changed: the line whose first column matches the new line's ("PLATFORM 2")."""
    first = columns(line)[0]
    if not any(columns(old)[0] == first for old in board):
        raise StripError(f'no board line starts "{first}" to change')
    return [line if columns(old)[0] == first else old for old in board]


def font_of(node):
    """A text element's family, size, boldness and letter spacing, from its attributes."""
    a = node.attrs
    return (a.get('font-family', 'sans-serif'), float(a.get('font-size', 16)),
            a.get('font-weight', '') in ('bold', '700', '800', '900'), float(a.get('letter-spacing', 0)))


class Set:
    def __init__(self, folder):
        path = os.path.join(folder, 'set.toml')
        try:
            with open(path, 'rb') as f:
                c = tomllib.load(f)
        except (OSError, tomllib.TOMLDecodeError) as e:
            raise StripError(f'cannot read {path}: {e}') from None
        self.path, self.name = path, c['name']
        self.top = c.get('bubbles_below', 0)
        prefix = slug(self.name)
        self.scene = Drawing(os.path.join(folder, c.get('scene', 'scene.svg')), prefix)
        self.backdrops = {stage: Drawing(os.path.join(folder, file), f'{prefix}-{stage}')
                          for stage, file in c.get('backdrops', {}).items()}
        self.words = c.get('words', {})
        for word, w in self.words.items():
            if w.get('kind') not in KINDS:
                raise StripError(f'{path}: {word} is one of the kinds {", ".join(KINDS)}')
            for key in ('part', 'hour', 'minute'):
                if key in w:
                    self.scene.need(w[key], path)
            for line in w.get('lines', []):
                for part in line:
                    self.scene.need(part, path)
            if w['kind'] == 'crowd':
                self.scene.ref(w['figure']), self.scene.ref(w['light'])

    def start(self, word):
        """A word's value before the strip gives it: no clock, an empty board, no crowd, a blank sign."""
        return {'text': '', 'board': [], 'clock': None, 'crowd': 0}[self.words[word]['kind']]

    def check(self, word, value):
        """A word's value from the strip script, checked against the set; stops the build if it can't be drawn."""
        w = self.words[word]
        kind, name = w['kind'], w.get('name', word.lower())
        if kind == 'text':
            family, size, bold, spacing = font_of(self.scene.parts[w['part']])
            if text_width(value, family, size, bold) + spacing * len(value) > w['width']:
                raise StripError(f'"{value}" is too long for the {name}')
        elif kind == 'board':
            if len(value) > len(w['lines']):
                raise StripError(f'the {name} holds {len(w["lines"])} lines')
            for line in value:
                cols = columns(line)
                if len(cols) > 2:
                    raise StripError(f'the {name} line "{line}" has more than two columns')
                family, size, bold, _ = font_of(self.scene.parts[w['lines'][0][0]])
                if sum(text_width(c, family, size, bold) for c in cols) + w['gap'] * (len(cols) - 1) > w['width']:
                    raise StripError(f'the {name} line "{line}" is too long for the {name}')
        elif kind == 'crowd':
            if not 0 <= value <= len(w['places']):
                raise StripError(f'{word} is 0 to {len(w["places"])} {name} in the {self.name}')
        return value

    def furniture(self, slots, stage):
        """The set's furniture in the scene, as the strip has it now, with what no bubble may cover; and its
        backdrop for the stage (`.backdrop`, drawn to the whole stage)."""
        r = Rules()
        keep_clear = []
        for word, w in self.words.items():
            kind, value = w['kind'], slots.get(word)
            if kind == 'text':
                r.text[w['part']] = value or ''
            elif kind == 'board':
                lines = value or []
                for i, (left, right) in enumerate(w['lines']):
                    if i < len(lines):
                        cols = columns(lines[i])
                        r.text[left] = cols[0]
                        if len(cols) > 1:
                            r.text[right] = cols[1]
                        else:
                            r.hide.add(right)
                    else:
                        r.hide |= {left, right}
            elif kind == 'clock':
                if value is None:
                    r.hide.add(w['part'])
                    continue
                cx, cy = w['centre']
                hour, minute = (value % 720) / 2, (value % 60) * 6
                r.attrs[w['hour']] = {'transform': f'rotate({hour:.3f} {cx} {cy})'}
                r.attrs[w['minute']] = {'transform': f'rotate({minute:.3f} {cx} {cy})'}
            if 'keep_clear' in w:
                keep_clear.append((w.get('name', word.lower()), tuple(w['keep_clear'])))
        text, defs = self.scene.write(r)
        part = Part(f'  <!-- the {self.name} -->\n{text}', defs)
        part.keep_clear = keep_clear
        if stage.name not in self.backdrops:
            raise StripError(f'the {self.name} has no backdrop for the {stage.name} stage')
        backdrop, more = self.backdrops[stage.name].write()
        part.backdrop = backdrop
        part.defs.update(more)
        return part

    def crowd(self, slots, lights, stage):
        """Each crowd word's figures, standing at the wall: its places in the scene, and on a wide stage, its sides
        beyond it. lights: in an animation, each figure's extra light (0 to 1), as its phone's screen changes."""
        lines, defs = [], {}
        for word, w in self.words.items():
            if w['kind'] != 'crowd':
                continue
            count = slots.get(word) or 0
            sides = [s for s in w.get('sides', []) if -stage.x + 60 <= s[0] <= stage.width - stage.x - 60]
            figure = self.scene.ref(w['figure'])
            for i, (x, opacity) in enumerate(w['places'][:count] + sides):
                place = f'translate({x} {FLOOR - w["feet"] * w["scale"]:g}) scale({w["scale"]})'
                fade = f' opacity="{opacity}"' if opacity != 1 else ''
                lines.append(f'  <use href="#{figure}" transform="{place}"{fade}/>')
                defs[figure] = None
                if lights:
                    light, more = self.scene.inline(w['light'], {'transform': place,
                                                                 'opacity': f'{lights[i % len(lights)]:.3f}'})
                    lines.append(light)
                    defs.update(more)
        defs.update(self.scene.defs_for({k for k, v in defs.items() if v is None}))
        return Part('\n'.join(lines), {k: v for k, v in defs.items() if v is not None})
