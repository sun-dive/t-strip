"""The cast: characters read from asset packs, placed on a spot and drawn in whatever pose the timeline gives them.

A character is a folder in a pack's characters/: character.svg, drawn about its own origin, and character.toml, which
names it and says what each of its parts does (its faces, props, extras, the parts that move and where they turn, what
it can do, its voice and its speech bubbles). The kit draws nothing of a character itself: it moves, swaps and shows
the character's own parts.
"""
import functools
import os
import tomllib

import bubbles
from parts import FLOOR, Part, StripError, slug
from qr import squares
from svg import Drawing, Rules

MOVES = ('walk in',)                                    # what the kit can do as a character is placed
ACTIONS = ('walk to', 'turn to', 'scan', 'scroll')      # what the kit can do as a beat of a scene


class Character:
    """One character as its asset draws and describes it."""

    def __init__(self, folder):
        path = os.path.join(folder, 'character.toml')
        try:
            with open(path, 'rb') as f:
                c = tomllib.load(f)
        except (OSError, tomllib.TOMLDecodeError) as e:
            raise StripError(f'cannot read {path}: {e}') from None
        self.path = path
        self.name = c['name']
        self.caption = c.get('caption', self.name.title())
        self.origin = tuple(c['origin'])
        self.drawing = Drawing(os.path.join(folder, 'character.svg'), slug(self.name))
        self.faces = c.get('faces', {})
        self.same = c.get('same', {})
        self.props = c.get('props', {})
        self.extras = c.get('extras', {})
        self.moves = c.get('moves', {})
        self.actions = c.get('actions', {})
        self.rig = c.get('rig', {})
        self.motion = c.get('motion', {})
        self.speaking = c.get('speaking', {})
        self.points = c.get('points', {})
        self.codes = c.get('qr', {}).get('codes', [])
        self.voice = c['voice']
        self.sounds = c.get('sounds', {})
        self.must_show_face = c.get('must_show_face', False)
        self.bubble = bubbles.style(c['bubble'], path)
        self.bubble_bottom = FLOOR - c['bubble']['above']
        self.aim_by = c['bubble'].get('aim', 0)
        # parts that show only when something calls for them
        self.alternates = set(self.speaking.values())
        for act in self.actions.values():
            self.alternates |= set(act.get('show', {}).values())
            self.alternates |= {act[k] for k in ('flash', 'glow') if k in act}
        self.check()

    def check(self):
        need = self.drawing.need
        for table in (self.faces, self.props, self.extras):
            for part in table.values():
                need(part, self.path)
        for a, b in self.speaking.items():
            need(a, self.path), need(b, self.path)
        for key, value in self.rig.items():
            if isinstance(value, str):
                need(value, self.path)
            elif isinstance(value, list) and value and isinstance(value[0], str):
                for part in value:
                    need(part, self.path)
        for word, act in self.actions.items():
            if act.get('move') not in ACTIONS:
                raise StripError(f'{self.path}: "{word}" has no move the kit knows; its moves: {", ".join(ACTIONS)}')
            for a, b in act.get('show', {}).items():
                need(a, self.path), need(b, self.path)
            for k in ('flash', 'glow', 'screen'):
                if k in act:
                    need(act[k], self.path)
            if 'sound' in act and act['sound'] not in self.sounds:
                raise StripError(f'{self.path}: "{word}" makes the sound "{act["sound"]}", which [sounds] lacks')
        for word, move in self.moves.items():
            if move not in MOVES:
                raise StripError(f'{self.path}: "{word}" has no move the kit knows; its moves: {", ".join(MOVES)}')
        for name, point in self.points.items():
            need(point['on'], self.path)
        for part in self.codes:
            need(part, self.path)

    def action(self, word):
        """The action or face a line names; anything else stops the build."""
        word = self.same.get(word, word)
        if word in self.actions or word in self.faces:
            return word
        can = ', '.join(self.actions) or 'nothing'
        faces = f'; its faces: {", ".join(self.faces)}' if self.faces else ''
        raise StripError(f'{self.name.lower()} can\'t "{word}"; it can: {can}{faces}')

    def place(self, options, site):
        return Actor(self, options, site)


@functools.lru_cache(None)
def code(site, x, y, size, ink):
    return squares(site, x, y, size, ink)


class Actor:
    """A character placed in a scene: its face, what it holds, its extras, how it arrives."""

    def __init__(self, kind, options, site):
        self.kind, self.name, self.site = kind, kind.name, site
        self.face, self.holding, self.extras_shown, self.moves = None, [], [], []
        for word in options:
            word = kind.same.get(word, word)
            if word in kind.props:
                self.holding.append(word)
            elif word in kind.moves:
                self.moves.append(kind.moves[word])
            elif word in kind.faces:
                self.face = word
            elif word in kind.extras:
                self.extras_shown.append(word)
            else:
                lists = [(f'it can hold', kind.props), ('its faces', kind.faces), ('it can', kind.moves),
                         ('and', kind.extras)]
                said = '; '.join(f'{label}: {", ".join(t)}' for label, t in lists if t)
                raise StripError(f'{self.name.lower()} has no "{word}"' + (f'; {said}' if said else ''))
        if kind.must_show_face and not self.face:
            raise StripError(f'say which face {self.name.lower()} shows: ' + ', '.join(kind.faces))
        self.hidden = ({p for w, p in kind.faces.items()} | {p for w, p in kind.props.items() if w not in self.holding}
                       | {p for w, p in kind.extras.items() if w not in self.extras_shown} | kind.alternates)
        for part in kind.codes:
            shown = not ({part} | set(kind.drawing.ancestors[part])) & self.hidden
            if shown and not site:
                raise StripError(f'{self.name.lower()} shows a QR code, but no pack has a brand to say where it goes')

    @property
    def bubble_bottom(self):
        return self.kind.bubble_bottom

    def aim(self, x):
        return x + self.kind.aim_by

    def point(self, name, x):
        """Where one of its points is in the scene, standing on spot x; stops the build if its part isn't shown."""
        kind = self.kind
        if name not in kind.points:
            raise StripError(f'{self.name.lower()} has no point "{name}"')
        p = kind.points[name]
        if p['on'] in self.hidden:
            words = [w for table in (kind.extras, kind.props) for w, part in table.items() if part == p['on']]
            raise StripError(f'{self.name.lower()} has no {name} to reach: give it "{words[0] if words else p["on"]}"')
        return x - kind.origin[0] + p['at'][0], FLOOR - kind.origin[1] + p['at'][1]

    def draw(self, x, pose=None):
        """The character on spot x, in a pose (timeline.py): each key missing or 0 in a still.

        dx px along the floor from its spot; lift px off its feet; steps (left, right) px each foot lifts; head
        degrees its head tilts; wave and swing degrees its arms turn; blink 0 open to 1 shut; speaking while its voice
        sounds; face its face now; look px its face slides the way it looks; bow px its face bows; drop px its eyes
        drop; glow (part, opacity) its face lit; hand where its hand is; screen (part, px) a screen scrolled; swap
        {part: part} parts turned round; flash (part, opacity).
        """
        kind, pose = self.kind, pose or {}
        rig = kind.rig
        r = Rules()
        r.hide = set(self.hidden)
        face = pose.get('face', self.face)
        if face:
            r.hide.discard(kind.faces[face])
        if pose.get('speaking'):
            r.swap.update(kind.speaking)
        r.swap.update(pose.get('swap', {}))

        def wrap(part, transform):
            r.wrap.setdefault(part, []).append(transform)

        left, right = pose.get('steps', (0, 0))
        if left:
            r.move[rig['feet'][0]] = (0, -left)
        if right:
            r.move[rig['feet'][1]] = (0, -right)
        if pose.get('lift'):
            wrap(rig['rise'], f'translate(0 {-pose["lift"]:.2f})')
        if pose.get('head'):
            wrap(rig['head'], f'rotate({pose["head"]:.2f} {rig["neck"][0]} {rig["neck"][1]})')
        if pose.get('bow'):
            wrap(rig['face'], f'translate(0 {pose["bow"]:.2f})')
        if pose.get('look'):
            r.move[rig['look']] = (pose['look'], 0)
        for eye in rig.get('eyes', []):
            if pose.get('drop'):
                r.move[eye] = (0, pose['drop'])
            if pose.get('blink'):
                r.squash[eye] = pose['blink']
        if pose.get('wave'):
            wrap(rig['arm'], f'rotate({-pose["wave"]:.2f} {rig["shoulder"][0]} {rig["shoulder"][1]})')
        if pose.get('swing'):
            wrap(rig['other_arm'], f'rotate({-pose["swing"]:.2f} {rig["other_shoulder"][0]} {rig["other_shoulder"][1]})')
        if 'hand' in pose:
            hx, hy = pose['hand']
            r.attrs[rig['reach']] = {'x2': f'{hx:g}', 'y2': f'{hy:g}'}
            r.attrs[rig['held']] = {'transform': f'translate({hx:g} {hy:g})'}
        if pose.get('screen'):
            part, offset = pose['screen']
            if offset:
                wrap(part, f'translate(0 {-offset:.2f})')
        for key in ('glow', 'flash'):
            if pose.get(key):
                part, opacity = pose[key]
                r.hide.discard(part)
                r.attrs[part] = {'opacity': f'{opacity:.3f}'}
        for part in kind.codes:
            node = kind.drawing.parts[part]
            a = node.attrs
            r.draw[part] = code(self.site, float(a['x']), float(a['y']), float(a['width']), a.get('fill', '#000'))
        ox, oy = kind.origin
        text, defs = kind.drawing.write(r, depth=2)
        held = ', '.join(self.holding)
        body = (f'  <!-- {kind.caption}{", holding: " + held if held else ""} -->\n'
                f'  <g transform="translate({x - ox + pose.get("dx", 0):g} {FLOOR - oy:g})">\n{text}\n  </g>')
        return Part(body, defs)
