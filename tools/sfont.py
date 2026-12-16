"""sfont: read 8x8 bitmap fonts in the SFont / Bitmap Font Writer strip format (a marker row on top, one
cell of 8 columns after each marker, ASCII from '!') and draw them as a C64 screen would, so the owner can pick the README's glyph set.
Hires has one ink: every colour but the background is ink, except in an outlined font (a box colour filling
most of the top row), whose box is dropped.

CLI:
    python3 tools/sfont.py --sheet out.png FONT.png [FONT.png ...] [--scale 2]
Fonts that are not 9 pixels high with markers every 9 columns (16-pixel and proportional fonts) are
skipped and named in the output. Prints {"out", "fonts": [[name, glyphs, lower_case]], "skipped": [...]}."""
import argparse
import json
import os
import sys

from PIL import Image, ImageDraw

BG, FG, INK = (0x35, 0x28, 0x79), (0x6C, 0x5E, 0xB5), (0xFF, 0xFF, 0xFF)   # C64 blue, light blue, white
SAMPLE = ["THE QUICK BROWN FOX JUMPS OVER THE LAZY",
          "The quick brown fox jumps over the lazy",
          "DOG. 0123456789 !\"#$%&'()*+,-./:;<=>?@",
          "[]^_`{|}~ Sphinx of black quartz, judge"]


def glyphs(path):
    """{char: 8 rows of 8 bits} from an SFont strip, or None if it is not a fixed 8x8 strip."""
    im = Image.open(path).convert("RGB")
    w, h = im.size
    p = im.load()
    marks = [x for x in range(w) if p[x, 0] != p[w - 1, h - 1] and p[x, 0] == p[0, 0]]
    if h != 9 or not marks or any(b - a != 9 for a, b in zip(marks, marks[1:])):
        return None
    bg = {p[1, 1] if p[1, 1] != p[0, 0] else p[w - 1, h - 1]}
    top = [p[x, 1] for x in range(w) if x not in marks]
    box = max(set(top) - bg, key=top.count, default=None)
    if box is not None and top.count(box) * 2 > len(top):          # outlined: a box fills the top row; drop it
        bg.add(box)
    out = {}
    for i, m in enumerate(marks):
        if m + 8 >= w:
            break
        out[chr(33 + i)] = [sum(128 >> c for c in range(8) if p[m + 1 + c, 1 + r] not in bg) for r in range(8)]
    out[" "] = [0] * 8
    return out


# screen codes 0-127 of the lower/upper set as ASCII: @, a-z, [, pound, ], up arrow, left arrow, ' '-'?', a bar,
# A-Z, then graphics (left blank but for the vertical bar); None has no glyph in an ASCII font
MIXED = "@abcdefghijklmnopqrstuvwxyz[" + "\0]^_" + "".join(map(chr, range(32, 64))) + "-" + \
    "ABCDEFGHIJKLMNOPQRSTUVWXYZ" + "\0\0|" + "\0" * 34


def charset(font):
    """The 1,024 bytes of screen codes 0-127, lower/upper set, from glyphs(): what the README's typer shows."""
    assert len(MIXED) == 128
    return bytes(b for ch in MIXED for b in font.get(ch, [0] * 8))


def draw(font, lines, scale):
    im = Image.new("RGB", (40 * 8, len(lines) * 8), BG)
    p = im.load()
    for row, text in enumerate(lines):
        for col, ch in enumerate(text[:40]):
            g = font.get(ch) or font.get(ch.upper())
            for r, bits in enumerate(g or [0x7E, 0x42, 0x42, 0x42, 0x42, 0x42, 0x7E, 0] if ch != " " else [0] * 8):
                for c in range(8):
                    if bits & (128 >> c):
                        p[col * 8 + c, row * 8 + r] = FG
    return im.resize((im.width * scale, im.height * scale), Image.NEAREST)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--sheet", required=True)
    ap.add_argument("--scale", type=int, default=2)
    ap.add_argument("fonts", nargs="+")
    a = ap.parse_args(argv)
    rows, info, skipped = [], [], []
    for f in a.fonts:
        name = os.path.splitext(os.path.basename(f))[0]
        g = glyphs(f)
        if g is None:
            skipped.append(name)
            continue
        info.append([name, len(g), "a" in g])
        rows.append((name, draw(g, SAMPLE, a.scale)))
    if not rows:
        print(json.dumps({"error": "no 8x8 fonts", "skipped": skipped}))
        return 1
    lab, pad = 12 * a.scale, 6 * a.scale
    w = rows[0][1].width + 2 * pad
    sheet = Image.new("RGB", (w, sum(im.height + lab + 2 * pad for _, im in rows)), (0x6C, 0x5E, 0xB5))
    d = ImageDraw.Draw(sheet)
    y = 0
    for name, im in rows:
        d.text((pad, y + 2), name, fill=INK)
        sheet.paste(Image.new("RGB", (im.width + 2 * pad, im.height + 2 * pad), BG), (0, y + lab))
        sheet.paste(im, (pad, y + lab + pad))
        y += im.height + lab + 2 * pad
    sheet.save(a.sheet)
    print(json.dumps({"out": a.sheet, "fonts": info, "skipped": skipped}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
