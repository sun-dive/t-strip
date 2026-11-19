"""Fonts: the ones a strip's packs keep in their fonts/ folders, and no others.

A pack keeps its TrueType fonts in fonts/, with their licences. The kit measures text with them: a line's width is
the sum of its characters' advances (kerning is left out: it moves a line by a pixel or two, which the bubbles'
padding absorbs). And it draws with them: rsvg-convert runs with a fontconfig of the kit's own that sees only these
folders, with fixed rendering settings, so a strip draws the same on any computer. A drawing names a font by its
family (font-family's first family found in the packs is the one used).
"""
import atexit
import functools
import glob
import os
import shutil
import struct
import tempfile

from parts import StripError

FOLDERS = []                # every pack's fonts/ folder, in the order the packs were named
RENDERING = '''  <match target="font">
    <edit name="antialias" mode="assign"><bool>true</bool></edit>
    <edit name="hinting" mode="assign"><bool>true</bool></edit>
    <edit name="hintstyle" mode="assign"><const>hintslight</const></edit>
    <edit name="autohint" mode="assign"><bool>false</bool></edit>
    <edit name="lcdfilter" mode="assign"><const>lcddefault</const></edit>
  </match>'''


def add(folder):
    """A pack's fonts/ folder, if it has one."""
    if os.path.isdir(folder) and os.path.abspath(folder) not in FOLDERS:
        FOLDERS.append(os.path.abspath(folder))


@functools.lru_cache(None)
def faces(folders):
    """(family in lower case, weight, file) for every font in the folders."""
    found = []
    for folder in folders:
        for path in sorted(glob.glob(os.path.join(folder, '*.[ot]tf'))):
            font = Font(path)
            found.append((font.family.lower(), font.weight, path))
    return found


def font_file(family, bold):
    """The file for a CSS family list: its first family the packs have, the face nearest bold or regular."""
    have = faces(tuple(FOLDERS))
    for name in family.split(','):
        name = name.strip().strip('"\'').lower()
        matches = [(abs(w - (700 if bold else 400)), path) for f, w, path in have if f == name]
        if matches:
            return min(matches)[1]
    raise StripError(f'no font "{family}" in the packs (a pack keeps its fonts in fonts/)')


def config(path):
    """A fontconfig file at path that sees only the packs' fonts, its cache beside it."""
    dirs = ''.join(f'  <dir>{folder}</dir>\n' for folder in FOLDERS)
    with open(path, 'w', encoding='utf-8') as f:
        f.write(f'<?xml version="1.0"?>\n<!DOCTYPE fontconfig SYSTEM "fonts.dtd">\n<fontconfig>\n{dirs}'
                f'  <cachedir>{os.path.join(os.path.dirname(os.path.abspath(path)), "fontcache")}</cachedir>\n'
                f'{RENDERING}\n</fontconfig>\n')
    return path


_made = {}


def environment():
    """The environment rsvg-convert runs in: the system's, with the kit's own fontconfig."""
    key = tuple(FOLDERS)
    if key not in _made:
        folder = tempfile.mkdtemp(prefix='kit-fonts-')
        atexit.register(shutil.rmtree, folder, True)
        _made[key] = config(os.path.join(folder, 'fonts.conf'))
    return dict(os.environ, FONTCONFIG_FILE=_made[key])


class Font:
    """A TrueType font's family, weight, and advance widths (its name, OS/2, cmap format 4 and hmtx tables)."""

    def __init__(self, path):
        self.data = data = open(path, 'rb').read()
        count = struct.unpack_from('>H', data, 4)[0]
        tables = {}
        for i in range(count):
            tag, _, offset, _ = struct.unpack_from('>4sIII', data, 12 + 16 * i)
            tables[tag.decode('latin-1')] = offset
        self.units = struct.unpack_from('>H', data, tables['head'] + 18)[0]
        self.metrics = struct.unpack_from('>H', data, tables['hhea'] + 34)[0]
        self.hmtx = tables['hmtx']
        self.cmap = self._cmap4(tables['cmap'])
        self.weight = struct.unpack_from('>H', data, tables['OS/2'] + 4)[0]
        names = self._names(tables['name'])
        self.family = names.get(16) or names.get(1, os.path.basename(path))

    def _names(self, table):
        data = self.data
        count, strings = struct.unpack_from('>HH', data, table + 2)
        found = {}
        for i in range(count):
            platform, encoding, language, name, length, offset = struct.unpack_from('>HHHHHH', data, table + 6 + 12 * i)
            if platform == 3 and language == 0x409 and name in (1, 16):
                start = table + strings + offset
                found[name] = data[start:start + length].decode('utf-16-be')
        return found

    def _cmap4(self, cmap):
        data = self.data
        records = struct.unpack_from('>H', data, cmap + 2)[0]
        for i in range(records):
            platform, encoding, offset = struct.unpack_from('>HHI', data, cmap + 4 + 8 * i)
            sub = cmap + offset
            if (platform, encoding) in ((3, 1), (0, 3)) and struct.unpack_from('>H', data, sub)[0] == 4:
                return sub
        raise ValueError('no format 4 cmap')

    def glyph(self, char):
        data, sub, code = self.data, self.cmap, ord(char)
        segs = struct.unpack_from('>H', data, sub + 6)[0] // 2
        ends = sub + 14
        starts = ends + 2 * segs + 2
        deltas = starts + 2 * segs
        ranges = deltas + 2 * segs
        for i in range(segs):
            end = struct.unpack_from('>H', data, ends + 2 * i)[0]
            if end < code:
                continue
            start = struct.unpack_from('>H', data, starts + 2 * i)[0]
            if start > code:
                return 0
            delta = struct.unpack_from('>h', data, deltas + 2 * i)[0]
            offset = struct.unpack_from('>H', data, ranges + 2 * i)[0]
            if offset == 0:
                return (code + delta) & 0xFFFF
            g = struct.unpack_from('>H', data, ranges + 2 * i + offset + 2 * (code - start))[0]
            return (g + delta) & 0xFFFF if g else 0
        return 0

    def advance(self, glyph):
        index = min(glyph, self.metrics - 1)
        return struct.unpack_from('>H', self.data, self.hmtx + 4 * index)[0]

    def width(self, text, size):
        return sum(self.advance(self.glyph(c)) for c in text) * size / self.units


@functools.lru_cache(None)
def font(path):
    return Font(path)


def text_width(text, family, size, bold=True):
    return font(font_file(family, bold)).width(text, size)
