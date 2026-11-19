"""Reading a strip script: the plain text a strip is written in.

    STRIP 1   hello                   the strip's number and title
    PACK      station                 an asset pack: one of the kit's own by name, or a folder (from this file)
    IMAGE 1                           each image (scene) starts here, and lists everything in it
    SET       subway station          the place: a set in the packs
    SIGN      EXAMPLE                 the set's own words (its set.toml lists them): here a sign,
    BOARD     EXPRESS     08:00       a board line (two spaces split its columns),
    CLOCK     7:58                    a clock's time,
    CROWD     4                       commuters in the background
    BLUE      right, smile            a character in the packs: where it stands (left, right), then how it looks,
    RED       left, phone, walks in   what it holds, what it has, how it arrives (its character.toml lists them)

Then the scene, one beat per line, in order:

    RED:      Hello!                  a character speaks: its bubble pops in and it says the line in its voice
    RED       frowns                  a character does something, or shows a face (its character.toml lists them)
    CLOCK     8:41                    a clock's hands sweep to a new time
    BOARD     PLATFORM 1  BOARDING    the board line starting the same way ("PLATFORM 1") changes
    TAG                               the brand's tag pops in, and stays to the end

PACK lines come before the first IMAGE. Blank lines and lines starting with # are skipped.
"""
import os
import re

from packs import Library, folder
from parts import SPOTS, StripError
from sets import CHANGES, board_change

WORD = re.compile(r'^([A-Z]+)\s+(.+)$')
TIME = re.compile(r'^(\d{1,2}):(\d{2})$')


class Event:
    """A beat of the scene: ('say', who, words), ('do', who, action), ('clock', None, minutes), ('board', None, line),
    ('tag', None, None). A set's word changing names its word."""

    def __init__(self, kind, who, value, word=None):
        self.kind, self.who, self.value, self.word = kind, who, value, word


class Image:
    def __init__(self, number):
        self.number = number
        self.set = None
        self.slots = {}         # the set's words as the scene starts: {word: value}
        self.cast = []          # (actor, spot)
        self.events = []
        self.now = {}           # the set's words as the script reads, line by line

    @property
    def speeches(self):
        return [(e.who, e.value) for e in self.events if e.kind == 'say']

    def find(self, name):
        found = [c for c, spot in self.cast if c.name == name]
        return found[0] if found else None


class Strip:
    def __init__(self, folder):
        self.folder = folder
        self.number = None
        self.title = ''
        self.images = []
        self.library = Library()
        self._names = None

    def names(self):
        """(speech, character) patterns for the packs' characters."""
        if self._names is None:
            names = '|'.join(re.escape(n) for n in sorted(self.library.characters, key=len, reverse=True))
            self._names = (re.compile(rf'^({names}):\s*(.+)$'), re.compile(rf'^({names})\s+(.+)$')) if names else ()
        return self._names


def read(path):
    strip = Strip(os.path.dirname(os.path.abspath(path)))
    image = None
    for n, raw in enumerate(open(path, encoding='utf-8'), 1):
        line = raw.rstrip()
        if not line.strip() or line.lstrip().startswith('#'):
            continue
        try:
            image = read_line(strip, image, line.strip())
        except StripError as e:
            raise StripError(f'{path}, line {n}: {e}') from None
    if not strip.images:
        raise StripError(f'{path}: no IMAGE')
    for im in strip.images:
        if not im.set:
            raise StripError(f'{path}: image {im.number} has no SET')
    return strip


def minutes(text):
    m = TIME.match(text.strip())
    if not m or int(m.group(1)) > 23 or int(m.group(2)) > 59:
        raise StripError(f'"{text}" is not a time like 7:58')
    return int(m.group(1)) * 60 + int(m.group(2))


def read_line(strip, image, line):
    patterns = strip.names() if image else ()
    m = patterns and patterns[0].match(line)
    if m:
        who = image.find(m.group(1))
        if not who:
            raise StripError(f'{m.group(1).lower()} speaks but is not in this image')
        image.events.append(Event('say', who, m.group(2).strip()))
        return image
    m = patterns and patterns[1].match(line)
    if m:
        who = image.find(m.group(1))
        if who:                                  # already here: this line is something it does
            image.events.append(Event('do', who, who.kind.action(m.group(2).strip())))
            return image
        if image.events:
            raise StripError(f'put {m.group(1).lower()} in the scene before the first line is said or done')
        options = [o.strip() for o in m.group(2).split(',') if o.strip()]
        spot = options[0]
        if spot not in SPOTS:
            raise StripError(f'say where {m.group(1).lower()} stands first: {", ".join(SPOTS)}')
        kind = strip.library.characters[m.group(1)]
        image.cast.append((kind.place(options[1:], strip.library.site), spot))
        return image
    m = WORD.match(line) or re.match(r'^([A-Z]+)()$', line)
    if not m:
        raise StripError(f'cannot read "{line}"')
    word, rest = m.group(1), m.group(2)
    if word == 'STRIP':
        number, _, title = rest.partition(' ')
        strip.number, strip.title = int(number), title.strip()
        return image
    if word == 'PACK':
        if image:
            raise StripError('PACK comes before the first IMAGE')
        strip.library.add(folder(rest, strip.folder))
        return image
    if word == 'IMAGE':
        image = Image(int(rest))
        strip.images.append(image)
        return image
    if image is None:
        raise StripError('this comes before the first IMAGE')
    started = bool(image.events)
    if word == 'TAG':
        if not strip.library.brand:
            raise StripError('TAG, but no pack has a brand')
        image.events.append(Event('tag', None, None))
    elif word == 'SET':
        if started or image.set:
            raise StripError('SET comes first in an image, once')
        if rest not in strip.library.sets:
            raise StripError(f'no set "{rest}"; the sets: {", ".join(strip.library.sets) or "none (no PACK?)"}')
        image.set = strip.library.sets[rest]
    elif image.set and word in image.set.words:
        kind = image.set.words[word]['kind']
        value = minutes(rest) if kind == 'clock' else int(rest) if kind == 'crowd' else rest
        if started:
            if kind not in CHANGES:
                raise StripError(f'{word} comes before the first line is said or done')
            if kind == 'clock' and image.now.get(word) is None:
                raise StripError(f'image {image.number} changes its {word} but has none to start with')
            if kind == 'board':
                image.now[word] = image.set.check(word, board_change(image.now.get(word, []), value))
            image.events.append(Event(kind, None, value, word))
        else:
            if kind == 'board':
                value = image.set.check(word, image.slots.get(word, []) + [value])
            else:
                image.set.check(word, value)
            image.slots[word] = image.now[word] = value
    elif not image.set:
        raise StripError(f'{word} before the SET: say the set first')
    else:
        raise StripError(f'no word "{word}"; the {image.set.name} takes: {", ".join(image.set.words)}')
    return image
