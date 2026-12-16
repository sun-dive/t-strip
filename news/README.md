# news

Daily news videos in the style of a TV report: a cartoon presenter speaks a script, her lips follow the words, and
graphics sweep in and out as she says what they show. From one day's facts and dialogue it makes a landscape video
(2560 x 1440) and a Short (1080 x 1920, a square picture above large captions, its last frame flowing into its first
so it loops). Everything is timed from the speech: change a line and every graphic moves with it.

Made for a daily report on the cryptocurrency that rose most, compared with BTC, BSV and WAXP; the graphics and
their wording are that report's.

## Dependencies

| Install | What it is for |
|---|---|
| Python 3.11 or later, with numpy, PyTorch and [Kokoro](https://github.com/hexgrad/kokoro) (and soundfile) | the voice, the mouth, the graphics |
| `rsvg-convert` (librsvg) | draws the text |
| `ffmpeg`, with libx264, AAC and FFV1 | every clip and the videos |

Its fonts are in `fonts/`, with their licences; the graphics draw with no others, but for a character they lack (a
coin's Chinese name), which the computer's own Noto Sans CJK SC draws.

## A channel

The kit is the code; a channel is a folder of its own, kept wherever its owner likes:

| In the channel's folder | What it is |
|---|---|
| `channel.json` | the channel's assets and fixed times (below); paths in it are this folder's |
| `channel-short.json` | what differs for the Short (`--format short`); a setting given as `null` is left out |
| the presenter | her clips on green (each starting and ending in the same pose, though she may stand further to one side in some: each is lined up by her face), her mouth-shape clips, and `avatar.json` |
| `<day>/facts.json` | the day's coin: name, ticker, price, 24-hour change, the comparison coins' prices, markets |
| `<day>/dialogue.txt`, `dialogue-short.txt` | what she says, a paragraph per line or group of lines |
| `<day>/chart.png`, `icon.png` | the coin page's screenshot (the background) and the coin's icon |

The kit finds the channel's folder by looking upward from the day's folder for `channel.json`.

`channel.json` names: the frame `size`; the voice (`voice`, a Kokoro voice, and `kokoro`, where its model is kept);
how words are said (`say`, e.g. `{"WAXP": "Wax P"}`, or a word's exact sounds, `{"Ethereum":
"[Ethereum](/iːθˈɪəɹiəm/)"}`); the words heard and found right as Kokoro says them (`checked`, so `words.py` no
longer lists them); text shown in the captions but never said (`unsaid`, a regular expression: with
`"\\s*\\([A-Z]{2,}\\)"`, an abbreviation in brackets, "intellectual property (IP)" is said "intellectual property",
and `plan` lists what it left unsaid); the gap between lines; the presenter (`avatar`, her `clips`
with each one's measured green, where she stands, her `moves`, and a `margin` of room at her sides, in the clips'
pixels, for a hand reaching past a clip's edge once it is lined up); the icon, logo, lower third, figures bar, coins,
filler footage, music and end card; the `uploads` folder; the `thumbnail`: when its frame is taken (`during`: "lower
third", while the lower third is all the way up, or "gain", while she says the coin's gain) and the `name` its file
ends in.

`avatar.json` describes the presenter, in the pixels of her clips' first frame:

    {"size": [W, H], "face": [x0, y0, x1, y1], "eyes": [x0, y0, x1, y1], "mouth": [cx, cy, rx, ry, soft],
     "shapes": {"closed": ["shapes.mp4", "shapes-track.json", 44], ...},
     "clips": {"standing.mp4": {"blinks": [[80, 92]], "hand": []}, ...}}

`face` is the box of her upper face that `track.py` follows; `eyes` the band across her eyes, below the brows;
`mouth` the ellipse over her lower face through which the mouth shapes are blended; each shape a frame of a
mouth-shape clip, with that clip's track. `clips` is written by `poses.py`: for each of her clips, the frames in which
she blinks and in which a hand is out, so the thumbnail can be taken with her eyes open.

## A day

    python3 news/words.py        <channel>/days/<date>                  # the words Kokoro must guess, to listen to
    python3 news/build.py plan   <channel>/days/<date>                  # speak, time, write timeline.json
    python3 news/build.py render <channel>/days/<date>                  # the landscape video
    python3 news/build.py plan   <channel>/days/<date> --format short
    python3 news/build.py render <channel>/days/<date> --format short   # the Short

`plan` speaks each paragraph with Kokoro (a paragraph is spoken again only when its text changes) and writes
`timeline.json`: every layer with its in and out times. `render` makes the video from `timeline.json` alone, redrawing
only the layers whose times, inputs or scripts changed, and links it into the upload folder as
`<TICKER>-<date>-long.mp4` (or `-short.mp4`), with a thumbnail where the channel asks for one.

## The scripts

| Script | What it makes |
|---|---|
| `build.py` | the timeline, and the video from it |
| `speak.py` | a line spoken by Kokoro, with each sound's and word's time |
| `words.py` | the day's words Kokoro may say wrong (not in its dictionary, or in capitals), each spoken alone, to hear before the build |
| `track.py` | the presenter's face, followed through a clip |
| `mouth.py` | mouth shapes laid on a clip, timed to the speech |
| `present.py` | the presenter as one transparent layer: her clips end to end, her mouth on, the green keyed out |
| `lowerthird.py` | the lower third: "<coin> BREAKING NEWS" and a second line |
| `figures.py` | the figures bar: each price comes out of a slanted gold line as she says it (`prices.py` writes the prices) |
| `spin.py` | the comparison coins, spinning |
| `ending.py` | the orange V wipe and the end card |
| `captions.py` | large captions, the word being said lit |
| `poses.py` | the frames of each presenter clip in which she blinks, or has a hand out (run once per clip) |

Each writes a transparent layer, lossless (FFV1 with its alpha), that `build.py` lays over the others.
