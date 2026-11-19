"""When each beat of a scene happens, and how everything looks at any moment of it.

A scene's beats are its strip script's lines after the cast, in order:
- a line said: its bubble pops in from its tail and the speaker says the whole line in its voice; the next beat
  starts GAP after its last tone;
- a face ("smiles", "unhappy"): the face changes and the scene holds a moment so it is seen; but just before a line
  said, it takes no time: before its own line the face changes as the line starts, and before another's line it is a
  reaction, REACT seconds into that line;
- an action: each takes the time its character.toml gives it. The kit's moves: "walk to" another character, "turn
  to" one, "scan" a point on one (the hand reaches it, what it holds turns round, a flash and a sound), "scroll" (the
  hand brings what it holds close, the face bows over it, its screen scrolls by until the next beat);
- a clock's hands sweep to the new time; a board line changes; the brand's tag pops in.

Between and through the beats, a character with [motion] lives: it breathes and blinks; speaking, it nods and waves;
listening, it tilts its head toward the speaker. A move its [motion] leaves out, it doesn't make. A character that
"walks in" walks to its spot before the first beat.

The still image is the scene's last moment, at rest: every bubble shown, nothing in mid-movement.
"""
import math

import voices
from parts import FLOOR, SPOTS, WIDTH, StripError
from sets import board_change

FPS = 30
LEAD = 1.0                  # seconds to look before the first beat
WALK_IN, ARRIVE = 2.0, 0.4  # a walk in to its spot, and a moment after it
POP = 0.25                  # a bubble popping in
SAY = 0.1                   # the voice starts this far into its bubble's pop
GAP = 0.15                  # between a line's last tone and the next beat
HOLD = 2.0                  # after the last beat
REACT = 2.0                 # a face reacts this far into another's line
TAKES = {'face': 0.7, 'clock': 3.0, 'board': 0.8, 'tag': 0.6}
ZOOM = 0.04                 # how far the camera creeps in over a scene
BLINKS = tuple(2.3 + 3.45 * i + (0.6, 0, -0.4)[i % 3] for i in range(40))
BLINK = 0.16
LIGHTS = 10                 # the crowd's phones, each flickering in its own time
STILL = ('dx', 'face', 'look', 'hand', 'bow', 'drop', 'glow', 'swap')   # what a still shows of a pose


class Beat:
    def __init__(self, event, start, end):
        self.kind, self.who, self.value, self.start, self.end = event.kind, event.who, event.value, start, end
        self.word, self.act, self.move = event.word, None, None
        if self.kind == 'do':
            if self.value in self.who.kind.faces:
                self.kind = 'face'
            else:
                self.act = self.who.kind.actions[self.value]
                self.move = self.act['move']


class Frame:
    """Everything render() needs for one moment: the set's words (its clock's time, its board), the camera, each
    bubble's size, each character's pose, the crowd's lights."""

    def __init__(self, slots, zoom, bubbles, poses, lights, tag=None):
        self.slots, self.zoom = slots, zoom
        self.bubbles, self.poses, self.lights = bubbles, poses, lights
        self.tag = tag              # (size, swing) once the brand's tag is in, else None


class Plan:
    """A scene's beats in time. In a strip played through, only the first scene opens with a look (LEAD) and only
    the last ends with a hold (HOLD): between scenes the lines keep the pace they keep within one."""

    def __init__(self, image, opening=True, closing=True):
        self.image = image
        self.walking = [who for who, spot in image.cast if 'walk in' in who.moves]
        t = WALK_IN + ARRIVE if self.walking else (LEAD if opening else 0)
        self.beats, self.sounds = [], []
        for i, event in enumerate(image.events):
            following = image.events[i + 1] if i + 1 < len(image.events) else None
            if event.kind == 'say':
                tones, length = voices.speak(event.who.kind.voice, event.value)
                beat = Beat(event, t, t + SAY + length)
                beat.voice, beat.tones = t + SAY, tones
                self.sounds.append((beat.voice, tones))
                t = beat.end + GAP
            else:
                beat = Beat(event, t, 0)
                beat.end = t + (beat.act['takes'] if beat.act else TAKES[beat.kind])
                if beat.kind == 'face' and following and following.kind == 'say':
                    beat.end = t                # takes no time: the face changes with the next line
                    beat.react = following.who is not event.who
                self.check(beat)
                if beat.act and 'sound' in beat.act:
                    at = t + beat.act.get('reach', 0) + beat.act.get('flash_at', 0)
                    self.sounds.append((at, voices.sound(beat.who.kind.sounds[beat.act['sound']])))
                t = beat.end
            self.beats.append(beat)
        for i, beat in enumerate(self.beats):          # a reaction lands REACT seconds into the line it reacts to
            if getattr(beat, 'react', False):
                line = self.beats[i + 1]
                beat.start = beat.end = min(line.start + REACT, line.end)
        self.length = t + (HOLD if closing else 0)

    def check(self, beat):
        if beat.act and 'to' in beat.act:
            other = self.image.find(beat.act['to'])
            if not other:
                raise StripError(f'{beat.who.name.lower()} {beat.value}, but there is no {beat.act["to"].lower()} in '
                                 f'image {self.image.number}')
            if beat.move == 'scan':
                other.point(beat.act['point'], 0)       # stops the build if the point's part isn't shown

    def spot_x(self, who):
        return SPOTS[[spot for w, spot in self.image.cast if w is who][0]]

    def slots(self, t):
        """The set's words at time t: a clock's hands sweeping, a board line changed."""
        now = dict(self.image.slots)
        for b in self.beats:
            if b.kind == 'clock' and b.start <= t:
                ahead = (b.value - now[b.word]) % 720
                now[b.word] = now[b.word] + ahead * ease(progress(t, b.start, b.end))
            elif b.kind == 'board' and b.start <= t:
                now[b.word] = board_change(now[b.word], b.value)
        return now

    def frame(self, t, still=False):
        poses = []
        for who, spot in self.image.cast:
            pose = self.pose(who, t, still)
            pose['speaking'] = not still and any(b.voice + s.start <= t < b.voice + s.start + s.length
                                             for b in self.beats if b.kind == 'say' and b.who is who
                                             for s in b.tones)
            poses.append(pose)
        tagged = next((b for b in self.beats if b.kind == 'tag'), None)
        if still:
            return Frame(self.slots(self.length), 1, [1 for b in self.beats if b.kind == 'say'], poses, None,
                         (1, 0) if tagged else None)
        lights = [0.2 + 0.2 * math.sin(2 * math.pi * t * (0.7 + 0.13 * k) + 1.7 * k) for k in range(LIGHTS)]
        zoom = 1 + ZOOM * (0.5 - 0.5 * math.cos(math.pi * min(1, t / self.length)))
        tag = None
        if tagged and t >= tagged.start:
            dt = t - tagged.start                   # it pops in, then swings on its string and settles
            tag = (pop(dt), 10 * math.exp(-2.5 * dt) * math.sin(2 * math.pi * 1.4 * dt))
        return Frame(self.slots(t), zoom, [pop(t - b.start) for b in self.beats if b.kind == 'say'],
                     poses, lights, tag)

    def pose(self, who, t, still):
        """A character's pose at time t (cast.Actor.draw): where it stands, its face, hands and what it holds, and
        how it moves. A character with no [rig] keeps still."""
        kind = who.kind
        if not kind.rig:
            return {}
        if still:
            t = self.length
        sin = math.sin
        m, rig = kind.motion, kind.rig
        home = self.spot_x(who)
        x, face, facing = home, who.face, 0
        mine = [b for b in self.beats if b.who is who]
        pose = {}
        walking = 0
        if who in self.walking and t < WALK_IN:          # walking in from off the panel's edge
            start = -(home + 220) if home < WIDTH / 2 else WIDTH + 220 - home
            done, walking = stroll(t / WALK_IN)
            x = home + start * (1 - done)
        for b in mine:
            if b.start > t:
                break
            k = progress(t, b.start, b.end)
            if b.kind == 'face':
                face = b.value
            elif b.move == 'walk to':
                target = self.spot_x(self.image.find(b.act['to'])) + b.act['beside']
                done, walking = stroll(k) if k < 1 else (1, 0)
                x = x + (target - x) * done
            elif b.move == 'turn to':
                other = self.spot_x(self.image.find(b.act['to']))
                facing = (1 if other > x else -1) * ease(k)
        pose['dx'] = x - home
        pose['face'] = face
        pose['look'] = rig.get('look_by', 0) * facing
        # scrolling: from a "scroll" beat until its next beat
        scroll, scrolled, act = 0, 0, None
        for i, b in enumerate(mine):
            if b.move == 'scroll' and b.start <= t:
                after = next((n.start for n in mine[i + 1:]), math.inf)
                scroll = ramp(t, b.start, after, b.act['ease'])
                scrolled = b.act['speed'] * (min(t, after) - b.start)
                act = b.act
        # scanning: the hand reaches the point, what it holds turns round, a flash
        scan = next((b for b in mine if b.move == 'scan' and b.start <= t), None)
        rest = list(rig['hand']) if 'hand' in rig else None
        hand = list(rest) if rest else None
        if scroll:
            hand = [h + (s - h) * scroll for h, s in zip(hand, act['hand'])]
            pose['bow'], pose['drop'] = act['bow'] * scroll, act['drop'] * scroll
            pose['glow'] = (act['glow'], act['glow_by'] * scroll)
            pose['screen'] = (act['screen'], scrolled % act['rows'])
        if scan:
            a = scan.act
            other = self.image.find(a['to'])
            sx, sy = other.point(a['point'], self.spot_x(other))
            goal = (sx - (x - kind.origin[0]) + a['hand'][0], sy - (FLOOR - kind.origin[1]) + a['hand'][1])
            reach = ease(progress(t, scan.start, scan.start + a['reach']))
            hand = [h + (g - h) * reach for h, g in zip(hand, goal)]
            pose['swap'] = a['show']
            flash_at = scan.start + a['reach'] + a['flash_at']
            if flash_at <= t < flash_at + a['flash_for']:
                pose['flash'] = (a['flash'], 1 - (t - flash_at) / a['flash_for'])
        if hand != rest:
            pose['hand'] = tuple(round(h, 2) for h in hand)
        if still:
            return {k: v for k, v in pose.items() if k in STILL and v}
        if not m:
            return pose
        # speaking and listening
        talk = max((ramp(t, b.voice, b.end) for b in self.beats if b.kind == 'say' and b.who is who), default=0)
        listen = max((ramp(t, b.voice, b.end) for b in self.beats if b.kind == 'say' and b.who is not who), default=0)
        busy = 1 if scan else scroll
        others = [self.spot_x(w) for w, s in self.image.cast if w is not who]
        toward = 1 if others and others[0] > x else -1
        calm = max(0.0, 1 - talk - listen)
        def mo(key, default=0):                         # a move [motion] leaves out is not made
            return m.get(key, default)
        pose['lift'] = (mo('breathe') * (0.5 - 0.5 * math.cos(2 * math.pi * t / mo('breathe_every', 1)))
                        + talk * mo('talk_bob') * abs(sin(2 * math.pi * mo('talk_rate') * t)))
        pose['head'] = (calm * mo('drift') * sin(2 * math.pi * t / mo('drift_every', 1))
                        + talk * mo('talk_nod') * sin(2 * math.pi * mo('talk_rate') * t)
                        + listen * toward * (mo('listen_tilt')
                                             + mo('listen_wobble') * sin(2 * math.pi * t / mo('listen_every', 1))))
        pose['wave'] = ((1 - busy) * talk * mo('talk_wave')
                        * (0.5 - 0.5 * math.cos(2 * math.pi * t / mo('talk_wave_every', 1))))
        pose['swing'] = talk * mo('talk_swing') * sin(2 * math.pi * t / mo('talk_swing_every', 1))
        if walking:
            phase = 2 * math.pi * t / mo('stride', 1)
            pose['steps'] = (mo('step') * walking * max(0, sin(phase)), mo('step') * walking * max(0, -sin(phase)))
            pose['lift'] = mo('walk_bob') * walking * abs(sin(phase))
            pose['head'] = mo('walk_nod') * walking * sin(phase)
            pose['swing'] = mo('walk_swing') * walking * sin(phase)
            pose['wave'] = mo('walk_wave') * walking * sin(phase) * (1 - busy)
        if 'eyes' in rig:
            for b in BLINKS:
                if b <= t < b + BLINK:
                    pose['blink'] = 1 - abs(t - b - BLINK / 2) / (BLINK / 2)
        return pose


def play(images):
    """A strip's scenes played through, as the videos play them: (image, plan, start) for each, and the length."""
    plans = [Plan(im, opening=i == 0, closing=i == len(images) - 1) for i, im in enumerate(images)]
    starts = [sum(p.length for p in plans[:i]) for i in range(len(plans))]
    return list(zip(images, plans, starts)), sum(p.length for p in plans)


def progress(t, a, b):
    return 1.0 if b <= a else max(0.0, min(1.0, (t - a) / (b - a)))


def ease(k):
    return k * k * (3 - 2 * k)


def ramp(t, a, b, soft=0.3):
    """1 from a to b, easing in and out over `soft` seconds at each end; 0 outside."""
    return ease(max(0.0, min(1.0, (t - a) / soft, (b - t) / soft)))


def stroll(k):
    """A walk: how far along it is (steady, slowing to a stop over the last quarter), and how hard it is stepping."""
    slow = 0.75
    speed = 1 / (slow + (1 - slow) / 2)
    done = speed * (k if k <= slow else slow + (k - slow) - (k - slow) ** 2 / (2 * (1 - slow)))
    return min(1.0, done), 1 if k <= slow else max(0.0, (1 - k) / (1 - slow))


def pop(dt):
    """A bubble's size dt seconds after it starts to pop: from nothing, a little past full size, then full."""
    if dt < 0:
        return None
    if dt >= POP:
        return 1
    x = dt / POP - 1
    return 1 + 2.70158 * x ** 3 + 1.70158 * x ** 2
