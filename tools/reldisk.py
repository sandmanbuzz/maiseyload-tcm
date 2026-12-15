"""reldisk: build the release D64: the product PRG first, then the build line, the README pair and the
directory art (docs/design/release.md).

Every name is at most 16 PETSCII bytes. Text is written as given for $20-$5D (upper case, digits,
punctuation; `[` and `]` are PETSCII's own) and `{xx}` puts a raw byte, for graphics. Lower case, `\\`
(PETSCII has the pound sign there), `^`, `_`, `"` and $A0 (the pad byte) are refused, so art written in
ASCII cannot silently turn into other glyphs. DEL entries are locked (`DEL<`, type $C0) with no blocks.

CLI:
    python3 tools/reldisk.py --out build/release.d64 --name ZOOMIES --build "BUILD 1E3F" \\
        [--file ZOOMIES/TCM] [--prg PATH] [--on-file ZOOMIES-ON/TCM [--on-prg PATH]]
        [--readme PATH --readme-text PATH] [--art PATH]
--prg defaults to the hook as ldtool builds it from this tree; --on-prg to its screen-on build (SCRON), second
on the disk. --art is a text file, one line per entry
(blank lines skipped). Prints {"out", "entries": [[type, blocks, name], ...]}."""
import argparse
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "experiments", "gcr"))
import d64lay  # noqa: E402

PRG, SEQ, DEL_LOCKED = 0x82, 0x81, 0xC0
TYPES = {PRG: "PRG", SEQ: "SEQ", DEL_LOCKED: "DEL<"}
ID = b"TC"


def pet(text):
    """PETSCII bytes of a directory name (rules in the module doc); ValueError if it cannot be one."""
    out = bytearray()
    for m in re.finditer(r"\{([0-9a-fA-F]{2})\}|(.)", text, re.S):
        if m.group(1):
            b = int(m.group(1), 16)
            if b in (0x22, 0xA0) or b < 0x20:
                raise ValueError("%r: byte $%02X cannot be in a directory name" % (text, b))
            out.append(b)
            continue
        c = m.group(2)
        if not (0x20 <= ord(c) <= 0x5D) or c in '"\\':
            raise ValueError("%r: %r has no plain PETSCII glyph here; use {xx}" % (text, c))
        out.append(ord(c))
    if len(out) > 16:
        raise ValueError("%r: %d bytes, the limit is 16" % (text, len(out)))
    return bytes(out)


def build(name, build_line, prg, readme=None, readme_text=None, art=(), file=None, on=None):
    """The D64's bytes and its entries [(type, blocks, name bytes)] in directory order. name is the
    disk's; file, the first file's (default: name); on, (name, PRG) of the screen-on build, second."""
    d = d64lay.Disk(name=pet(name), ident=ID)
    d.add(pet(file or name), prg)
    if on:
        d.add(pet(on[0]), on[1])
    d.entry(del_entry(pet(build_line)))
    d.ents.append(build_line)
    if readme:
        d.add(b"README", readme)
    if readme_text:
        d.add(b"README TEXT", readme_text, ftype=SEQ)
    for line in art:
        d.entry(del_entry(pet(line)))
        d.ents.append(line)
    d._bam()                                                      # entry() may take a directory block
    bad = d64lay.validate(d.img)
    if bad:
        raise AssertionError(bad)
    return bytes(d.img), entries(d.img)


def del_entry(name):
    e = bytearray(32)
    e[2] = DEL_LOCKED
    e[5:21] = name.ljust(16, b"\xa0")
    return e


def entries(img):
    """[(type, blocks, name bytes)] of the directory, in order."""
    out, t, s = [], d64lay.DIRT, 1
    while t:
        o = d64lay.offset(t, s)
        blk = img[o:o + 256]
        for i in range(8):
            e = blk[32 * i:32 * i + 32]
            if e[2]:
                out.append((e[2], e[30] | e[31] << 8, bytes(e[5:21]).rstrip(b"\xa0")))
        t, s = blk[0], blk[1]
    return out


def hook_prg(scron=False):
    import contextlib
    import ldtool
    with contextlib.redirect_stdout(sys.stderr):                  # ldtool reports srv5's layout
        r = ldtool.build(ldtool.test_file(1), b"X", False, hook=True, ldname=b"H", scron=scron)
    return r["prg"]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", required=True)
    ap.add_argument("--name", required=True, help="the disk's name")
    ap.add_argument("--file", help="the first file's name (default: --name), e.g. ZOOMIES/TCM")
    ap.add_argument("--build", required=True, help="the build line, e.g. BUILD 1E3F")
    ap.add_argument("--prg", help="the product PRG (default: the hook, built from this tree)")
    ap.add_argument("--on-file", help="the screen-on build's name, e.g. ZOOMIES-ON/TCM (none: not on the disk)")
    ap.add_argument("--on-prg", help="the screen-on build's PRG (default: built from this tree)")
    ap.add_argument("--readme", help="the README typer PRG")
    ap.add_argument("--readme-text", help="the README text, written as a SEQ file")
    ap.add_argument("--art", help="directory art: one entry per line")
    a = ap.parse_args(argv)

    def rd(p):
        with open(p, "rb") as f:
            return f.read()
    art = []
    if a.art:
        with open(a.art, encoding="ascii") as f:
            art = [ln.rstrip("\n") for ln in f if ln.strip()]
    try:
        if a.on_prg and not a.on_file:
            raise ValueError("--on-prg needs --on-file")
        on = (a.on_file, rd(a.on_prg) if a.on_prg else hook_prg(scron=True)) if a.on_file else None
        img, ents = build(a.name, a.build, rd(a.prg) if a.prg else hook_prg(),
                          rd(a.readme) if a.readme else None, rd(a.readme_text) if a.readme_text else None, art, a.file, on)
    except (ValueError, AssertionError) as e:
        print(json.dumps({"error": str(e)}))
        return 1
    with open(a.out, "wb") as f:
        f.write(img)
    print(json.dumps({"out": a.out, "entries": [[TYPES.get(t, "$%02X" % t), n, nm.decode("latin-1")]
                                               for t, n, nm in ents]}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
