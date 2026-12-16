"""reldisk: build the release D64: the product PRG first, then the build line, the README pair and the
directory art (docs/design/release.md).

Every name is at most 16 PETSCII bytes. Text is written as given for $20-$5D (upper case, digits,
punctuation; `[` and `]` are PETSCII's own) and `{xx}` puts a raw byte, for graphics. Lower case, `\\`
(PETSCII has the pound sign there), `^`, `_`, `"` and $A0 (the pad byte) are refused, so art written in
ASCII cannot silently turn into other glyphs. DEL entries are locked (`DEL<`, type $C0) with no blocks.

CLI:
    python3 tools/reldisk.py --out build/release.d64 --name MAISEYLOAD --build "BUILD 1E3F" \\
        [--file MAISEYLOAD/TCM] [--prg PATH] [--on-file MANXLOAD/TCM [--on-prg PATH] [--on-note "MANX: SCREEN ON"]]
        [--readme PATH | --typer] [--readme-text PATH | --story --ratio 20 --load 8,174 --save 3,079] [--art PATH]
--typer puts our reader (release/typer.s) as README; --story writes README TEXT from release/readme.txt, its @KEY@
from --name, --build, --on-file and the two figures, which have no default: they come from the tagged
PRG's claim run.
--prg defaults to the hook as ldtool builds it from this tree; --on-prg to its screen-on build (SCRON), second
on the disk, with --on-note as a DEL line right under it, saying what it is. --art is a text file, one line per entry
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


STFLAG = 0x03ff  # the stage's fallback flag: lane D's $02A7 is the first byte of the hook's live stub
                 # (a stage RUN with the hook resident broke it); $03FC-$03FF is free on a stock C64


def build(name, build_line, prg, readme=None, readme_text=None, art=(), file=None, on=None, stage=None,
          info=None, **fault):
    """The D64's bytes and its entries [(type, blocks, name bytes)] in directory order. name is the
    disk's; file, the first file's (default: name); on, (name, PRG[, note]) of the screen-on build, second,
    and note a DEL line right under it.
    stage (lab, the boot-stage spike; release.md "Boot stage spike"): the name the hook goes on the disk
    under, at interleave 13; the first file is then lane D's stage (ldb.s by ldboot.stage), which pulls the
    hook over fastboot1541's wire and starts it at 2061. info, a dict, gets the stage's bytes, labels and
    the hook's chain; fault, ldboot.stage's test faults (ck_xor, sig)."""
    d = d64lay.Disk(name=pet(name), ident=ID)
    if stage:
        import ldboot
        import ldtool
        c2 = d.add(pet(stage), prg, ldboot.IL)
        code, lb = ldboot.stage(c2[0][0], c2[0][1], pet(stage), len(c2),
                                ldboot.chain_xor(d.img, c2) ^ fault.get("ck_xor", 0), fault.get("sig", ldboot.SIG),
                                STFLAG, True, prg[0] + 256 * prg[1] + len(prg) - 2)
        d.add(pet(file or name), code)
        ldtool.dir_first(d, pet(file or name))
        if info is not None:
            info.update(stage=code, labels=lb, chain=c2)
    else:
        d.add(pet(file or name), prg)
    if on:
        d.add(pet(on[0]), on[1])
        if len(on) > 2 and on[2]:
            d.entry(del_entry(pet(on[2])))
            d.ents.append(on[2])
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


COLS = 39                       # a 40th character wraps the cursor, and the CR after it leaves a blank line
STORY = os.path.join(ROOT, "release", "readme.txt")
KRLOOP = os.path.join(ROOT, "experiments", "gcr", "krloop.inc")


def krill_notice():
    """Krill's BSD-3 conditions and disclaimer as krloop.inc carries them (from "Redistribution"), one string:
    the binary carries his loop, so the disk's documentation reproduces the notice (condition 2)."""
    with open(KRLOOP, encoding="ascii") as f:
        lines = [ln[1:].strip() for ln in f if ln.startswith(";   ")]
    text = " ".join(lines)
    i = text.index("Redistribution")
    return text[i:]


def wrap(text, cols=COLS):
    out, line = [], ""
    for w in text.split():
        if line and len(line) + 1 + len(w) > cols:
            out.append(line)
            line = w
        else:
            line = (line + " " + w) if line else w
    return out + [line] if line else out


def story(subs, path=STORY):
    """README TEXT's bytes: path's text with @KEY@ from subs (KRILL from krloop.inc), a CR a line, in PETSCII
    for the lower/upper set (an ASCII capital is $C1-$DA).
    ValueError on a key left over, a line over COLS, or a character with no plain PETSCII glyph."""
    with open(path, encoding="ascii") as f:
        text = f.read()
    subs = dict(subs, KRILL="\n".join(wrap(krill_notice().upper())))
    text = re.sub(r"@([A-Z]+)@", lambda m: str(subs[m.group(1)]) if m.group(1) in subs else m.group(0), text)
    left = re.findall(r"@[A-Z]+@", text)
    if left:
        raise ValueError("readme: not given: %s" % ", ".join(sorted(set(left))))
    out = bytearray()
    for n, line in enumerate(text.split("\n")[:-1] if text.endswith("\n") else text.split("\n"), 1):
        if len(line) > COLS:
            raise ValueError("readme line %d: %d columns, the limit is %d: %r" % (n, len(line), COLS, line))
        for c in line:
            if not (0x20 <= ord(c) <= 0x5D or "a" <= c <= "z") or c == "\\":
                raise ValueError("readme line %d: %r has no plain PETSCII glyph" % (n, c))
        out += line.swapcase().encode("ascii") + b"\r"
    return bytes(out).translate(CAPS)       # the typer's lower/upper set: PETSCII $41 is an a, $C1 an A


CAPS = bytes(c + 0x60 if 0x61 <= c <= 0x7A else c for c in range(256))   # PETSCII capitals are $C1-$DA


def ascii_of(text):
    """README TEXT's PETSCII back as ASCII (tests)."""
    return bytes(c - 0x80 if 0xC1 <= c <= 0xDA else c + 0x20 if 0x41 <= c <= 0x5A else c for c in text).decode("ascii")


def del_entry(name):
    """A closed, locked DEL entry with 0 blocks. Its chain starts at the directory's first block (18/1): the
    DOS's V follows every closed entry's chain, and from track 0 it stops with 66 ILLEGAL TRACK OR SECTOR.
    V marks a block used however many chains reach it, so sharing the directory's is harmless."""
    e = bytearray(32)
    e[2] = DEL_LOCKED
    e[3], e[4] = d64lay.DIRT, 1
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


def hook_build(scron=False):
    """ldtool's build of the product hook: prg, labels (the tests read rst and nacc by label)."""
    import contextlib
    import ldtool
    with contextlib.redirect_stdout(sys.stderr):                  # ldtool reports srv5's layout
        return ldtool.build(ldtool.test_file(1), b"X", False, hook=True, ldname=b"H", scron=scron)


def hook_prg(scron=False):
    return hook_build(scron)["prg"]


TYPER = os.path.join(ROOT, "release", "typer.s")
FONT = os.path.join(ROOT, "release", "hoshi.png")      # CC0, docs/design/release.md; hoshi.chr is made from it


def typer_prg():
    """The README reader (release/typer.s), assembled: a PRG at $0801."""
    import subprocess
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        obj, out, cfg = (os.path.join(tmp, n) for n in ("t.o", "t.prg", "t.cfg"))
        with open(cfg, "w") as f:
            f.write("MEMORY { M: start=$07ff, size=$f801, file=%O; }\nSEGMENTS { CODE: load=M, type=rw; }\n")
        subprocess.run(["ca65", TYPER, "-o", obj], check=True)
        subprocess.run(["ld65", "-C", cfg, obj, "-o", out], check=True)
        with open(out, "rb") as f:
            return f.read()


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", required=True)
    ap.add_argument("--name", required=True, help="the disk's name")
    ap.add_argument("--file", help="the first file's name (default: --name), e.g. MAISEYLOAD/TCM")
    ap.add_argument("--build", required=True, help="the build line, e.g. BUILD 1E3F")
    ap.add_argument("--prg", help="the product PRG (default: the hook, built from this tree)")
    ap.add_argument("--on-file", help="the screen-on build's name, e.g. MANXLOAD/TCM (none: not on the disk)")
    ap.add_argument("--on-note", help="a DEL line under the screen-on build, e.g. \"MANX: SCREEN ON\"")
    ap.add_argument("--on-prg", help="the screen-on build's PRG (default: built from this tree)")
    ap.add_argument("--readme", help="the README typer PRG")
    ap.add_argument("--readme-text", help="the README text, written as a SEQ file")
    ap.add_argument("--typer", action="store_true", help="README: our reader, built from release/typer.s")
    ap.add_argument("--story", action="store_true", help="README TEXT from release/readme.txt (needs --ratio, --load, --save)")
    ap.add_argument("--ratio", help="the claim's LOAD as a multiple of the KERNAL's, as printed, e.g. 20 (DTB's ratio)")
    ap.add_argument("--load", help="the claim's LOAD figure as printed, e.g. 8,174 (B/s)")
    ap.add_argument("--save", help="the claim's SAVE figure as printed, e.g. 3,079 (B/s)")
    ap.add_argument("--art", help="directory art: one entry per line")
    ap.add_argument("--stage", help="lab: the first file is the boot stage; the hook goes on the disk under this name")
    a = ap.parse_args(argv)

    def rd(p):
        with open(p, "rb") as f:
            return f.read()
    art = []
    if a.art:
        with open(a.art, encoding="ascii") as f:
            art = [ln.rstrip("\n") for ln in f if ln.strip()]
    try:
        if (a.on_prg or a.on_note) and not a.on_file:
            raise ValueError("--on-prg and --on-note need --on-file")
        if a.typer and a.readme or a.story and a.readme_text:
            raise ValueError("--typer with --readme, or --story with --readme-text")
        if a.story and not (a.ratio and a.load and a.save):
            raise ValueError("--story needs --ratio, --load and --save (the tagged PRG's claim run)")
        subs = {"NAME": a.name, "BUILD": a.build, "RATIO": a.ratio, "LOAD": a.load, "SAVE": a.save}
        if a.on_file:
            subs["ONFILE"] = a.on_file
        readme = typer_prg() if a.typer else rd(a.readme) if a.readme else None
        text = story(subs) if a.story else rd(a.readme_text) if a.readme_text else None
        on = (a.on_file, rd(a.on_prg) if a.on_prg else hook_prg(scron=True), a.on_note) if a.on_file else None
        img, ents = build(a.name, a.build, rd(a.prg) if a.prg else hook_prg(),
                          readme, text, art, a.file, on, a.stage)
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
