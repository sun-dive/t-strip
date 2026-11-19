"""A strip's dialogue as a caption file, timed to its video: each line from the moment its bubble pops.

    python3 t-strip/captions.py t-strip/example/strip.txt

Writes strip.srt beside the script (SubRip, plain UTF-8: what YouTube takes as a caption track with timing). The
vertical and wide videos share one timing, so one file serves both. Each caption names its speaker, as the soundtrack
is Morse: a caption shows from its bubble's pop until the next line pops, or LINGER seconds after its last tone.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from parts import StripError          # noqa: E402
from strip import read                # noqa: E402
from timeline import play             # noqa: E402

LINGER = 1.0


def lines(strip):
    """(start, end, speaker, words) for every line said, in the strip's time."""
    scenes, length = play(strip.images)
    said = [(start + b.start, start + b.end, b.who.kind.caption, b.value.replace(' / ', ' '))
            for image, plan, start in scenes for b in plan.beats if b.kind == 'say']
    out = []
    for i, (pop, voice_end, who, words) in enumerate(said):
        following = said[i + 1][0] if i + 1 < len(said) else length
        out.append((pop, min(following, voice_end + LINGER), who, words))
    return out


def stamp(t):
    ms = round(t * 1000)
    return f'{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}'


def srt(strip):
    return '\n'.join(f'{n}\n{stamp(a)} --> {stamp(b)}\n{who}: {words}\n'
                     for n, (a, b, who, words) in enumerate(lines(strip), 1))


if __name__ == '__main__':
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    try:
        strip = read(sys.argv[1])
        out = os.path.join(os.path.dirname(os.path.abspath(sys.argv[1])), 'strip.srt')
        with open(out, 'w', encoding='utf-8') as f:
            f.write(srt(strip))
        print(out)
    except StripError as e:
        sys.exit(str(e))
