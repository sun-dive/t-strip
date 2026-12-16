"""Build a day's video: speak its dialogue, time every piece from her words, render.

usage: python3 news/build.py plan <day dir> [--format short] [--waxp-usd P]
       python3 news/build.py render <day dir> [--format short]

plan speaks the day's dialogue (paragraphs separated by blank lines) a paragraph at a time and writes timeline.json:
every layer with its in and out times. render makes the video from timeline.json alone, so a time changed there is a
time changed in the video, and links it into the day's upload folder as uploads/<date>/<TICKER>-<date>-long.mp4
(or -short.mp4), with a thumbnail where the channel asks for one (a frame of the video, 1280 wide at most).

The channel's own folder holds what is the channel's: channel.json (its assets, fixed times, how words are said;
paths in it are the channel folder's), the presenter it names (her clips and avatar.json), and the days. It is the
nearest folder above <day dir> holding a channel.json. --format short reads channel-short.json over it (only what
differs: the Short's dialogue file, build folder, sizes, captions; a setting given as null is left out). The day's
facts are in <day>/facts.json. A price with no fact (WAXP before the gather script fetched it) is given by
--waxp-usd, its dollar price. Runs with a Python that has numpy, torch and Kokoro (see README.md).

The cues, from the dialogue:
- the lines follow one another, a fixed gap from one line's last word to the next line's first;
- the lower third and the big icon stay until she has said the line they repeat (the one with the coin's gain);
- the coin's logo stays at the top left throughout;
- the price line is the one holding all three prices as prices.py writes them; each price comes out of the figures
  bar's line as she starts saying it;
- the comparison coins unroll as she first names one of them (the word set in channel.json, "BTC") after the line
  the lower third repeats, and fold away as she finishes the price line;
- the description is the paragraphs after the price line, up to the markets line (the first holding one of the
  phrases set in channel.json: "is traded on", "is listed on", ...); the launch fades in as she starts that line;
- the orange end comes as her last word ends, and the video ends the card's length after. With no card (the Short)
  the video ends a moment after her last word, its last frame as its first (she stands in the same pose, nothing
  else on screen but the chart and the logo), so it plays on into itself.
Her moves: the opening move set in channel.json first (a wave; in the Short, no greeting); a gesture toward each
thing as it appears (the coins, the figures bar, the launch), her hand out a moment after it does; gestures left and right in turn through the description; standing between, each
standing clip slowed or sped (0.75 to 1.5 times) so the next move lands on time.
Captions (the Short): the words as written, a few at a time below the picture, the word being said lit.
Text the channel names as unsaid (channel.json's "unsaid", a regular expression, such as one for an abbreviation in
brackets: "intellectual property (IP)") is shown, never said: left out of her speech, kept in the captions on the word
before it.
The thumbnail: a frame at random, seeded by the date and coin, from the stretch channel.json names (while the lower third is
all the way up, or while she says the coin's gain), before the big icon goes; her eyes open and, if any frame there
has it, her hand out, as avatar.json's "clips" lists them (poses.py measures them).
"""
import hashlib, json, os, random, re, subprocess, sys
import numpy as np

from lowerthird import UP              # how long the lower third takes to come all the way up
from prices import price
from spin import ROLL                  # how long the coins take to unroll, and to fold away

CODE = os.path.dirname(os.path.abspath(__file__))
CHANNEL = None                         # the channel's folder (see channel_of)
PY = sys.executable
FPS = 24
CLIP = 122 / FPS                       # every presenter clip's length
SHORTEST = 92                          # frames: the shortest a standing clip may be squeezed to (0.75 of it)


def channel_of(day):
    """The nearest folder above day holding a channel.json."""
    d = os.path.abspath(day)
    while d != os.path.dirname(d):
        d = os.path.dirname(d)
        if os.path.isfile(os.path.join(d, 'channel.json')):
            return d
    sys.exit(f'no channel.json in any folder above {day}')


def path(p):
    """A path in the channel's folder."""
    return p if os.path.isabs(p) else os.path.join(CHANNEL, p)


def code(name):
    """One of this kit's scripts."""
    return os.path.join(CODE, name)


def run(*args, env=None):
    subprocess.run([str(a) for a in args], check=True, env=env)


def merge(base, over):
    """over laid on base, nested settings merged, a null removing one."""
    out = dict(base)
    for k, v in over.items():
        if v is None:
            out.pop(k, None)
        elif isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = merge(out[k], v)
        else:
            out[k] = v
    return out


def config(fmt):
    ch = json.load(open(path('channel.json')))
    return merge(ch, json.load(open(path(f'channel-{fmt}.json')))) if fmt else ch


def spin(text, rng):
    """Spintext: each {a|b|...} becomes one of its choices, nested ones from the inside out."""
    while (m := re.search(r'\{([^{}]*)\}', text)):
        text = text[:m.start()] + rng.choice(m.group(1).split('|')) + text[m.end():]
    return text


def spoken(text, say, unsaid=None):
    """The text as it is to be said: what unsaid matches (a regular expression) left out, each word in say replaced
    by how it sounds."""
    if unsaid:
        text = re.sub(unsaid, '', text)
    for word, sound in say.items():
        text = re.sub(rf'\b{re.escape(word)}\b', sound, text)
    return text


def shown(text, words, unsaid=None):
    """One paragraph's caption words with what unsaid matched put back on the word before it in the text: with
    "(IP)" unsaid, "property" becomes "property (IP)", "Index," "Index (IPL),", and a caption word of several written
    words (said as one, as say gives it) "property (IP) rights"."""
    if not unsaid:
        return words
    bare = lambda w: re.sub(r'\W+', '', w).lower()          # noqa: E731
    out = [[w[0].split(' '), *w[1:]] for w in words]        # each caption word as its written words
    places = [(k, p) for k, w in enumerate(out) for p in range(len(w[0]))]
    said = [bare(out[k][0][p]) for k, p in places]
    for m in re.finditer(unsaid, text):
        before = [bare(w) for w in re.sub(unsaid, '', text[:m.start()]).split()]
        same = [i for i, b in enumerate(said) if before and b == before[-1]]
        n = before.count(before[-1]) if before else 0       # it follows the n-th such word
        if not 0 < n <= len(same):
            print(f'captions: no word to put {m.group(0).strip()} on', file=sys.stderr)
            continue
        k, p = places[same[n - 1]]
        word, stop = re.match(r'(.*?)([.,!?;:]*)$', out[k][0][p], re.S).groups()
        out[k][0][p] = f'{word} {m.group(0).strip()}{stop}'
    return [[' '.join(w[0]), *w[1:]] for w in out]


def words_of(speech):
    """Spoken words only (no punctuation), as [text, start, end]."""
    return [w for w in speech['words'] if re.search(r'\w', w[0])]


def written(tokens, say):
    """Spoken tokens back to the written words, punctuation kept on the word before it: a word said as several
    (WAXP as "Wax P") becomes one again."""
    words = []
    for w, a, b in tokens:
        if words and not re.search(r'\w', w):
            words[-1][0] += w
        elif re.search(r'\w', w):
            words.append([w, a, b])
    bare = lambda w: re.sub(r'[.,!?;:]+$', '', w)          # noqa: E731
    out, i = [], 0
    while i < len(words):
        for word, sound in say.items():
            parts = sound.split()
            if [bare(t[0]) for t in words[i:i + len(parts)]] == parts:
                last = words[i + len(parts) - 1]
                out.append([word + last[0][len(bare(last[0])):], words[i][1], last[2]])
                i += len(parts)
                break
        else:
            out.append(words[i])
            i += 1
    return out


def plan(day, waxp_usd, fmt):
    ch = config(fmt)
    facts = json.load(open(os.path.join(day, 'facts.json')))
    out = os.path.join(day, ch.get('build', 'build'))
    os.makedirs(os.path.join(out, 'speech'), exist_ok=True)
    coin = facts['coin']
    # each comparison coin's dollar price: in facts' "against" list, or (gathered before it) its own field
    against = {a['symbol']: a['price'] for a in facts.get('against', [])}
    usd = {s: against.get(s, facts.get(s.lower(), {}).get('price')) for s in ('BTC', 'BSV', 'WAXP')}
    usd['WAXP'] = usd['WAXP'] or waxp_usd
    if usd['WAXP'] is None:
        sys.exit('no WAXP price in facts.json: give --waxp-usd')
    prices = [[s, coin['price'] / usd[s]] for s in ('BTC', 'BSV', 'WAXP')]
    dialogue = open(os.path.join(day, ch.get('dialogue', 'dialogue.txt'))).read()
    paras = [p.strip() for p in re.split(r'\n\s*\n', dialogue) if p.strip()]

    # speak each paragraph (kept while its text is unchanged), then lay them end to end
    env = dict(os.environ, HF_HOME=path(ch['kokoro']), HF_HUB_OFFLINE='1')    # Kokoro's model, kept by the channel
    said, t = [], ch['lead']
    for i, text in enumerate(paras):
        say = spoken(text, ch['say'], ch.get('unsaid'))
        stem = os.path.join(out, 'speech', f'{i:02d}-' + hashlib.sha1(say.encode()).hexdigest()[:8])
        if not os.path.exists(stem + '.json'):
            run(PY, code('speak.py'), say, stem, ch['voice'], env=env)
        sp = json.load(open(stem + '.json'))
        w = words_of(sp)
        at = t - w[0][1]                                    # this paragraph's audio starts here
        said.append({'text': text, 'wav': stem + '.wav', 'at': round(at, 3), 'speech': sp,
                     'words': [[x, round(a + at, 3), round(b + at, 3)] for x, a, b in w]})
        t = w[-1][2] + at + ch['gap']
    end_word = said[-1]['words'][-1][2]

    # one speech for the mouth: every sound at its time in the video
    sounds = [[p, round(a + s['at'], 3), n] for s in said for p, a, n in s['speech']['sounds']]
    speech_json = os.path.join(out, 'speech.json')
    json.dump({'sounds': sounds, 'words': [w for s in said for w in s['words']]}, open(speech_json, 'w'))

    # the cues
    nums = [price(tk, v)[0] for tk, v in prices]
    pi = next(i for i, s in enumerate(said) if all(n in s['text'] for n in nums))
    at, k = [], 0
    for n in nums:
        while said[pi]['words'][k][0] != n:
            k += 1
        at.append(said[pi]['words'][k][1])
    first = at[0]
    gain = f"{round(coin['change24h']):,}%"
    gi = next(i for i, s in enumerate(said) if gain in s['text'])
    said_gain = said[gi]['words'][-1][2]                    # the line the lower third repeats
    # the comparison coins: in as she first names one of them after that line, gone as she finishes the prices
    cc = ch['coins']['cue']
    coins_in = next(w[1] for s in said[gi + 1:pi + 1] for w in s['words'] if w[0] == cc)
    coins_out = said[pi]['words'][-1][2]
    filler = ch.get('filler')
    cues = [filler['cue']] if filler and isinstance(filler['cue'], str) else (filler or {}).get('cue', [])
    traded = next((i for i in range(pi + 1, len(said)) if any(c in said[i]['text'] for c in cues)), len(said))
    desc = (said[pi + 1]['words'][0][1], said[traded - 1]['words'][-1][2]) if traded > pi + 1 else (0, 0)
    launch = said[traded]['words'][0][1] if filler and traded < len(said) else None
    wipe = end_word if ch.get('card') else None
    length = end_word + ch['card'] if wipe is not None else end_word + ch['tail']

    # her moves: the wave first; a gesture toward each thing as it appears, her hand out just after it does, and
    # gestures in turn through the description; standing between, slowed or sped to fit
    pm = ch['presenter']['moves']
    items = [(coins_in + pm['after'], 'gesture_right'), (first + pm['after'], 'gesture_right')]
    if launch is not None:
        items.append((launch + pm['after'], 'gesture_right'))
    anchors = list(items)
    t, turn = desc[0] + pm['after'], 0
    while t + CLIP < desc[1]:
        if all(abs(t - a) >= 2 * CLIP for a, _ in items):  # a move toward something comes first
            anchors.append((t, ('gesture_left', 'gesture_right')[turn % 2]))
            turn += 1
        t += 2 * CLIP
    anchors.sort()
    clips, t = [(pm['opening'], 0.0, 122)], CLIP

    def stand(until):
        """Standing clips from t to until, each slowed or sped to fit (0.75 to 1.5 times its length); a gap too short
        for one lengthens the standing clip before it, or, after a gesture, is skipped (the next clip starts now)."""
        nonlocal t
        gap = round((until - t) * FPS)
        if gap <= 0:
            return
        if gap < SHORTEST:
            if clips[-1][0] == 'standing':
                name, s, n = clips[-1]
                clips[-1] = (name, s, n + gap)
                t = until
            return
        k = max(1, round(gap / 122))
        for i in range(k):
            n = gap // k + (1 if i < gap % k else 0)
            clips.append(('standing', round(t, 3), n))
            t += n / FPS

    for at_hand, name in anchors:
        start = at_hand - pm['peak'][name]
        if start < t - 2.0:                                 # no room for it
            continue
        stand(start)
        clips.append((name, round(t, 3), 122))             # where it really starts: clips play end to end
        t += CLIP
    if wipe is not None:
        stand(wipe + 1.5)                                   # the card covers her after this
    else:
        # she must end exactly on the last frame, in her pose: after a gesture, room for one standing clip at least
        if clips[-1][0] != 'standing' and (length - t) * FPS < SHORTEST:
            length = t + SHORTEST / FPS
        length = round(length * FPS) / FPS
        stand(length)

    # the thumbnail: a frame at random (the same one each time for the day's coin) while the lower third is all the way up
    # ("lower third"), or while she says the coin's gain ("gain"); the big icon still up, her eyes open, and her hand
    # out if any of those frames has it
    th = ch.get('thumbnail')
    if th:
        lt_in = ch['lower_third']['in']
        if th['during'] == 'gain':
            t0, t1 = next(((a, b) for x, a, b in said[gi]['words'] if x == gain),
                          (said[gi]['words'][0][1], said_gain))
        else:
            t0, t1 = lt_in + UP, said_gain
        if t0 >= min(t1, said_gain):                        # gone before it is all the way up
            t0 = lt_in
        poses = json.load(open(path(ch['presenter']['avatar']))).get('clips', {})
        shows = []                                          # for each frame: the clip, and its frame shown there
        for name, _, k in clips:                            # (picked as present.py picks them)
            shows += [(os.path.basename(ch['presenter']['clips'][name][0]), round(j * 121 / max(1, k - 1)))
                      for j in range(k)]

        def has(frame, what):
            clip, f = shows[frame] if frame < len(shows) else (None, 0)
            return any(a <= f <= b for a, b in poses.get(clip, {}).get(what, []))

        window = list(range(int(np.ceil(t0 * FPS)), int(np.ceil(min(t1, said_gain) * FPS))))
        eyes_open = [n for n in window if not has(n, 'blinks')]
        hand_out = [n for n in eyes_open if has(n, 'hand')]
        thumb = random.Random(f"{facts['date']}/{coin['symbol']}/{ch['upload_label']}/thumbnail").choice(
            hand_out or eyes_open or window)

    rng = random.Random(f"{facts['date']}/{coin['symbol']}")
    line2 = spin(ch['lower_third']['line2'], rng).replace('[coin name]', coin['name']) \
        .replace('[coin ticker]', '$' + coin['symbol']).replace('[percent gain]', f"{round(coin['change24h']):,}%")
    W, H = ch['size']
    pr = ch['presenter']
    # room at her sides (in the clips' pixels) for a hand reaching past a clip's edge: her layer widened by it, and
    # moved left by as much, so she stands where w and x put her
    margin = pr.get('margin', 0)
    side = round(margin * pr['w'] / json.load(open(path(pr['avatar'])))['size'][0])
    tl = {
        'size': [W, H], 'fps': FPS, 'length': round(length, 3), 'output': ch['output'],
        'upload': path(os.path.join(ch['uploads'], facts['date'],
                                    f"{coin['symbol']}-{facts['date']}-{ch['upload_label']}.mp4")),
        'thumbnail': {'frame': thumb, 'at': round(thumb / FPS, 3),
                      'file': path(os.path.join(ch['uploads'], facts['date'],
                                                f"{coin['symbol']}-{facts['date']}-{th['name']}.png"))}
        if th else None,
        'chart': os.path.join(day, facts['files']['chart']), 'background': ch['background'],
        'icon_source': os.path.join(day, facts['files']['icon']),
        'icon': {'fade_in': 0, **ch['icon'], 'fade_at': round(said_gain, 3)},
        'logo': {**ch['logo']},
        'lower_third': {'in': ch['lower_third']['in'], 'out': round(said_gain, 3), 'name': coin['name'],
                        'line2': line2},
        'figures': {'prices': prices, 'in': round(first - ch['figures']['before'], 3), 'at': at,
                    'out': round(said[pi]['words'][-1][2] + ch['figures']['after'], 3)},
        'coins': {'files': [path(c) for c in ch['coins']['files']], 'strength': ch['coins']['strength'],
                  'at': round(coins_in, 3), 'hold': round(coins_out - coins_in - ROLL, 3)},
        'filler': {'file': path(filler['file']), 'from': filler['from'], 'at': launch, 'fade': filler['fade']}
        if launch is not None else None,
        'presenter': {'clips': [[path(pr['clips'][n][0]), path(pr['clips'][n][1]), pr['clips'][n][2], k]
                                for n, _, k in clips],
                      'moves': clips, 'avatar': path(pr['avatar']), 'speech': speech_json,
                      'x': pr['x'] - side, 'y': pr['y'], 'w': pr['w'] + 2 * side, 'h': pr['h'], 'margin': margin,
                      'fade_in': pr['fade_in'], 'length': round(length, 3)},
        'ending': {'at': wipe} if wipe is not None else None,
        'voice': {'parts': [[s['wav'], s['at']] for s in said], 'loudness': ch['voice_loudness']},
        'music': {'file': path(ch['music']['file']), 'at': wipe, 'over_voice': ch['music']['over_voice']}
        if wipe is not None and ch.get('music') else None,
        'frame': ch.get('frame'),
        'captions': {**ch['captions'], 'size': ch['frame']['size'], 'length': round(length, 3),
                     'words': [w for s in said for w in shown(s['text'], written(
                         [[x, round(a + s['at'], 3), round(b + s['at'], 3)] for x, a, b in s['speech']['words']],
                         ch['say']), ch.get('unsaid'))]}
        if ch.get('captions') else None,
    }
    json.dump(tl, open(os.path.join(out, 'timeline.json'), 'w'), indent=1)
    print(f'{len(said)} paragraphs, speech {said[0]["words"][0][1]:.2f}-{end_word:.2f} s; prices at '
          f'{", ".join(f"{a:.2f}" for a in at)} s; coins {coins_in:.2f}-{coins_out:.2f} s; '
          f'description {desc[0]:.2f}-{desc[1]:.2f} s; launch {launch} s; end {wipe} s; video {length:.2f} s; '
          f'lower third and icon out {said_gain:.2f} s')
    print('moves:', ' '.join(f'{n}@{s:.1f}' + (f'x{122 / k:.2f}' if k != 122 else '') for n, s, k in clips))
    if ch.get('unsaid'):
        unsaid = [m.group(0).strip() for p in paras for m in re.finditer(ch['unsaid'], p)]
        print('shown, not said:', ', '.join(unsaid) or 'nothing')
    if th:
        print(f'thumbnail: frame {thumb} ({thumb / FPS:.2f} s) of {len(window)} from {t0:.2f}-{t1:.2f} s; '
              f'{len(eyes_open)} with her eyes open, {len(hand_out)} of them with her hand out')


def loudness(wav):
    r = subprocess.run(['ffmpeg', '-nostats', '-v', 'info', '-i', wav, '-af', 'ebur128', '-f', 'null', '-'],
                       capture_output=True, text=True).stderr
    return float(re.findall(r'I:\s+(-?[\d.]+) LUFS', r)[-1])


def pcm(file, sr=48000):
    raw = subprocess.run(['ffmpeg', '-v', 'error', '-i', file, '-ac', '2', '-ar', str(sr), '-f', 'f32le', '-'],
                         capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.float32).reshape(-1, 2)


def render(day, fmt):
    ch = config(fmt)
    out = os.path.join(day, ch.get('build', 'build'))
    tl = json.load(open(os.path.join(out, 'timeline.json')))
    W, H = tl['size']
    L = tl['length']
    f = lambda name: os.path.join(out, name)            # noqa: E731

    def layer(name, spec, *cmd):
        """Make name by running cmd, unless it was made from exactly this spec (its timeline entry, input files and
        scripts). What it was made from is noted only once cmd has finished, so a layer cut short is made again."""
        h = hashlib.sha1(json.dumps(spec, sort_keys=True).encode())
        for x in spec:
            if isinstance(x, str) and os.path.isfile(x):
                h.update(open(x, 'rb').read())
        mark = f(name) + '.made-from'
        if os.path.exists(f(name)) and os.path.exists(mark) and open(mark).read() == h.hexdigest():
            print(f'{name}: unchanged')
            return
        if os.path.exists(mark):
            os.remove(mark)
        run(*cmd)
        open(mark, 'w').write(h.hexdigest())

    # the still layers: the chart, and the coin's icon enlarged with its edges kept smooth
    fit = (f'scale={W}:-1:flags=lanczos,pad={W}:{H}:0:(oh-ih)/2:white' if tl['background'] == 'fit-width' else
           f'crop=ih:ih:iw-ih:0,scale={W}:{H}:flags=lanczos')     # 'right-square': its right-hand square
    run('ffmpeg', '-v', 'error', '-y', '-i', tl['chart'], '-vf', fit, f('background.png'))
    ic = tl['icon']
    run('ffmpeg', '-v', 'error', '-y', '-i', tl['icon_source'], '-vf',
        f"format=rgba,premultiply=inplace=1,scale={ic['size']}:{ic['size']}:flags=bicubic,gblur=sigma=4,"
        "unpremultiply=inplace=1,geq=r='r(X,Y)':g='g(X,Y)':b='b(X,Y)':a='255*clip((alpha(X,Y)/255-0.5)/0.12+0.5,0,1)'",
        f('icon.png'))
    lg = tl['logo']
    run('ffmpeg', '-v', 'error', '-y', '-i', f('icon.png'), '-vf',
        f"premultiply=inplace=1,scale={lg['size']}:{lg['size']}:flags=lanczos,unpremultiply=inplace=1", f('logo.png'))

    # the moving layers, each transparent but for itself
    # (each is made again when its timeline entry, its input files or its scripts change)
    lt = tl['lower_third']
    layer('lower-third.mkv', [lt, tl['size'], code('lowerthird.py')],
          PY, code('lowerthird.py'), lt['name'], lt['line2'], lt['in'], lt['out'], W, H, f('lower-third.mkv'))
    json.dump(tl['figures'], open(f('figures.json'), 'w'))
    layer('figures.mkv', [tl['figures'], tl['size'], code('figures.py'), code('prices.py')],
          PY, code('figures.py'), f('figures.json'), W, H, f('figures.mkv'))
    if tl['ending']:
        layer('ending.mkv', [tl['ending'], L, tl['size'], code('ending.py')],
              PY, code('ending.py'), tl['ending']['at'], L, W, H, f('ending.mkv'))
    co = tl['coins']
    layer('coins.mkv', [co, tl['size'], code('spin.py'), *co['files']],
          PY, '-I', code('spin.py'), *co['files'], f('coins.mkv'),
          '--strength', ','.join(str(k) for k in co['strength']), '--size', f'{W}x{H}',
          '--lead', 0, '--hold', co['hold'], '--tail', 0)
    layer('presenter.mkv', [tl['presenter'], tl['presenter']['speech'], tl['presenter']['avatar'],
                            code('present.py'), code('mouth.py')],
          PY, code('present.py'), f('timeline.json'), f('presenter.mkv'))
    if tl['captions']:
        json.dump(tl['captions'], open(f('captions.json'), 'w'))
        layer('captions.mkv', [tl['captions'], code('captions.py')],
              PY, code('captions.py'), f('captions.json'), f('captions.mkv'))

    # the sound: her voice brought to its loudness (peaks limited); any music above it from the orange end, cut
    # at the end
    sr = 48000
    voice = np.zeros((int(round(L * sr)), 2), np.float32)
    for wav, at in tl['voice']['parts']:
        x = pcm(wav, sr)
        a = int(round(at * sr))
        if a < 0:                                       # its silence before her first word is longer than the lead:
            x, a = x[-a:], 0                            # what falls before the video's start is left out
        n = min(len(x), len(voice) - a)
        if n > 0:
            voice[a:a + n] += x[:n]
    raw, norm = f('voice-raw.wav'), f('voice.wav')
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'f32le', '-ar', str(sr), '-ac', '2', '-i', '-',
                    '-c:a', 'pcm_f32le', raw], input=voice.tobytes(), check=True)
    run('ffmpeg', '-v', 'error', '-y', '-i', raw, '-af',
        f"loudnorm=I={tl['voice']['loudness']}:TP=-1.5,aresample={sr}", '-c:a', 'pcm_f32le', norm)
    mix = np.array(pcm(norm, sr)[:len(voice)])
    if tl['music']:
        music = pcm(tl['music']['file'], sr)
        mg = 10 ** ((loudness(norm) + tl['music']['over_voice'] - loudness(tl['music']['file'])) / 20)
        a = int(round(tl['music']['at'] * sr))
        n = min(len(music), len(mix) - a)
        mix[a:a + n] += music[:n] * mg
    peak = float(np.abs(mix).max())
    if peak > 0.98:
        mix *= 0.98 / peak
        print(f'sound: peak {peak:.2f}, all turned down to 0.98')
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'f32le', '-ar', str(sr), '-ac', '2', '-i', '-',
                    '-c:a', 'pcm_s16le', f('sound.wav')], input=mix.tobytes(), check=True)
    os.remove(raw)
    os.remove(norm)

    # everything together, back to front
    inputs, chains, cur = [], [], 'l0'

    def source(*args):
        inputs.extend(str(a) for a in args)
        return sum(1 for a in inputs if a == '-i') - 1

    def lay(index, prep, x=0, y=0):
        nonlocal cur
        k = len(chains)
        chains.append(f'[{index}:v]{prep}[s{k}];[{cur}][s{k}]overlay=x={x}:y={y}:format=gbrp:alpha=straight:'
                      f'eof_action=pass[c{k}]')
        cur = f'c{k}'

    bg = source('-loop', 1, '-framerate', FPS, '-i', f('background.png'))
    chains.append(f'[{bg}:v]format=gbrp,trim=duration={L}[l0]')
    fade_end = ic['fade_at'] + ic['fade']
    lay(source('-loop', 1, '-framerate', FPS, '-i', f('icon.png')),
        f"format=gbrap,trim=duration={fade_end}" + (f",fade=in:st=0:d={ic['fade_in']}:alpha=1" if ic['fade_in'] else '')
        + f",fade=out:st={ic['fade_at']}:d={ic['fade']}:alpha=1", ic['x'], ic['y'])
    lay(source('-i', f('coins.mkv')), f"setpts=PTS-STARTPTS+{co['at']}/TB,format=gbrap")
    fi = tl['filler']
    if fi:
        lay(source('-i', fi['file']), f"trim=start={fi['from']},setpts=PTS-STARTPTS+{fi['at']}/TB,"
            f"scale={W}:{H}:flags=lanczos,format=gbrap,fade=in:st={fi['at']}:d={fi['fade']}:alpha=1")
    lay(source('-loop', 1, '-framerate', FPS, '-i', f('logo.png')), f'format=gbrap,trim=duration={L}', lg['x'], lg['y'])
    pr = tl['presenter']                                # in front of the logo: her hair may reach its corner
    lay(source('-i', f('presenter.mkv')),
        'format=gbrap' + (f",fade=in:st=0:d={pr['fade_in']}:alpha=1" if pr['fade_in'] else ''), pr['x'], pr['y'])
    lay(source('-i', f('lower-third.mkv')), 'format=gbrap')
    lay(source('-i', f('figures.mkv')), 'format=gbrap')
    if tl['ending']:
        lay(source('-i', f('ending.mkv')), 'format=gbrap')
    fr = tl['frame']
    if fr:                                              # the picture at the top of a taller frame
        k = len(chains)
        chains.append(f"[{cur}]pad={fr['size'][0]}:{fr['size'][1]}:0:0:color={fr['colour']}[p{k}]")
        cur = f'p{k}'
    if tl['captions']:
        lay(source('-i', f('captions.mkv')), 'format=gbrap')
    sound = source('-i', f('sound.wav'))
    chains.append(f'[{cur}]trim=duration={L},scale=out_color_matrix=bt709:out_range=tv,format=yuv420p[v]')
    video = f(tl['output'])
    run('ffmpeg', '-v', 'error', '-y', *inputs, '-filter_complex', ';'.join(chains), '-map', '[v]', '-map',
        f'{sound}:a', '-t', L, '-r', FPS, '-c:v', 'libx264', '-preset', 'medium', '-crf', 18,
        '-colorspace', 'bt709', '-color_primaries', 'bt709', '-color_trc', 'bt709',
        '-c:a', 'aac', '-b:a', '192k', '-movflags', '+faststart', video)
    # the same file in the day's upload folder, named by coin and date (a hard link: no second copy on disk)
    up = tl['upload']
    os.makedirs(os.path.dirname(up), exist_ok=True)
    if os.path.lexists(up):
        os.remove(up)
    os.link(video, up)
    print(f'{video}: {L:.2f} s\n  for upload: {up}')
    if tl['thumbnail']:
        thumbnail(tl, video, tl['thumbnail']['file'])


def thumbnail(tl, video, file):
    """The timeline's thumbnail frame of the video, as YouTube's thumbnail: 1280 wide at most."""
    th = tl['thumbnail']
    vw, vh = (tl['frame'] or {'size': tl['size']})['size']
    fit = f',scale=1280:{round(1280 * vh / vw)}:flags=lanczos' if vw > 1280 else ''
    run('ffmpeg', '-v', 'error', '-y', '-i', video, '-vf', f"select=eq(n\\,{th['frame']})" + fit,
        '-fps_mode', 'passthrough', '-frames:v', 1, file)
    print(f"  thumbnail: {file} (frame {th['frame']}, {th['at']} s)")


def main():
    args = sys.argv[1:]
    waxp, fmt = None, None
    for name in ('--waxp-usd', '--format'):
        if name in args:
            i = args.index(name)
            v = args[i + 1]
            waxp, fmt = (float(v), fmt) if name == '--waxp-usd' else (waxp, v)
            del args[i:i + 2]
    step, day = args
    day = os.path.abspath(day)
    global CHANNEL
    CHANNEL = channel_of(day)
    plan(day, waxp, fmt) if step == 'plan' else render(day, fmt)


if __name__ == '__main__':
    main()
