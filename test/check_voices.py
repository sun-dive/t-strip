"""The voice styles: tones timed as voices.py says, worked out here by hand, and every line said decodes back to its
letters, the whole line, " / " not said.

    python3 t-strip/test/check_voices.py
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

import voices   # noqa: E402

MORSE = {'style': 'morse', 'unit': 0.1, 'pitch': 500, 'gain': 0.1, 'release': 0.01}
TWO_TONE = {'style': 'two-tone', 'unit': 0.1, 'high': 800, 'low': 400, 'gain': 0.1, 'release': 0.01}
TIMED = [   # (voice, text, [(start, length, pitch)])
    (MORSE, 'EE', [(0.03, 0.1, 500), (0.43, 0.1, 500)]),      # a dot, a dot's gap, then three dots between letters
    (MORSE, 'T', [(0.03, 0.3, 500)]),                          # a dash: three dots
    (TWO_TONE, 'ET', [(0.03, 0.1, 800), (0.4, 0.4, 400)]),     # 1 + 0.9 + 1.8 units to the next letter; the last held 4
]
LINES = ['Busy scrolling.', 'Busy station!', 'One can of oil, please.', 'Scan this QR code. / Order with your phone.']


def decode(voice, tones):
    """Letters back from tones: a dash is long (morse) or low (two-tone); a long gap ends a letter."""
    back = {code: ch for ch, code in voices.MORSE.items()}
    u = voice['unit']
    letters, code = [], ''
    for i, tone in enumerate(tones):
        if voice['style'] == 'morse':
            code += '-' if tone.length > 2 * u else '.'
        else:
            code += '-' if tone.pitch == voice['low'] else '.'
        nxt = tones[i + 1].start if i + 1 < len(tones) else None
        gap = None if nxt is None else nxt - (tone.start + tone.length)
        if gap is None or gap > (2 * u if voice['style'] == 'morse' else 1.8 * u):
            letters.append(back[code])
            code = ''
    return ''.join(letters)


def main():
    failed = False
    for voice, text, want in TIMED:
        tones, _ = voices.speak(voice, text)
        got = [(round(t.start, 4), round(t.length, 4), t.pitch) for t in tones]
        failed |= got != want
        print(f'{"ok" if got == want else "WRONG"}: {voice["style"]} "{text}" timed {got}')
    for voice in (MORSE, TWO_TONE):
        for words in LINES:
            tones, _ = voices.speak(voice, words)
            keep = (lambda c: c in voices.MORSE) if voice['style'] == 'morse' else (lambda c: c.isascii() and c.isalnum())
            want = ''.join(c for c in words.replace(' / ', ' ').upper() if keep(c))
            got = decode(voice, tones)
            failed |= got != want
            print(f'{"ok" if got == want else "WRONG"}: {voice["style"]} "{words}" decodes to {got}')
    if failed:
        sys.exit('FAIL')
    print('PASS: each style times its tones as written, and says each whole line')


if __name__ == '__main__':
    main()
