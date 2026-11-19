"""The pieces a picture is made of, and the panel they are drawn on."""

WIDTH, HEIGHT = 1080, 1280   # one panel: the top two thirds of a 1080 x 1920 vertical video
FLOOR = 1050                 # the line the cast stands on
SPOTS = {'left': 250, 'right': 860}   # where a character can stand: the x of its centre


class Stage:
    """The frame a scene is drawn in: the scene's WIDTH x HEIGHT placed at (x, 0) on a set drawn to the stage's full
    size, and the video's size in pixels."""

    def __init__(self, name, width, height, x=0, video=None):
        self.name, self.width, self.height, self.x = name, width, height, x
        self.video = video or (width, height)


PANEL = Stage('panel', WIDTH, HEIGHT)                       # a still: the scene alone
VERTICAL = Stage('vertical', WIDTH, 1920)                   # the scene on top, the platform's edge below
WIDE = Stage('wide', 2276, HEIGHT, x=598, video=(1920, 1080))   # 16:9, more commuters either side
STAGES = {s.name: s for s in (PANEL, VERTICAL, WIDE)}


class StripError(Exception):
    """A strip script that cannot be drawn: says which line and why."""


class Part:
    """An SVG fragment and the definitions it uses, kept by id so each is written once."""

    def __init__(self, body='', defs=None):
        self.body = body
        self.defs = dict(defs or {})
        self.keep_clear = []     # (name, box) no bubble may cover


def esc(text):
    return text.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')


def slug(name):
    """A name as an id: "SUBWAY STATION" -> "subway-station"."""
    return '-'.join(''.join(c if c.isalnum() else ' ' for c in name.lower()).split())


def num(x):
    """A coordinate as SVG text: whole numbers without a decimal point."""
    x = round(x, 2)
    return str(int(x)) if x == int(x) else str(x)
