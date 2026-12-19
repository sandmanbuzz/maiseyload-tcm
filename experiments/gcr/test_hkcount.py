"""A directory entry whose block count is not its chain's length (backlog 2): the count bounds the hook's
prediction and is never the file's length, which is the chain's. Dir art, "0 blocks" entries and edited
directories all have such counts; v1.0 gave each to the ROM's LOAD (rst 4 after six commands: 22 s more
for 30 blocks, 43 s for 60).

Two disks with the same files on the same sectors, every file at $2000: one with the counts as FILES says,
one with every count right. The hook comes from the first; each LOAD goes through the test driver
(test_gcr_write.Hook: a JSR $FFD5 as DTB makes it, $2000-$CFFF filled first), every file of the first disk
in turn, then the same files in the same order from the second. Counts: too short (0, 1, one short, 20
short across tracks), too long (one, 5, 30, on tracks the next files share), a count past what fits below
$D000 (the ROM's, rst 7, as a real file that long is), one and two blocks, a full last block; and at $A000,
where 49 blocks fit, the edge: a count of 49 and of 50 on a short file, a file of 49 blocks counted 0 (grown
to the last block that fits), and one of 50 counted 0 (its 49th block has a link and no room: the ROM's).
Each LOAD: rst, the end address, ST, the bytes, the fill outside the file, $0200-$1FFF, the RAM under I/O
($D000-$DFFF), zero page against the same LOAD from the right disk; and its cycles against that LOAD: a count too long costs under LONG seconds, a count too short GROW seconds
a block the count missed (those come in chain order, one a command: the next block is an interleave on,
so about 2 of a track's sectors a revolution) and SHORT once.

A count too long may leave predicted blocks between the file's end and the count's place for it (ld.s facc;
v1.0 did the same and then fell back): bounded there, and printed.

    tools/ci/run.sh test-only T="experiments.gcr.test_hkcount"
    BREADBIN_CI_JIFFY=<dir> tools/ci/run.sh test-only T="experiments.gcr.test_hkcount"
"""
import os
import random
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_gcr_write as tw  # noqa: E402  (a module import: a class import would run its tests here too)
import d64lay  # noqa: E402

BASE = 0x2000
HIGH = 0xA000                       # 49 blocks fit below $D000 from here (ld.s jmx)
# name, blocks, bytes cut from the last block (0: full), the directory's count (None: right)
FILES = [
    (b"OK30", 30, 100, None),
    (b"Z30", 30, 100, 0),           # "0 blocks": grown from block 0
    (b"U30", 30, 100, 1),
    (b"M30", 30, 100, 29),          # one short: the last block alone is grown
    (b"P30", 30, 100, 31),          # one long
    (b"L30", 30, 100, 60),          # 30 long: the next file's blocks are predicted past the end
    (b"S60", 60, 7, 40),            # 20 short, the count's end inside a track
    (b"ONE0", 1, 100, 0),
    (b"ONE5", 1, 100, 5),
    (b"TWO0", 2, 250, 0),
    (b"TWO9", 2, 250, 9),
    (b"F0", 20, 0, 0),              # the last block full (its link's sector 255)
    (b"F25", 20, 0, 25),
    (b"HUGE", 12, 9, 300),          # past any fast load: the ROM's (rst 7), as before
    (b"FIT", 12, 9, 177),           # the most blocks that fit from $2000: fast
    (b"E49", 12, 9, 49),            # at $A000: the count just fits (fast), and
    (b"E50", 12, 9, 50),            # is one too many (rst 7)
    (b"GA49", 49, 160, 0),          # grown to the last block that fits (it ends at $CFFC)
    (b"GA50", 50, 100, 0),          # grown to a block with a link and no room for it whole: rst 4, the ROM's
]
AT = {b"E49": HIGH, b"E50": HIGH, b"GA49": HIGH, b"GA50": HIGH}     # the LOAD's address (the others BASE)
CYC = b"CY30"                       # 30 blocks counted 0, the last linked back to the first (test_cycle)
ZPSKIP = set(range(0xA0, 0xA6)) | {0x94, 0x95}  # the jiffy clock; the KERNAL's serial cells ($94/$95 CIOUT's, $A3-$A5 ACPTR's:
                                                # an upload leaves them, and a LOAD after the ROM's uploads again)


def body(name, blocks, cut):
    """The file. Past $D000 (GA50: the ROM stores it into the VIC's registers and their mirrors) every byte 0,
    but $1B for $D011 and 0 for $D015, as the driver sets them."""
    rnd, at = random.Random(name), AT.get(name, BASE)
    b = bytearray(rnd.randrange(256) for _ in range(254 * blocks - 2 - cut))
    for a in range(0xD000, at + len(b)):
        b[a - at] = 0x1B if a & 0x3F == 0x11 else 0
    return bytes([at & 255, at >> 8]) + bytes(b)


def set_count(img, name, n):
    t, s = d64lay.DIRT, 1
    while t:
        o = d64lay.offset(t, s)
        for e in range(8):
            if img[o + 32 * e + 2] & 0x80 and bytes(img[o + 32 * e + 5:o + 32 * e + 21]).rstrip(b"\xa0") == name:
                img[o + 32 * e + 30], img[o + 32 * e + 31] = n & 255, n >> 8
                return
        t, s = img[o], img[o + 1]
    raise KeyError(name)


class Count(tw.HookRes):
    """The release build's block path (RES, BST: the burst)."""
    BENCH = False
    ROM = {b"HUGE": 7, b"E50": 7, b"GA50": 4}      # the files the ROM loads, and why (rst)
    ROMR = {b"GA50": 7}     # and with the count right
    LONG = 1.5              # s: a count too long, over the right count's LOAD (FIT, 12 blocks counted 177 on a
                            # shared track: 1.2 s, each re-asked command's pre-step taken back)
    SHORT = 0.9             # s: a count too short, once (the count's last block asked again, no pre-step)
    GROW = 0.1              # s a block the count missed (interleave 10 of 17 sectors: 0.118 s, less the fast 0.035)
    FAULT = None
    test_res = None         # (HookRes's own)

    def poke(self, v, a, data):
        """Hook.poke, the emulator given a moment to leave the monitor: on a loaded host the next command
        can reach VICE before the x has, and its one prompt is then waited on as two."""
        for i in range(0, len(data), 32):
            v._cmd("> %04x %s" % (a + i, " ".join("%02x" % b for b in data[i:i + 32])))
        v._cmd("x", wait=0.15)

    def image(self, tag, prg, **kw):
        self.data = {n: body(n, b, c) for n, b, c, _ in FILES}
        self.data[CYC] = body(CYC, 30, 100)
        r, img = super().image(tag, body(b"X", 1, 100), after=[(n, self.data[n]) for n, *_ in FILES] + [(CYC, self.data[CYC])],
                               fault=self.FAULT, **kw)       # (X, the class's own file, is not loaded here: one block)
        d = bytearray(r["d64"])
        ch = d64lay.chain_of(d, CYC)[0]
        self.cyc_tracks = len({t for t, _ in ch})
        self.assertGreater(self.cyc_tracks, 1, "CY30 on one track: its loop would be the track's own")
        o = d64lay.offset(*ch[-1])
        d[o:o + 2] = bytes(ch[0])                           # the loop, on both disks
        set_count(d, CYC, 0)
        self.right = img[:-4] + "_right.d64"
        self.right_img = bytes(d)
        with open(self.right, "wb") as f:
            f.write(d)
        for n, b, _, cnt in FILES:
            self.assertEqual(len(d64lay.chain_of(self.right_img, n)[0]), b)
            if cnt is not None:
                set_count(d, n, cnt)
        with open(img, "wb") as f:
            f.write(d)
        self.tracks = {n: sorted({t for t, _ in d64lay.chain_of(self.right_img, n)[0]}) for n, *_ in FILES}
        return r, img

    def one(self, v, L, name, blocks, cnt, edv=0):
        """edv 0: no error channel read after the LOAD (RES: srv5 stays for the next one); 8: read (the DOS back).
        Returns (cycles, what is wrong, zero page after it)."""
        prg, at = self.data[name], AT.get(name, BASE)
        self.poke(v, L["rst"], b"\xee")
        rec = self.step(v, L, name=name, secs=900, edv=edv, xy=at)
        n = len(prg) - 2
        end = at + n
        what = "%s (%d blocks, count %s, tracks %s)" % (name.decode(), blocks, cnt, self.tracks[name])
        mem = self.peek(v, BASE, 0xD000 - BASE)                 # the driver's fill: each page's number
        got = mem[at - BASE:]
        rom = self.ROM.get(name, 0) if cnt is not None else self.ROMR.get(name, 0)
        # a count too long: its predicted blocks may land up to the count's last block's place, never past it
        top = min(0xD000, end if cnt is None or cnt <= blocks or rom else max(end, at - 2 + 254 * (cnt - 1)))
        dirty = sum(mem[a - BASE] != a >> 8 for a in range(min(end, 0xD000), top))
        hrs = self.peek(v, L["hrs"])[0] if "hrs" in L else 0
        print("hkcount %s: rst %d nacc %d ncmd %d nrej %d nres %d, %.2f s (srv5 resident %d), %d bytes between the end "
              "and the count's" % (what, rec["rst"], rec["nacc"], rec["ncmd"], rec["nrej"], self.peek(v, L["nres"])[0],
                                   rec["cycles"] / self.hz(), hrs, dirty), file=sys.stderr)
        bad = []
        if rec["rst"] != rom:
            bad.append("rst %d" % rec["rst"])
        if rec["c"] or rec["st"] & 0xBF or rec["xy"] != end or rec["ae"] != end or rec["01"] != 0x37 or rec["jiffy"] != 1:
            bad.append("the return %s" % rec)
        if got[:n] != prg[2:2 + len(got)]:
            bad.append("%d wrong bytes in the file" % sum(a != b for a, b in zip(got[:n], prg[2:])))
        if any(mem[a - BASE] != a >> 8 for a in list(range(BASE, at)) + list(range(top, 0xD000))):
            bad.append("the fill below $%04x or past $%04x" % (at, top))
        if self.peek(v, 0xD000, 0x1000) != self.under:
            bad.append("the RAM under I/O")
        if rec["low"]:
            bad.append("$0200-$1FFF at %s" % ["%04x" % a for a in rec["low"][:8]])
        if rec["err"] not in (b"00", b"\x00\x00"):
            bad.append("the error channel %r" % rec["err"])
        return rec["cycles"], ["%s: %s" % (what, b) for b in bad], self.peek(v, 0, 256)

    def test_counts(self):
        v, r, _ = self.start("cnt" + ("15" if self.RG15 else ""))
        L = r["labels"]
        only = os.environ.get("HOOK_COUNT_ONLY", "").split(",")      # lab: a subset, in FILES' order
        files = [f for f in FILES if only == [""] or f[0].decode() in only]
        cyc, ref, bad, zp = {}, {}, [], {}
        self.under = self.peek(v, 0xD000, 0x1000)                   # the hook's drive code and SAVE, under I/O
        try:
            for name, blocks, _, cnt in files:
                cyc[name], b, zp[name] = self.one(v, L, name, blocks, cnt)
                bad += b
            for name, blocks, cnt in ((b"Z30", 30, 0), (b"L30", 30, 60), (b"OK30", 30, None), (b"S60", 60, 40)):
                bad += self.one(v, L, name, blocks, cnt, edv=8)[1]      # and from the DOS, its error channel read after
            v._cmd('attach "%s" 8' % self.right)                        # the same disk, every count right
            v._cmd("x", wait=2)
            for name, blocks, _, cnt in files:
                ref[name], b, z = self.one(v, L, name, blocks, None)
                bad += b
                if cnt is not None and not self.ROM.get(name) and not self.ROMR.get(name):   # (the ROM's LOAD leaves its own)
                    diff = ["%02x" % i for i in range(2, 256) if z[i] != zp[name][i] and i not in ZPSKIP]
                    if diff:
                        print("hkcount %s: zero page differs at %s" % (name.decode(), diff), file=sys.stderr)
                        bad.append("%s: zero page not as after the right count's LOAD at %s" % (name.decode(), diff))
        finally:
            v.close()
        for name, blocks, _, cnt in files:
            if cnt is None or self.ROM.get(name) or self.ROMR.get(name):
                continue
            lim = self.LONG if cnt >= blocks else self.SHORT + self.GROW * (blocks - cnt)
            more = (cyc[name] - ref[name]) / self.hz()
            print("hkcount %s: %+.2f s on the right count's %.2f s (limit %.2f)" % (
                name.decode(), more, ref[name] / self.hz(), lim), file=sys.stderr)
            if more > lim:
                bad.append("%s: %.2f s more than with a right count" % (name.decode(), more))
        self.assertEqual(bad, [])


    def test_cycle(self):
        """CY30's last block links back to its first: a loop no count ends. The hook must give up within one
        pass of the chain (rst 8, a grown chain back on its first track), not after the 177 blocks that fit.
        The ROM's LOAD that follows never ends on such a disk, as on any C64: the test stops there."""
        v, r, _ = self.start("cyc" + ("15" if self.RG15 else ""))
        L = r["labels"]
        try:
            self.poke(v, L["rst"], b"\xee")
            self.poke(v, L["dedv"], bytes([0]))
            self.poke(v, L["dnm"], CYC)
            self.poke(v, L["dnl"], bytes([len(CYC)]))
            self.poke(v, L["dfil"], bytes([1, 8, 0, 0, BASE & 255, BASE >> 8]))
            self.poke(v, L["ddone"], b"\x00")
            self.poke(v, L["dgo"], b"\x01")
            self.wait(v, lambda: self.peek(v, L["rst"])[0] not in (0xEE, 0) or self.peek(v, L["ddone"])[0] == 1, 300,
                      "the hook's answer to a looped chain", L)        # (rst 0 while it loads; a LOAD that ends: wrong)
            rst, nacc, ncmd = (self.peek(v, L[k])[0] for k in ("rst", "nacc", "ncmd"))
            print("hkcount %s: rst %d nacc %d ncmd %d (%d tracks)" % (CYC.decode(), rst, nacc, ncmd, self.cyc_tracks), file=sys.stderr)
            self.assertEqual(rst, 8, "a broken chain")
            self.assertEqual(nacc, 30, "one pass of the chain")
            self.assertLessEqual(ncmd, 30 + self.cyc_tracks + 4)
        finally:
            v.close()


class CountNtsc(Count):
    EXTRA = ("-ntsc",)
    RG15 = 1


class CountK6(Count):
    """JiffyDOS's 1541's layout (interleave 6, nothing off on a wrap): a grown file's next block is 6 sectors on."""
    K = 6
    DEC = 0


class CountOn(Count):
    """The screen-on build's (no BST: the ATN-paced send, the path that takes rescued blocks)."""
    SCRON = True
    PARK = 9


class CountOnRescue(CountOn):
    """ld.s's rescue fault on track 21, M30's second: every other record there arrives marked rescued (as the
    hardware's late blocks are; VICE sends none). A rescued block has no sector id of its own, and only the
    directory's count tells a mislabelled one's chain from the file's: once one is placed the count must
    hold, so M30 (one short) is a broken chain (rst 8) and the ROM's, as in v1.0. The other files do not
    touch track 21."""
    FAULT = {"RSCT": 21, "MISS": 5, "MISSL": 9}
    ROM = {**Count.ROM, b"M30": 8}

    def image(self, tag, prg, **kw):
        r, img = super().image(tag, prg, **kw)
        self.assertEqual([n for n, t in self.tracks.items() if 21 in t], [b"M30"])
        return r, img


if __name__ == "__main__":
    unittest.main()
