"""The QR codes: a code drawn by qr.squares scans back to its text, on its own and on a sticker turned on a diagonal,
at full and half size. jsQR decodes each (test/scan.cjs).

    python3 t-strip/test/check_qr.py
"""
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from qr import squares                   # noqa: E402

TEXTS = ['https://example.com', 'https://example.com/a/longer/path?q=1', 'HELLO 123']


def scan(svg_text, width, env=None):
    """What jsQR reads in an SVG drawn width px wide: 'decoded: <text>' or 'no code found'."""
    with tempfile.TemporaryDirectory() as folder:
        raw = os.path.join(folder, 'frame.raw')
        png = subprocess.run(['rsvg-convert', '-w', str(width)], input=svg_text.encode(), capture_output=True,
                             check=True, env=env).stdout
        subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', '-', '-f', 'rawvideo', '-pix_fmt', 'rgba', raw],
                       input=png, check=True)
        height = os.path.getsize(raw) // (4 * width)
        out = subprocess.run(['node', os.path.join(HERE, 'scan.cjs'), raw, str(width), str(height)],
                             capture_output=True, text=True, check=True).stdout.strip()
    return out


def sticker(text, turn):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="400" height="400" viewBox="0 0 400 400">'
            f'<rect width="400" height="400" fill="#16294d"/>'
            f'<g transform="rotate({turn} 200 200)"><rect x="110" y="110" width="180" height="180" rx="6" fill="#fff"/>'
            f'{squares(text, 120, 120, 160, "#111111")}</g></svg>')


def main():
    failed = False
    for text in TEXTS:
        for turn in (0, -14):
            for width in (400, 200):
                got = scan(sticker(text, turn), width)
                ok = got == f'decoded: {text}'
                failed |= not ok
                print(f'{"ok" if ok else "WRONG"}: "{text}" turned {turn} degrees, {width} px: {got}')
    blank = scan(sticker(TEXTS[0], 0).replace('<path', '<path opacity="0"'), 400)
    failed |= blank != 'no code found'
    print(f'{"ok" if blank == "no code found" else "WRONG"}: no code drawn: {blank}')
    if failed:
        sys.exit('FAIL')
    print('PASS: every code scans back to its text, and a sticker with none reads as none')


if __name__ == '__main__':
    main()
