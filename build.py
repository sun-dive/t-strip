"""Builds a strip's images from its strip script.

    python3 t-strip/build.py t-strip/example/strip.txt

Writes image-1.svg, image-2.svg ... beside the script, and a half-size image-N-preview.png of each. Each image is
its scene's last moment, at rest (timeline.py).
"""
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import fonts                         # noqa: E402
from bubbles import lay_out          # noqa: E402
from parts import HEIGHT, PANEL, SPOTS, WIDTH, StripError   # noqa: E402
from strip import read               # noqa: E402
from timeline import Plan            # noqa: E402


def render(strip, image, frame, stage=PANEL):
    """One moment of an image as SVG text, and the box each bubble covers (for the checks).

    frame (timeline.Frame): the set's words now (`slots`), `zoom` (the camera, 1 = still), `bubbles` (each bubble's
    size, in the order said: None not yet shown, 1 full size), `poses` (one per character, in cast order), `lights`.
    stage (parts.Stage): the frame the scene is drawn in; the set is drawn to all of it, the scene placed in it.
    """
    place = image.set.furniture(frame.slots, stage)
    parts = [place, image.set.crowd(frame.slots, frame.lights, stage)]
    parts += [who.draw(SPOTS[spot], frame.poses[i]) for i, (who, spot) in enumerate(image.cast)]
    spot_of = {id(who): spot for who, spot in image.cast}
    speeches = [(who, spot_of[id(who)], SPOTS[spot_of[id(who)]], words) for who, words in image.speeches]
    bubbles = lay_out(speeches, place.keep_clear, image.set.top)
    for i, (part, box) in enumerate(bubbles):
        size = frame.bubbles[i]
        if size is None:
            continue
        if size != 1:
            tx, ty = part.tip
            part.body = (f'  <g transform="translate({tx} {ty}) scale({size:.4f}) translate({-tx} {-ty})">\n'
                         f'{part.body}\n  </g>')
        parts.append(part)
    if frame.tag:
        parts.append(strip.library.brand.tag(*frame.tag))
    defs = {}
    for part in parts:
        for key, value in part.defs.items():
            defs.setdefault(key, value)
    w, h = stage.width, stage.height
    svg = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">',
           f'  <!-- Strip {strip.number} "{strip.title}", image {image.number}, {stage.name}. Built by the kit from the '
           f'strip script: change the script, not this file. -->',
           '  <defs>']
    svg += ['    ' + d for d in defs.values()]
    svg += ['  </defs>', '']
    zoom = frame.zoom                      # the camera creeps in on the scene's middle
    cx, cy = stage.x + WIDTH / 2, HEIGHT / 2
    if zoom != 1:
        svg.append(f'  <g transform="translate({cx} {cy}) scale({zoom:.5f}) translate({-cx} {-cy})">')
    svg.append(place.backdrop)
    if stage.x:
        svg.append(f'  <g transform="translate({stage.x} 0)">')
    svg += [part.body for part in parts if part.body]
    if stage.x:
        svg.append('  </g>')
    if zoom != 1:
        svg.append('  </g>')
    svg += ['</svg>', '']
    return '\n'.join(svg), [box for part, box in bubbles]


def build(path, preview=True):
    strip = read(path)
    folder = os.path.dirname(os.path.abspath(path))
    written = []
    for image in strip.images:
        svg, _ = render(strip, image, Plan(image).frame(0, still=True))
        out = os.path.join(folder, f'image-{image.number}.svg')
        with open(out, 'w', encoding='utf-8') as f:
            f.write(svg)
        written.append(out)
        if preview:
            png = os.path.join(folder, f'image-{image.number}-preview.png')
            subprocess.run(['rsvg-convert', '-w', str(WIDTH // 2), '-o', png, out], check=True, env=fonts.environment())
            written.append(png)
    return written


if __name__ == '__main__':
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    try:
        for name in build(sys.argv[1]):
            print(name)
    except StripError as e:
        sys.exit(str(e))
