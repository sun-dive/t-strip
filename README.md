# t-strip

Turns a plain-text strip script into a short animated comic strip: its stills, a vertical (1080 x 1920) and a wide
(1920 x 1080) video with the characters speaking in Morse code, a caption file, and any frame as a large picture for
a shirt or a thumbnail.

The kit is an engine. Characters, sets and the brand come from asset packs: SVG drawings made in any editor, each
with a short `.toml` file saying which part does what. The kit moves, swaps and shows those parts, lays out the
speech bubbles and plays the voices. `SKILL.md` describes the strip script and the packs. An AI agent such as Claude
Code can read it and turn an idea into a strip; a strip script can also be written by hand.

## Dependencies

| Install | What it is for | |
|---|---|---|
| Python 3.11 or later | runs the kit, with its standard library only | required |
| `rsvg-convert` (librsvg) | draws each frame | required |
| `ffmpeg`, with libx264 and AAC | makes the video and its sound | required |
| Node.js | the QR check only | optional |
| git | the frame-by-frame check only | optional |

Fonts need no installing: each pack carries its own, and the kit draws with no others.

The news-video kit in `news/` needs more (numpy, PyTorch, Kokoro): see `news/README.md`.

- Debian, Ubuntu: `sudo apt install python3 librsvg2-bin ffmpeg`
- Arch: `sudo pacman -S python librsvg ffmpeg`
- macOS (Homebrew): `brew install python librsvg ffmpeg`
- Fedora: its own `ffmpeg-free` has no libx264; use the `ffmpeg` package from RPM Fusion.

## Try it

Every command here runs from the folder that holds `t-strip/`.

    git clone https://github.com/sun-dive/t-strip.git
    python3 t-strip/build.py t-strip/example/strip.txt
    python3 t-strip/animate.py t-strip/example/strip.txt

The example strip, two stick figures at a subway station, builds its two stills and a 40-second vertical video
(`strip.mp4`) in `t-strip/example/`. Its script, `t-strip/example/strip.txt`, is the quickest way to see the
strip-script words in use, and its packs, `t-strip/packs/station/` and `t-strip/packs/example/`, the quickest way to
see how a character, a set and a brand are drawn and described.

## Making a strip

    python3 t-strip/build.py path/to/strip.txt              the stills
    python3 t-strip/animate.py path/to/strip.txt            the vertical video
    python3 t-strip/animate.py path/to/strip.txt wide       the wide video
    python3 t-strip/captions.py path/to/strip.txt           the captions
    python3 t-strip/frame.py path/to/strip.txt 30           the frame at 30 seconds, as SVG and a large PNG

Everything is written beside the strip script. `SKILL.md` has the whole process, the strip script's words and the
asset packs' format.

## Licence

MIT, for the kit's code, its example packs and its example strip: see `LICENSE`. The parts the kit carries from
others, and their licences, are listed in `NOTICE`.
