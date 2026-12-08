"""Speak one line with Kokoro and write when each speech sound starts, for the mouth.

usage: python3 news/speak.py "<text>" <out> [voice]
writes <out>.wav and <out>.json: {"voice", "text", "length", "sounds": [[phoneme, at, length], ...],
"words": [[text, start, end], ...]} (words for English voices only: Kokoro times its tokens only for English)

Kokoro predicts a length for every phoneme in steps of 600 samples (25 ms at 24 kHz); the
steps add up to the audio exactly, so each sound's start is the sum of the lengths before it.
The first and last steps belong to the start and end markers, not to a sound.
"""
import json, sys
import numpy as np
import soundfile as sf
from kokoro import KPipeline

RATE, STEP = 24000, 600 / 24000
text, out = sys.argv[1], sys.argv[2]
voice = sys.argv[3] if len(sys.argv) > 3 else 'bf_isabella'

pipe = KPipeline(lang_code=voice[0], repo_id='hexgrad/Kokoro-82M')
audio, sounds, words, start = [], [], [], 0.0
for r in pipe(text, voice=voice, split_pattern=r'\n+'):
    a = r.audio.numpy() if hasattr(r.audio, 'numpy') else r.audio
    words += [[t.text, round(start + t.start_ts, 3), round(start + t.end_ts, 3)]
              for t in (r.tokens or []) if t.start_ts is not None and t.end_ts is not None and t.text.strip()]
    steps = r.pred_dur.tolist()
    at = start + steps[0] * STEP
    for p, n in zip(r.phonemes, steps[1:-1]):
        sounds.append([p, round(at, 3), round(n * STEP, 3)])
        at += n * STEP
    audio.append(a)
    start += len(a) / RATE
speech = np.concatenate(audio)
sf.write(out + '.wav', speech, RATE)
json.dump({'voice': voice, 'text': text, 'length': round(len(speech) / RATE, 3), 'sounds': sounds, 'words': words},
          open(out + '.json', 'w'), ensure_ascii=False, indent=1)
print(f'{len(speech) / RATE:.2f} s, {len(sounds)} sounds -> {out}.wav, {out}.json')
