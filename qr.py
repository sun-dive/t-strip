"""Real QR codes, drawn as SVG squares. The encoder is Project Nayuki's (vendor/qrcodegen.py, MIT); test/check_qr.py
shows it draws the same code as the same author's TypeScript version. Where a strip's codes go is its brand's site."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'vendor'))

from qrcodegen import QrCode   # noqa: E402

QUIET = 2                       # light modules round the code, inside the sticker's own white


def squares(text, x, y, size, ink):
    """A QR code of `text` filling a size x size box at (x, y), its quiet zone included: one SVG path."""
    code = QrCode.encode_text(text, QrCode.Ecc.MEDIUM)
    n = code.get_size()
    unit = size / (n + 2 * QUIET)
    d = []
    for row in range(n):
        for col in range(n):
            if code.get_module(col, row):
                d.append(f'M{x + (col + QUIET) * unit:.2f} {y + (row + QUIET) * unit:.2f}h{unit:.2f}v{unit:.2f}h-{unit:.2f}z')
    return f'<path d="{"".join(d)}" fill="{ink}"/>'
