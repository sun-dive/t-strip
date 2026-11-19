"""Asset packs: the characters, sets and brand a strip is drawn with, kept apart from the kit's code.

A pack is a folder:

    characters/<name>/character.toml, character.svg     each character
    sets/<name>/set.toml, scene.svg, backdrop-*.svg       each set
    brand/brand.toml, brand.svg                           a brand (at most one among a strip's packs)
    fonts/*.ttf                                           the fonts its drawings name, with their licences

A strip script names its packs (PACK): one of the kit's own (in its packs/ folder) by name, or any folder by its
path from the strip script. A name two of a strip's packs both use stops the build.
"""
import os

import fonts
from brand import Brand
from cast import Character
from parts import StripError
from sets import Set

KIT_PACKS = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'packs')


def folder(word, beside):
    """A PACK line's folder: a path (from the strip script's folder) or the name of one of the kit's packs."""
    if '/' in word or word.startswith('.'):
        path = os.path.normpath(os.path.join(beside, os.path.expanduser(word)))
    else:
        path = os.path.join(KIT_PACKS, word)
    if not os.path.isdir(path):
        own = ', '.join(sorted(os.listdir(KIT_PACKS))) if os.path.isdir(KIT_PACKS) else 'none'
        raise StripError(f'no pack "{word}" (the kit\'s own: {own}; or a folder, from the strip script)')
    return path


class Library:
    """Everything a strip's packs hold, by name."""

    def __init__(self):
        self.characters, self.sets, self.brand, self.packs = {}, {}, None, []

    def add(self, path):
        self.packs.append(path)
        fonts.add(os.path.join(path, 'fonts'))
        for kind, table, make in (('characters', self.characters, Character), ('sets', self.sets, Set)):
            top = os.path.join(path, kind)
            for name in sorted(os.listdir(top)) if os.path.isdir(top) else ():
                if not os.path.isdir(os.path.join(top, name)):
                    continue
                item = make(os.path.join(top, name))
                if item.name in table:
                    raise StripError(f'two packs have a {kind[:-1]} called "{item.name}": {table[item.name].path} '
                                     f'and {item.path}')
                table[item.name] = item
        if os.path.isdir(os.path.join(path, 'brand')):
            brand = Brand(os.path.join(path, 'brand'))
            if self.brand:
                raise StripError(f'two packs have a brand: {self.brand.path} and {brand.path}')
            self.brand = brand

    @property
    def site(self):
        return self.brand.site if self.brand else None
