"""The brand: where a strip's QR codes go, and its tag (the strip script's TAG), read from a pack's brand/ folder.

brand.toml gives the site and names the tag's part in brand.svg, drawn where it hangs in the scene (1080 x 1280), and
its pivot: the tag pops in from there and swings about it as it settles. A pack without a brand/ folder adds none; a
strip with no brand in its packs can show no QR code and no TAG.
"""
import os
import tomllib

from parts import Part, StripError
from svg import Drawing, Rules


class Brand:
    def __init__(self, folder):
        path = os.path.join(folder, 'brand.toml')
        try:
            with open(path, 'rb') as f:
                c = tomllib.load(f)
        except (OSError, tomllib.TOMLDecodeError) as e:
            raise StripError(f'cannot read {path}: {e}') from None
        self.path, self.name, self.site = path, c['name'], c['site']
        self.drawing = Drawing(os.path.join(folder, 'brand.svg'), 'brand')
        self.part = c['tag']['part']
        self.pivot = tuple(c['tag']['pivot'])
        self.drawing.need(self.part, path)

    def tag(self, size=1, swing=0):
        """The tag, at `size` (popping in: 0 to a little over 1), turned `swing` degrees about its pivot."""
        px, py = self.pivot
        r = Rules()
        r.wrap[self.part] = [f'translate({px} {py}) rotate({swing:.2f}) scale({size:.4f}) translate({-px} {-py})']
        text, defs = self.drawing.write(r)
        return Part(f'  <!-- the brand: {self.name} -->\n{text}', defs)
