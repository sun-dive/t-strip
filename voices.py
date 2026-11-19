"""Voices and sounds: Morse as tones, and the tones as a soundtrack.

A character's character.toml gives its [voice]: a style the kit plays and its numbers. Two styles:
- "morse": one flat tone (`pitch`), a dot `unit` seconds and a dash three, a dot's gap between symbols and three
  between letters; it says letters, digits and . , ? /;
- "two-tone": every symbol `unit` seconds long, the pitch carries it (a dot `high`, a dash `low`), 0.9 units between
  symbols and 1.8 more between letters, the last tone held four units; it says letters and digits.
Each tone rises over 6 ms to its `gain`, holds, and falls over its `release`. A sound ([sounds] in character.toml) is
a list of tones: start, length, pitch.
"""
import math
import struct
import wave

from parts import StripError

RATE = 48000
VOLUME = 5          # the voices' gains sit low, as under a game's other sounds; here the voices stand alone

MORSE = {'A': '.-', 'B': '-...', 'C': '-.-.', 'D': '-..', 'E': '.', 'F': '..-.', 'G': '--.', 'H': '....', 'I': '..',
         'J': '.---', 'K': '-.-', 'L': '.-..', 'M': '--', 'N': '-.', 'O': '---', 'P': '.--.', 'Q': '--.-', 'R': '.-.',
         'S': '...', 'T': '-', 'U': '..-', 'V': '...-', 'W': '.--', 'X': '-..-', 'Y': '-.--', 'Z': '--..',
         '0': '-----', '1': '.----', '2': '..---', '3': '...--', '4': '....-', '5': '.....', '6': '-....',
         '7': '--...', '8': '---..', '9': '----.', '.': '.-.-.-', ',': '--..--', '?': '..--..', '/': '-..-.'}


class Tone:
    def __init__(self, start, length, pitch, gain, release):
        self.start, self.length, self.pitch, self.gain, self.release = start, length, pitch, gain, release


def morse(text, unit, pitch, gain, release, most=None):
    """Tones and total length; `most` says only the first so many characters."""
    chars = [c for c in text.upper() if c in MORSE][:most]
    u = unit
    tones, t = [], 0.03
    for ch in chars:
        for symbol in MORSE[ch]:
            length = 3 * u if symbol == '-' else u
            tones.append(Tone(t, length, pitch, gain, release))
            t += length + u
        t += 3 * u - u
    return tones, tones[-1].start + tones[-1].length if tones else 0


def two_tone(text, unit, high, low, gain, release, most=None):
    """Tones and total length; `most` says only the first so many letters."""
    chars = [c for c in text.upper() if c.isascii() and c.isalnum()][:most]
    u = unit
    tones, t = [], 0.03
    for ch in chars:
        for symbol in MORSE[ch]:
            tones.append(Tone(t, u, low if symbol == '-' else high, gain, release))
            t += u + u * 0.9
        t += u * 1.8
    if tones:
        tones[-1].length = u * 4
    return tones, tones[-1].start + tones[-1].length if tones else 0


STYLES = {'morse': morse, 'two-tone': two_tone}


def speak(voice, text, most=None):
    """The tones a voice says a bubble's whole line with; " / " only breaks the bubble's line, and is not said."""
    if voice.get('style') not in STYLES:
        raise StripError(f'a [voice] style is one of {", ".join(STYLES)}')
    numbers = {k: v for k, v in voice.items() if k != 'style'}
    return STYLES[voice['style']](text.replace(' / ', ' '), most=most, **numbers)


def sound(c):
    """A [sounds] table's tones."""
    return [Tone(start, length, pitch, c['gain'], c['release']) for start, length, pitch in c['tones']]


def envelope(x, tone):
    """The game's gain: an exponential rise over 6 ms, held, an exponential fall over the release."""
    floor = 0.0001
    if x < 0.006:
        return floor * (tone.gain / floor) ** (x / 0.006)
    fall = tone.length - tone.release
    if x < fall:
        return tone.gain
    return tone.gain * (floor / tone.gain) ** ((x - fall) / tone.release)


def write_wav(path, cues, length):
    """cues: (start in seconds, tones). One mono 16-bit track of the given length."""
    samples = [0.0] * int(length * RATE)
    for start, tones in cues:
        for tone in tones:
            first = int((start + tone.start) * RATE)
            for n in range(int(tone.length * RATE)):
                if first + n < len(samples):
                    x = n / RATE
                    samples[first + n] += VOLUME * envelope(x, tone) * math.sin(2 * math.pi * tone.pitch * x)
    with wave.open(path, 'wb') as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(b''.join(struct.pack('<h', max(-32767, min(32767, int(s * 32767)))) for s in samples))
