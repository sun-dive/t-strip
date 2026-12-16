"""List the words of a day's dialogue that Kokoro may say wrong, each spoken alone to listen to before the build.

usage: python3 news/words.py <day dir>

Kokoro says a word from its dictionary, or guesses it from its letters when the word is not there: a name, a ticker,
a new word ("Ethereum" as "ee-thuh-REE-um"); a word in another script, by the names of its letters (雪球 as "Chinese
letter, Chinese letter"). A word in capitals can come out wrong even from the dictionary: read as
a word ("US" as "us") or spelt out ("YUBIT" as Y U B I T). This reads both dialogues, the long form's and the
Short's (as channel.json and channel-short.json name them), each word as it will be said once channel.json's "say"
is applied, and lists every word not in the dictionary and every word with two or more capitals, unless it is in
channel.json's "checked", with the sounds Kokoro will give it. Each is spoken alone into <day>/words/<word>.wav, and
all of them in turn, a pause after each, into <day>/words/all.wav.

A word that sounds right goes in "checked" so it is not listed again; one that doesn't gets a "say" entry: a
respelling ("WAXP": "Wax P") or its exact sounds ("Ethereum": "[Ethereum](/iːθˈɪəɹiəm/)").
Runs with the Python that build.py runs with.
"""
import os, re, sys

import build

PAUSE = 1.2                            # seconds of silence after each word in all.wav
CAPS = re.compile(r'[A-Z]\S*[A-Z]')    # two or more capitals in a word: a ticker or an abbreviation


def guessed(text, british):
    """The words in text not in Kokoro's dictionary, and the words with two or more capitals, each once, in order.
    Read a line at a time, as Kokoro speaks it (given a whole dialogue at once, the dictionary passes over a word's
    exact sounds and lists it)."""
    from misaki import en
    g2p = en.G2P(trf=False, british=british, fallback=None)
    out = []
    for line in re.split(r'\n+', text):
        for t in g2p(line)[1] if line.strip() else []:
            if t.text not in out and re.search(r'[^\W\d_]', t.text) and (t.phonemes is None or CAPS.search(t.text)):
                out.append(t.text)
    return out


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__.split('\n\n')[1])
    day = os.path.abspath(sys.argv[1])
    build.CHANNEL = build.channel_of(day)
    ch = build.config(None)
    # before the dictionary is built: building it loads Hugging Face's library, which reads these once, as it loads
    os.environ.update(HF_HOME=build.path(ch['kokoro']), HF_HUB_OFFLINE='1')
    voice, checked = ch['voice'], set(ch.get('checked', []))

    text = ''
    for fmt in (None, 'short'):
        if fmt and not os.path.isfile(build.path(f'channel-{fmt}.json')):
            continue
        f = os.path.join(day, build.config(fmt).get('dialogue', 'dialogue.txt'))
        if os.path.isfile(f):
            text += build.spoken(open(f).read(), ch['say'], ch.get('unsaid')) + '\n'
    words = [w for w in guessed(text, voice[0] == 'b') if w not in checked]
    if not words:
        print("every word is in Kokoro's dictionary, in \"say\" or in \"checked\"")
        return

    import numpy as np
    import soundfile as sf
    from kokoro import KPipeline
    pipe = KPipeline(lang_code=voice[0], repo_id='hexgrad/Kokoro-82M')
    out = os.path.join(day, 'words')
    os.makedirs(out, exist_ok=True)
    every = []
    for w in words:
        audio = np.concatenate([r.audio.numpy() if hasattr(r.audio, 'numpy') else r.audio for r in pipe(w, voice=voice)])
        file = os.path.join(out, re.sub(r'[^\w-]', '_', w) + '.wav')
        sf.write(file, audio, 24000)
        every += [audio, np.zeros(int(PAUSE * 24000), dtype=audio.dtype)]
        print(f'{w:16s} {pipe.g2p(w)[0]:24s} {os.path.relpath(file, day)}')
    sf.write(os.path.join(out, 'all.wav'), np.concatenate(every), 24000)
    print(f'all of them in turn: {os.path.relpath(os.path.join(out, "all.wav"), day)}')


if __name__ == '__main__':
    main()
