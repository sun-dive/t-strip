"""A change to the kit that should change no picture and no sound: every frame of a strip's videos, rendered by the
kit at a git revision and by the kit now, compared pixel by pixel; its stills too; its soundtrack and captions byte
for byte.

    python3 t-strip/test/check_frames.py REVISION t-strip/example/strip.txt [more strip scripts]

REVISION is one of the kit's own repository. A strip script in that repository is read by each side as its own copy
(the one at the revision, the one now), so a script may gain lines the old kit never read; a strip kept anywhere else
is read as it is now by both. The revision is checked out in a temporary git worktree, removed afterwards. Where a
frame differs, the worst one is saved beside the script as compare-frames-<stage>.png: before, after, and the
difference eight times brighter.
"""
import os
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.realpath(__file__))
KIT = os.path.dirname(HERE)
ROOT = subprocess.run(['git', '-C', KIT, 'rev-parse', '--show-toplevel'], capture_output=True, text=True,
                      check=True).stdout.strip()                    # the kit's own repository
KIT_IN_ROOT = os.path.relpath(KIT, ROOT)                            # '.' when the kit is the repository

EXPORT = r'''
import math, os, sys
kit, script, out = sys.argv[1:4]
sys.path.insert(0, kit)
from build import render
from parts import STAGES
from strip import read
from timeline import FPS, Plan, play
import captions, fonts, voices
strip = read(script)
os.makedirs(out)
if hasattr(fonts, 'config'):
    fonts.config(os.path.join(out, 'fonts.conf'))
scenes, length = play(strip.images)
frames = int(math.ceil(length * FPS))
starts = [s for im, p, s in scenes]
for name in ('vertical', 'wide'):
    os.makedirs(os.path.join(out, name))
    for n in range(frames):
        t = n / FPS
        k = max(i for i, s in enumerate(starts) if s <= t)
        image, plan, start = scenes[k]
        with open(os.path.join(out, name, f'{n:05d}.svg'), 'w') as f:
            f.write(render(strip, image, plan.frame(t - start), STAGES[name])[0])
os.makedirs(os.path.join(out, 'still'))
for image in strip.images:
    for name in ('panel', 'vertical', 'wide'):
        with open(os.path.join(out, 'still', f'{name}-{image.number}.svg'), 'w') as f:
            f.write(render(strip, image, Plan(image).frame(0, still=True), STAGES[name])[0])
voices.write_wav(os.path.join(out, 'voices.wav'),
                 [(s + at, tones) for im, p, s in scenes for at, tones in p.sounds], frames / FPS)
with open(os.path.join(out, 'strip.srt'), 'w') as f:
    f.write(captions.srt(strip))
'''
VIDEO = {'vertical': (1080, 1920), 'wide': (1920, 1080)}


def export(kit, script, out):
    subprocess.run([sys.executable, '-c', EXPORT, kit, script, out], check=True)


def png(svg, size):
    """An SVG drawn as its kit draws it: with that kit's own fonts, if it has them."""
    cmd = ['rsvg-convert'] + (['-w', str(size[0]), '-h', str(size[1])] if size else []) + [svg]
    conf = os.path.join(os.path.dirname(os.path.dirname(svg)), 'fonts.conf')
    env = dict(os.environ, FONTCONFIG_FILE=conf) if os.path.exists(conf) else None
    return subprocess.run(cmd, capture_output=True, check=True, env=env).stdout


def pixels(data):
    return subprocess.run(['ffmpeg', '-v', 'error', '-i', '-', '-f', 'rawvideo', '-pix_fmt', 'rgba', '-'],
                          input=data, capture_output=True, check=True).stdout


def differ(a, b):
    """(pixels that differ, the largest difference in any channel) between two PNGs of one size."""
    pa, pb = pixels(a), pixels(b)
    if len(pa) != len(pb):
        return -1, 255
    count, worst = 0, 0
    for i in range(0, len(pa), 4):
        if pa[i:i + 4] != pb[i:i + 4]:
            count += 1
            worst = max(worst, *(abs(x - y) for x, y in zip(pa[i:i + 4], pb[i:i + 4])))
    return count, worst


def compare(pairs, size):
    """pairs: (name, old svg, new svg). Returns [(name, pixels, worst, old png, new png)] for those that differ."""
    def one(pair):
        name, old, new = pair
        a, b = png(old, size), png(new, size)
        if a == b:
            return None
        count, worst = differ(a, b)
        return name, count, worst, a, b
    with ThreadPoolExecutor(os.cpu_count()) as pool:
        return [r for r in pool.map(one, pairs) if r]


def picture(a, b, path):
    """before | after | the difference, eight times brighter."""
    with tempfile.TemporaryDirectory() as folder:
        pa, pb = os.path.join(folder, 'a.png'), os.path.join(folder, 'b.png')
        open(pa, 'wb').write(a)
        open(pb, 'wb').write(b)
        subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', pa, '-i', pb, '-filter_complex',
                        '[0:v]format=rgba[x];[1:v]format=rgba[y];[x]split[x1][x2];[y]split[y1][y2];'
                        '[x1][y1]blend=all_mode=difference,lutrgb=r=val*8:g=val*8:b=val*8,format=rgba[d];'
                        '[x2][y2][d]hstack=3', path], check=True)


def check(rev, script, work):
    path = os.path.realpath(script)
    inside = not os.path.relpath(path, ROOT).startswith('..')
    rel = os.path.relpath(path)
    key = rel.replace('/', '-').replace('.', '_')
    old, new = os.path.join(work, 'old-' + key), os.path.join(work, 'new-' + key)
    export(os.path.join(work, 'tree', KIT_IN_ROOT), os.path.join(work, 'tree', os.path.relpath(path, ROOT)) if inside
           else path, old)
    export(KIT, path, new)
    folder = os.path.dirname(path)
    failed = False
    for stage in ('vertical', 'wide'):
        a, b = sorted(os.listdir(os.path.join(old, stage))), sorted(os.listdir(os.path.join(new, stage)))
        if a != b:
            print(f'DIFFERENT: {rel} {stage}: {len(a)} frames before, {len(b)} now')
            failed = True
            continue
        found = compare([(n, os.path.join(old, stage, n), os.path.join(new, stage, n)) for n in a], VIDEO[stage])
        if found:
            failed = True
            worst = max(found, key=lambda r: (r[2], r[1]))
            frames = ', '.join(f'{int(r[0][:5])}' for r in found[:12]) + (' ...' if len(found) > 12 else '')
            out = os.path.join(folder, f'compare-frames-{stage}.png')
            picture(worst[3], worst[4], out)
            print(f'DIFFERENT: {rel} {stage}: {len(found)} of {len(a)} frames ({frames}); the worst, frame '
                  f'{int(worst[0][:5])}: {worst[1]} pixels, by up to {worst[2]} of 255 ({os.path.relpath(out)})')
        else:
            print(f'same: {rel} {stage}: all {len(a)} frames, pixel for pixel')
    stills = sorted(os.listdir(os.path.join(old, 'still')))
    found = compare([(n, os.path.join(old, 'still', n), os.path.join(new, 'still', n)) for n in stills], None)
    for name, count, worst, _, _ in found:
        print(f'DIFFERENT: {rel} still {name[:-4]}: {count} pixels, by up to {worst} of 255')
    if not found:
        print(f'same: {rel}: all {len(stills)} stills (panel, vertical, wide), pixel for pixel')
    failed |= bool(found)
    for name in ('voices.wav', 'strip.srt'):
        a, b = open(os.path.join(old, name), 'rb').read(), open(os.path.join(new, name), 'rb').read()
        print(f'{"same" if a == b else "DIFFERENT"}: {rel} {name} ({len(a)} bytes before, {len(b)} now)')
        failed |= a != b
    return failed


def main(rev, scripts):
    with tempfile.TemporaryDirectory() as work:
        tree = os.path.join(work, 'tree')
        subprocess.run(['git', '-C', ROOT, 'worktree', 'add', '--detach', '-q', tree, rev], check=True)
        try:
            failed = False
            for script in scripts:
                failed |= check(rev, script, work)
        finally:
            subprocess.run(['git', '-C', ROOT, 'worktree', 'remove', '--force', tree], check=True)
    if failed:
        sys.exit('FAIL: see above')
    print(f'PASS: every frame, still, sound and caption as at {rev}')


if __name__ == '__main__':
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2:])
