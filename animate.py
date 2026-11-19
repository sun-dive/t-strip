"""Animates a strip: the kit draws every frame, and the cast's Morse is the sound.

    python3 t-strip/animate.py t-strip/example/strip.txt                 every scene, vertical: strip.mp4
    python3 t-strip/animate.py t-strip/example/strip.txt wide            every scene, 16:9: strip-wide.mp4
    python3 t-strip/animate.py t-strip/example/strip.txt 1 [wide]        one scene: image-1.mp4 (image-1-wide.mp4)

The vertical video is 1080 x 1920: the scene on top, the platform running down to the yellow line and the track pit.
The wide one is 1920 x 1080: the scene in the middle, more commuters either side. What happens when is timeline.py's;
the stages are parts.py's.
"""
import math
import os
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import fonts                          # noqa: E402
from build import render              # noqa: E402
from parts import STAGES, VERTICAL, StripError   # noqa: E402
from strip import read                # noqa: E402
from timeline import FPS, play        # noqa: E402
import voices                         # noqa: E402


def animate(strip, images, out, stage=VERTICAL):
    """The scenes played through as one video with one soundtrack: each scene starts where the last one ends. A
    single scene stands alone, with a look at its start and a hold at its end."""
    scenes, length = play(images)
    plans = [plan for image, plan, start in scenes]
    starts = [start for image, plan, start in scenes]
    frames = int(math.ceil(length * FPS))
    width, height = stage.video
    with tempfile.TemporaryDirectory() as folder:
        svgs = []
        for n in range(frames):
            t = n / FPS
            k = max(i for i, s in enumerate(starts) if s <= t)
            svg, _ = render(strip, images[k], plans[k].frame(t - starts[k]), stage)
            name = os.path.join(folder, f'{n:05d}.svg')
            with open(name, 'w', encoding='utf-8') as f:
                f.write(svg)
            svgs.append(name)

        env = fonts.environment()

        def draw(name):
            subprocess.run(['rsvg-convert', '-w', str(width), '-h', str(height), '-o', name[:-4] + '.png', name],
                           check=True, env=env)

        with ThreadPoolExecutor(os.cpu_count()) as pool:
            list(pool.map(draw, svgs))
        sound = os.path.join(folder, 'voices.wav')
        voices.write_wav(sound, [(start + at, tones) for start, p in zip(starts, plans) for at, tones in p.sounds],
                         frames / FPS)
        subprocess.run(['ffmpeg', '-v', 'error', '-y', '-framerate', str(FPS), '-i', os.path.join(folder, '%05d.png'),
                        '-i', sound, '-c:v', 'libx264', '-crf', '18', '-pix_fmt', 'yuv420p', '-c:a', 'aac',
                        '-b:a', '192k', out], check=True)
    return length, frames


def main(path, args):
    strip = read(path)
    folder = os.path.dirname(os.path.abspath(path))
    number = next((int(a) for a in args if a.isdigit()), None)
    names = [a for a in args if not a.isdigit()]
    if any(n not in STAGES or n == 'panel' for n in names):
        raise StripError(f'animate takes a scene number and "wide"; not {" ".join(names)}')
    stage = STAGES[names[0]] if names else VERTICAL
    images = [im for im in strip.images if number is None or im.number == number]
    if not images:
        raise StripError(f'{path}: no image {number}')
    name = f'image-{number}' if number else 'strip'
    out = os.path.join(folder, name + ('' if stage is VERTICAL else f'-{stage.name}') + '.mp4')
    length, frames = animate(strip, images, out, stage)
    print(f'{out}: {length:.1f} s, {frames} frames, {stage.video[0]} x {stage.video[1]}')


if __name__ == '__main__':
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    try:
        main(sys.argv[1], sys.argv[2:])
    except StripError as e:
        sys.exit(str(e))
