---
name: t-strip
description: Turn an idea into a short animated comic strip - a strip script, its stills, a vertical (1080x1920) and a wide (1920x1080) video with Morse-code voices, captions, and any frame as a picture for a shirt or thumbnail. Characters, sets and the brand come from asset packs, kept apart from the code. Use when writing, building or checking a strip, or making a character, set or brand pack.
---

# t-strip

A strip is a plain-text strip script, and the kit builds everything from it: its stills, its videos with their
sound, its captions, any frame as a picture. The kit draws nothing itself. Every character, set and brand comes from
an asset pack, as a game engine's sprites and sounds do, and the kit moves, swaps and shows their parts.

Needs: Python 3.11 or later (its standard library only), `rsvg-convert` (librsvg) and `ffmpeg`; `node` for the QR
check.

## From an idea to a video
`t-strip/example/strip.txt` is a whole strip, two stick figures at a subway station, using the kit's own packs
(`t-strip/packs/station/`, `t-strip/packs/example/`).

1. Read the packs the strip will use: the kit's own in `t-strip/packs/` and any other. Each `character.toml` and
   `set.toml` lists the words a strip can use for it: faces, props, actions, the set's own lines.
2. Write `strip.txt` in a folder of its own, in the strip-script words (`strip.py` lists them): its PACK lines, then
   each IMAGE (scene) with its set and cast, then its beats in order: lines said, faces, actions, a clock or board
   changing, the brand's TAG.
3. Show the dialogue and the beats, scene by scene, before building anything.
4. Stills: `python3 t-strip/build.py path/to/strip.txt` writes `image-N.svg` beside it, each scene's last moment, and a
   half-size `image-N-preview.png`. Look at them.
5. Videos: `python3 t-strip/animate.py path/to/strip.txt` writes `strip.mp4`, every scene played through, vertical;
   add `wide` for `strip-wide.mp4`, 16:9; add a scene number for that scene alone (`image-N.mp4`).
6. Captions: `python3 t-strip/captions.py path/to/strip.txt` writes `strip.srt`, each line from its bubble's pop.
7. A frame as a picture: `python3 t-strip/frame.py path/to/strip.txt SECONDS [wide]` writes `frame-SECONDSs.svg` and a
   PNG four times the video's size.

A script the kit can't draw stops the build with its line number and the reason. Fix the script or the pack; never
edit a built file by hand.

## The frame
- A scene is 1080 x 1280, the floor at y 1050, two spots to stand on: left (x 250) and right (x 860).
- Stages: the panel (the scene alone, for stills), vertical (1080 x 1920: the scene on top, the set's backdrop
  below), wide (2276 x 1280 drawn, 1920 x 1080 video: the scene in the middle, more of the set either side).

## Asset packs
A pack is a folder; a strip names its packs with PACK lines (a kit pack by name, any other by its path from the
strip script):

    characters/<name>/character.toml, character.svg
    sets/<name>/set.toml, scene.svg, backdrop-panel.svg, backdrop-vertical.svg, backdrop-wide.svg
    brand/brand.toml, brand.svg              at most one brand among a strip's packs
    fonts/*.ttf                              the fonts its drawings name, with their licences

The kit draws and measures text only with the packs' fonts, never the computer's, so a strip looks the same
everywhere: a drawing names a font by its family, first in its font-family list. Drawings are plain SVG, made in any
editor. A part is an element with an id: the `.toml` names the parts and says what each does. A part's `display` is
ignored, so a part can be hidden in the editor and still be shown when a strip calls for it. Anything referred to by
id (`url(#id)`, `href="#id"`) goes in `<defs>`. A part that slides moves its shapes by their own coordinates, a
curve by a transform.

### A character: character.toml
- `name` (what a strip calls it, in capitals), `caption` (what its captions call it), `origin` (the point of
  character.svg standing on its spot, on the floor), `must_show_face` (a strip must give it a face).
- `[bubble]`: `style` "round" or "square", `font`, `ink`, `fill`, `edge`, `line` (round: a line inside along the top),
  `above` (px above the floor its bubbles end), `aim` (x from its spot their tails point at).
- `[voice]`: `style` "morse" (`unit`, `pitch`) or "two-tone" (`unit`, `high` for a dot, `low` for a dash), and
  `gain`, `release` (voices.py says how each is timed).
- `[faces]` word = part, one shown at a time; `[same]` word = word, other words for a face; `[props]` word = part,
  what it can hold; `[extras]` word = part, what it can have; `[speaking]` part = part, shown in place of the first
  while its voice sounds.
- `[rig]`, the parts that move: `rise` (off its feet), `feet` [left, right], `head` turning about `neck`, `face`
  (bows), `look` sliding `look_by` px the way it faces, `eyes` [circles that blink], `arm` turning about `shoulder`,
  `reach` (a line from the shoulder to the hand), `hand` (where it rests), `held` (the part in the hand), `other_arm`
  turning about `other_shoulder`. A character with no `[rig]` keeps still.
- `[motion]`: how far and how fast it breathes, drifts, talks (bob, nod, wave, swing), listens (tilt, wobble) and
  walks (stride, step, bob, nod, swing, wave).
- `[moves]` word = "walk in", said as it is placed.
- `[actions."words"]`: `move` and `takes` (seconds). "walk to" (`to` a character, stopping `beside` px from its
  spot); "turn to" (`to`); "scan" (`to`, its `point`, the `hand` offset from it, `reach` seconds, `show` {part = part}
  turned round, a `flash` part at `flash_at` for `flash_for`, a `sound`); "scroll" (the `hand` held close, `bow`,
  `drop`, a `glow` part at `glow_by`, a `screen` part scrolling `rows` px apart at `speed` px a second, `ease`).
- `[points]` name = {`at` [x, y], `on` part}: what others reach for. `[qr]` `codes` = [parts]: boxes the kit fills
  with a QR code to the brand's site. `[sounds.name]`: `tones` [[start, length, pitch]], `gain`, `release`.

### A set: set.toml
- `name`, `scene` (its furniture, drawn in the scene), `bubbles_below` (no bubble above this), `[backdrops]` stage =
  file, each drawn to that stage's whole size.
- `[words.WORD]`, the strip-script words it takes, each a `kind`: "text" (a `part`, its `width`), "board" (`lines` of
  [left part, right part], their `width` and `gap`), "clock" (a `part`, its `hour` and `minute` hands turning about
  `centre`), "crowd" (a `figure` and its `light` in scene.svg's defs, its `feet`, `scale`, `places` and `sides`
  [[x, opacity]]). A `keep_clear` box (left, top, right, bottom) is one no bubble may cover. A board line and a clock
  can change during a scene.

### A brand: brand.toml
- `name`, `site` (where every QR code goes), `[tag]` `part` (in brand.svg, drawn where it hangs in the scene) and
  `pivot` (it pops in from there and swings about it).

## Rules
- A change to a pack changes every strip that uses it: rebuild them and look before keeping the change.
- No em dashes in any words on an image.

## Checks
- `python3 t-strip/test/check_voices.py`: each voice style is timed as written, and says each whole line.
- `python3 t-strip/test/check_qr.py`: a drawn QR code scans back to its text (jsQR 1.4.0, in `t-strip/test/vendor/`).
- `python3 t-strip/test/check_frames.py REVISION path/to/strip.txt ...`: for a change to the kit that should change no
  picture: every frame of the strip's videos, its stills, its sound and captions, against the kit at a git revision.
