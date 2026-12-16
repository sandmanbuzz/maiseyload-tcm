"""iecvice: the IEC lines of a VICE run, rebuilt from exec tracepoints, in the hardware ring's format.

`tools/dtb.py run --iec DIR` keeps, for the LOAD benchmark, what the monitor printed (DIR/iec-STD-load.txt.gz)
and the memory both CPUs could run (DIR/mem-STD-*.bin). It sets an exec tracepoint on every instruction in
that memory that stores to a bus port (sites(): CIA 2 $DD00/$DD02 on the C64, VIA 1 $1800/$1802 on drive 8),
and store tracepoints on the ports themselves to count against. The loader uploads its drive code during the
LOAD, so dtb.py first runs the LOAD once with the store tracepoints alone and takes more sites from the
hits there whose printed instruction agrees (harvest(): DIR/sites-STD-scout.json).

Why exec and not store tracepoints: a store hit prints whichever CPU's context VICE has at hand when it
catches the drive up, so its instruction and registers are often the other CPU's. An exec hit prints the
instruction about to run and the registers it will store, and its address always matches. This replays the
exec hits that are stores to a port and writes the wired-AND line levels after each one that changes them:

    [cycle, lines, pc]   lines: bit 4 CLK, bit 5 DATA, bit 6 ATN, 1 = released (the debug stream's flags)

pc is the storing instruction's address; a drive store's is 0x10000 + its address. cycle is VICE's computer
clock at the store's write cycle (the instruction's first cycle + 3, + 4 indexed). Drive hits carry the
computer's clock too; where VICE runs the drive in a burst, several drive hits share one stamp (counted in
"tied"): a drive edge lands at or before the computer's next look at the port, which is when it can see it.

An exec hit prints the bytes of the bank that runs (RAM under the KERNAL or the
ROM): a site in both images fires for either, and only the bank whose bytes are a store counts. Exec hits on a site whose memory
changed since the scan decode as other instructions and are skipped. "check" compares the stores replayed
with the store tracepoints' count per port register: they agree, except that a store tracepoint does not
print for a store whose exec hit came just before the monitor stopped the machine (dtb.py reads the screen
through the monitor during the LOAD); the exec hit stands, and those are counted in "cut_by_monitor".

The 1541's ATN acknowledge is modelled as the hardware has it: drive 8 holds DATA while ATN is held and
ATNA (port B bit 4) is 0, or while ATN is free and ATNA is 1. A pin whose direction bit is input reads 1
(VICE's rule): an input bit on either side holds its line.

    python3 tools/iecvice.py DIR --std pal --bytes 44956 --out DIR/edges-pal-load.json.gz
"""
import argparse
import gzip
import json
import os
import re
import sys
from collections import Counter

KHZ = {"pal": 985.248, "ntsc": 1022.727}
CLK, DATA, ATN = 0x10, 0x20, 0x40
EXEC = re.compile(r"\(Trace  exec ([0-9a-f]{4})\)[^\n]*\n\.(C|8):([0-9a-f]{4})  ((?:[0-9A-F]{2} )+)[^\n]*?"
                  r"- A:([0-9A-F]{2}) X:([0-9A-F]{2}) Y:([0-9A-F]{2}) SP:\S+ \S+\s+(\d+)")
STORE_HIT = re.compile(r"\(Trace store ([0-9a-f]{4})\)")
STORE_LINE = re.compile(r"\(Trace store ([0-9a-f]{4})\)[^\n]*\n\.(C|8):([0-9a-f]{4})  ((?:[0-9A-F]{2} )+)[^\n]*?"
                        r"- A:([0-9A-F]{2}) X:([0-9A-F]{2}) Y:([0-9A-F]{2})")
# opcode: (register, index register); absolute stores only (the ports have no zero page)
STORE = {0x8D: ("a", None), 0x9D: ("a", "x"), 0x99: ("a", "y"), 0x8E: ("x", None), 0x8C: ("y", None),
         0x8F: ("ax", None)}
C64_PORT = (0xDD00, 0xDD02)
DRV_PORT = (0x1800, 0x1802)
# image: (base, side)
IMAGES = {"c64ram": (0, "C"), "c64rom": (0xE000, "C"), "drvram": (0, "8"), "drvrom": (0xC000, "8")}


def port(side, t):
    """The port register a store target reaches, or None. VIA 1 repeats every 16 bytes up to $1BFF."""
    if side == "8" and 0x1800 <= t < 0x1C00:
        t = 0x1800 | t & 0x0F
    lo, hi = C64_PORT if side == "C" else DRV_PORT
    return t if lo <= t <= hi else None


def sites(mem):
    """Every instruction-shaped store to a bus port in the images (names as IMAGES; any may be missing).
    Data that happens to look like a store costs a tracepoint that never fires. [{side, pc, bank, op, target}]"""
    out = []
    for name, (base, side) in IMAGES.items():
        b = mem.get(name)
        for i in range(len(b) - 2 if b else 0):
            if b[i] in STORE:
                t = port(side, b[i + 1] | b[i + 2] << 8)
                if t is not None:
                    out.append({"side": side, "pc": base + i, "bank": name, "op": b[i], "target": t})
    return out


def harvest(text):
    """Sites from store hits: those whose printed instruction is a store to the address the hit names.
    The printed context is often the other CPU's, so a hit counts only when it agrees; one agreeing hit
    per site is enough. [{side, pc, bank: "scout", op, target}]"""
    out = {}
    for m in STORE_LINE.finditer(text):
        addr, side, pc, bs, ra, rx, ry = m.groups()
        s = store(side, bytes.fromhex(bs.replace(" ", "")), int(ra, 16), int(rx, 16), int(ry, 16))
        if s and s[0] == port(side, int(addr, 16)):
            out[side, int(pc, 16)] = {"side": side, "pc": int(pc, 16), "bank": "scout", "op": int(bs[:2], 16),
                                      "target": s[0]}
    return [out[k] for k in sorted(out)]


def execs(text):
    """[(cycle, side, pc, opcode bytes, a, x, y)] for every exec hit, in order."""
    out = []
    for m in EXEC.finditer(text):
        head, side, pc, bs, ra, rx, ry, cyc = m.groups()
        assert head == pc, "iecvice: exec hit at %s printed %s" % (head, pc)
        out.append((int(cyc), side, int(pc, 16), bytes.fromhex(bs.replace(" ", "")),
                    int(ra, 16), int(rx, 16), int(ry, 16)))
    return out


def store(side, op, a, x, y):
    """(port register, byte stored, write-cycle offset) if op is a store to a bus port, else None."""
    if len(op) != 3 or op[0] not in STORE:
        return None
    reg, idx = STORE[op[0]]
    t = port(side, (op[1] | op[2] << 8) + {"x": x, "y": y}.get(idx, 0) & 0xFFFF)
    if t is None:
        return None
    return t, (a & x if reg == "ax" else {"a": a, "x": x, "y": y}[reg]), 4 if idx else 3


def lines(c64, drv):
    """Wired-AND levels (1 = released) from CIA 2 port A and drive 8's port B, each (data, ddr)."""
    pa = (c64[0] | ~c64[1]) & 0xFF
    pb = (drv[0] | ~drv[1]) & 0xFF
    atn = pa & 0x08 != 0                               # the 7406 inverts: a 1 out holds the line
    held_clk = pa & 0x10 or pb & 0x08
    held_data = pa & 0x20 or pb & 0x02 or (atn != (pb & 0x10 != 0))
    return (0 if atn else ATN) | (0 if held_clk else CLK) | (0 if held_data else DATA)


def rebuild(hits, c64=(0x00, 0x3F), drv=(0x00, 0x1A)):
    """(edges, summary). c64 and drv: the ports' (data, ddr)
    before the first store (the idle KERNAL and 1541 DOS values; a first store settles each)."""
    c64, drv = list(c64), list(drv)
    cur = lines(c64, drv)
    edges, n, other, tied, last = [], Counter(), 0, 0, None
    for cyc, side, pc, op, a, x, y in hits:
        s = store(side, op, a, x, y)
        if s is None:
            other += 1
            continue
        t, v, dc = s
        n["%04x" % t] += 1
        if side == "8":
            tied += last == cyc
            last = cyc
        p = c64 if side == "C" else drv
        if t & 0x0F == 0:
            p[0] = v
        elif t & 0x0F == 2:
            p[1] = v
        else:
            continue                                   # $DD01 / $1801: port B / port A, not the bus
        now = lines(c64, drv)
        if now != cur:
            edges.append([cyc + dc, now, pc if side == "C" else 0x10000 | pc])
            cur = now
    return edges, {"stores": dict(sorted(n.items())), "not_stores": other,
                   "tied": tied, "edges": len(edges)}


# only hits that print the C64 line: a store hit may print the drive's context and clock instead
MARK = re.compile(r"\(Trace (store) (d020)\)[^\n]*\n\.C:[^\n]*?(\d+)\n")


def marks(text):
    """DTB's timer window: [(cycle, "store d020")]. DTB sets the border and starts the
    TOD clock just before the JSR, and reads the TOD and resets the border just after (its docs.txt)."""
    return [(int(c), "%s %s" % (k, a)) for k, a, c in MARK.findall(text)]


def window(edges, border, khz, nbytes=None):
    """DTB's timer window from the cycles of its border writes and of the bus edges: the longest gap between
    border writes (on just before its timer starts, off just after it stops), or None without two writes."""
    if len(border) < 2:
        return None
    on, off = max(zip(border, border[1:]), key=lambda p: p[1] - p[0])
    inw = [c for c in edges if on <= c <= off]
    w = {"on": on, "off": off, "cycles": off - on, "ms": round((off - on) / khz, 1),
         "edges_before": sum(c < on for c in edges), "edges_after": sum(c > off for c in edges),
         "bus_ms": round((inw[-1] - inw[0]) / khz, 1) if inw else 0}
    if nbytes and off > on:
        w["bps"] = round(nbytes * khz * 1000 / (off - on))
    return w


def analyse(d, std, op="load", nbytes=None):
    """The summary for DIR d (and the edges): replay, the store-tracepoint check and the e2e."""
    with gzip.open(os.path.join(d, "iec-%s-%s.txt.gz" % (std, op)), "rt", encoding="utf-8") as f:
        text = f.read()
    edges, s = rebuild(execs(text))
    want = Counter(a for a in STORE_HIT.findall(text) if port("C", int(a, 16)) or port("8", int(a, 16)))
    # dtb.py reads the screen through the monitor while the LOAD runs; a store whose exec hit came just
    # before the monitor stopped the machine runs on resume without its store tracepoint printing
    cut = len(re.findall(r"\n\.[C8]:[0-9a-f]{4}  (?:8[CDEF]|9[9D]) [^\n]*\n\(C:\$", text))
    short = sum(s["stores"].get(k, 0) - want.get(k, 0) for k in set(want) | set(s["stores"]))
    s["check"] = {"store_tracepoints": dict(sorted(want.items())), "cut_by_monitor": cut,
                  "ok": all(s["stores"].get(k, 0) >= want.get(k, 0) for k in want) and 0 <= short <= cut}
    mk = marks(text)
    if mk:
        s["marks"] = [[c, k] for c, k in mk]
        w = window([e[0] for e in edges], [c for c, k in mk if k == "store d020"], KHZ[std], nbytes)
        if w:
            s["window"] = w
    if edges:
        cyc = edges[-1][0] - edges[0][0]
        s["e2e"] = {"cycles": cyc, "ms": round(cyc / KHZ[std], 1)}
        if nbytes and cyc:
            s["e2e"]["bps"] = round(nbytes * KHZ[std] * 1000 / cyc)
    return edges, s


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("dir", help="the directory dtb.py --iec wrote")
    ap.add_argument("--std", choices=sorted(KHZ), required=True)
    ap.add_argument("--op", default="load")
    ap.add_argument("--bytes", type=int, help="bytes moved, for a first-to-last-edge B/s")
    ap.add_argument("--out", help="write the edges here (.json.gz)")
    a = ap.parse_args(argv)
    edges, s = analyse(a.dir, a.std, a.op, a.bytes)
    if a.out:
        with gzip.open(a.out, "wt", encoding="utf-8") as f:
            json.dump({"format": "[cycle, lines (bit4 CLK, bit5 DATA, bit6 ATN; 1 = released), pc]",
                       "std": a.std, "khz": KHZ[a.std], **s, "list": edges}, f)
    print(json.dumps(s))
    return 0 if edges and s["check"]["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
