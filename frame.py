"""One moment of a strip's video, drawn as SVG (sharp at any size) and as a large PNG: for a shirt, a thumbnail.

    python3 t-strip/frame.py t-strip/example/strip.txt 30            the vertical video at 30 s
    python3 t-strip/frame.py t-strip/example/strip.txt 30 wide       the wide one

Writes frame-30s.svg and frame-30s.png (4 times the video's size) beside the script. The moment is the same one the
video shows at that time: the strip played through, as animate.py plays it.
"""
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import fonts                          # noqa: E402
from build import render              # noqa: E402
from parts import STAGES, VERTICAL, StripError   # noqa: E402
from strip import read                # noqa: E402
from timeline import play             # noqa: E402

SCALE = 4                   # the PNG's size, in video widths


def moment(strip, t, stage=VERTICAL):
    """The SVG of the strip played through at time t, and which scene it falls in."""
    scenes, _ = play(strip.images)
    for image, plan, start in scenes:
        if t < start + plan.length or image is scenes[-1][0]:
            return render(strip, image, plan.frame(t - start), stage)[0], image.number


def main(path, args):
    strip = read(path)
    seconds = float(args[0])
    stage = STAGES[args[1]] if len(args) > 1 else VERTICAL
    svg, scene = moment(strip, seconds, stage)
    folder = os.path.dirname(os.path.abspath(path))
    name = os.path.join(folder, f'frame-{seconds:g}s' + ('' if stage is VERTICAL else f'-{stage.name}'))
    with open(name + '.svg', 'w', encoding='utf-8') as f:
        f.write(svg)
    width, height = stage.video
    subprocess.run(['rsvg-convert', '-w', str(width * SCALE), '-h', str(height * SCALE), '-o', name + '.png',
                    name + '.svg'], check=True, env=fonts.environment())
    print(f'{name}.svg and .png: scene {scene}, {width * SCALE} x {height * SCALE} px')


if __name__ == '__main__':
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    try:
        main(sys.argv[1], sys.argv[2:])
    except StripError as e:
        sys.exit(str(e))
