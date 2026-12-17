"""Disk changes through the installed hook, asserted (owner, 2026-12-16: a disk change and LOAD"*" is the
A-number-one use case, "as solid as we can make it"; a quiet fallback to the ROM is a defect).

Swap: a fixed matrix. Boot the release disk (LOAD"*",8,1 and RUN typed), then for each disk of a synthetic
corpus: attach it and LOAD "*" as the very first access, then ":*", "0:*", "*X" and a named file; swap away
and back, LOAD"$" (the ROM's path) and "*" again. Same-ID swaps are in it (a disk with the release disk's ID
"TC", two disks sharing "S2"), a second directory block, a first file below $0801, at $0801, at $C000, a
140-block file, interleaves 1, 10 and 17, a first file at track 35. Then SAVE as the first access after a
swap to a same-ID disk, read back, and the D64 checked on the host after a detach (d64lay.validate, the
chain's bytes).

Walk: a seeded random walk over the same corpus plus two writable disks: swaps, LOAD "*" (every spelling),
named LOADs, LOAD"$", SAVE, scratch, RUN/STOP inside a 140-block LOAD (real keys, warp off), and detaches
that check every disk against the host's D64. Expected bytes come from the walk's model of each disk,
which the host's D64 checks at every detach; the seed and the steps are printed. HOOK_SWAP_SEED and
HOOK_SWAP_STEPS (run.sh passes HOOK_*) pick another walk; the gate runs seed 1.

Every LOAD: the destination filled with $A5 first, $0801 holding 00 00 (BASIC's relink writes nothing),
then the exact bytes, the end address ($AE/$AF), ST and the hook's rst: 0 (fast) for every LOAD the hook
takes ($0340, in the cassette buffer, too), $EE (untouched) for "$", 9 or 0 for a stopped one. Every SAVE: through the hook's fast path (the ROM's
ISAVE, sorig, counted at $03E0).

    tools/ci/run.sh test-only T="tests.test_swap_vice"
    BREADBIN_CI_JIFFY=<dir> BREADBIN_CI_JIFFY_PARTS=drive tools/ci/run.sh test-only T="tests.test_swap_vice"
    HOOK_SWAP_SEED=7 HOOK_SWAP_STEPS=120 tools/ci/run.sh test-only T="tests.test_swap_vice.Walk"
"""
import os
import random
import sys
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_release_vice as trv  # noqa: E402  (module imports: a class import would run its tests here too)
from vicetest import Vice  # noqa: E402
import reldisk  # noqa: E402
import d64lay  # noqa: E402

def R():                                  # (a module-level name for Release would make unittest run its tests here)
    return trv.Release
FAST, ROM, STOP = 0, 0xEE, 9
CNT = 0x03EF                    # the SAVE fallback count: $03E0 INC CNT, JMP the ROM's ISAVE (the stub owns $02A7-$033B)
BIG = b"BIG"
HAND = os.environ.get("HOOK_SWAP_HAND") == "1"     # the walk also hands LOADs to the ROM (missing names, no disk)


def prg(la, n, tag):
    """A PRG of n bytes at la, its bytes the tag's own; at $0801 its first link 0 (BASIC's relink stops)."""
    rnd = random.Random(tag)
    b = bytearray(rnd.getrandbits(8) for _ in range(n))
    if la == 0x0801:
        b[0:2] = b"\x00\x00"
    return bytes([la & 255, la >> 8]) + bytes(b)


def disk(ident, files, name=None):
    """files: [(name, la, bytes, interleave, at)]. Returns (image, [names in directory order], {name: prg})."""
    d = d64lay.Disk(name=name or b"SWAP " + ident, ident=ident)
    out = {}
    for n, la, size, k, at in files:
        p = prg(la, size, ident + b"/" + n)
        d.add(n, p, k=k, at=at)
        out[n] = p
    return bytes(d.img), [n for n, *_ in files], out


def corpus():
    """{key: (image, slots, files)}: the release disk and the synthetic ones."""
    r = reldisk.hook_build()
    rel, _ = reldisk.build(R().NAME, R().BUILD, hook=R().HOOK, prg=r["prg"], readme_text=b"HELLO\r", art=R().ART,
                           file=R().FILE, on=(R().ON, reldisk.hook_prg(scron=True), R().NOTE))
    names = [R().FILE.encode(), R().HOOK.encode(), R().ON.encode()]
    c = {"R": (rel, slots(bytearray(rel)), {n: d64lay.chain_of(bytearray(rel), n)[1] for n in names})}
    c["A"] = disk(b"TC", [(b"ALPHA", 0x1000, 20 * 254 - 7, 10, None), (b"BETA", 0x2000, 600, 10, None)])
    c["B"] = disk(b"S2", [(b"BRAVO", 0x0801, 40 * 254 - 2, 1, None)] +
                  [(b"F%d" % i, 0x1000 + 0x100 * i, 100 + 61 * i, 10, None) for i in range(1, 10)])
    c["C"] = disk(b"S2", [(b"CHARLIE", 0xC000, 4000, 17, None), (b"CX", 0x1000, 300, 10, None)])
    c["D"] = disk(b"D4", [(b"DOT", 0x0340, 150, 10, None), (BIG, 0x1000, 140 * 254 - 2, 10, None)])
    c["E"] = disk(b"E5", [(b"FAR", 0x2000, 50 * 254 - 2, 10, (35, 0)), (b"NEAR", 0x3000, 254, 10, None)])
    c["W1"] = disk(b"W1", [(b"FIRST", 0x1000, 1000, 10, None), (BIG, 0x1000, 140 * 254 - 2, 10, None)])
    c["W2"] = disk(b"TC", [(b"ONE", 0x2000, 500, 10, None)])
    return r, c


def slots(img):
    """The directory's entries in order: a live entry's name, None for a free one (trailing free ones cut)."""
    out, t, s, seen = [], 18, 1, set()
    while t and (t, s) not in seen:
        seen.add((t, s))
        b = img[d64lay.offset(t, s):d64lay.offset(t, s) + 256]
        for e in range(8):
            ent = b[32 * e:32 * e + 32]
            out.append(bytes(ent[5:21]).rstrip(b"\xa0") if ent[2] & 0x80 else None)
        t, s = b[0], b[1]
    while out and out[-1] is None:
        out.pop()
    return out


class Sess:
    """One VICE session with the hook installed, and the disks as files under build/."""

    def __init__(self, t, v, L, c, tag):
        self.t, self.v, self.L, self.n, self.cur = t, v, L, 0, None
        self.disks = {}
        for k, (img, sl, files) in c.items():
            p = os.path.join(trv.ROOT, "build", "t_swap_%s_%s.d64" % (tag, k))
            with open(p, "wb") as f:
                f.write(img)
            self.disks[k] = {"path": p, "slots": list(sl), "files": dict(files)}
        self.log = []

    def say(self, s):
        self.log.append(s)
        print("swap %3d %-3s %s" % (self.n, self.cur, s), file=sys.stderr)

    def attach(self, k):
        self.v._cmd('attach "%s" 8' % self.disks[k]["path"])
        self.v._cmd("x", wait=2)
        self.cur = k
        self.say("attach")

    def detach_check(self):
        """Detach (VICE writes the D64 back), check the host's D64 against the model, attach it again."""
        k = self.cur
        self.v._cmd("detach 8")
        self.v._cmd("x", wait=1)
        img = bytearray(open(self.disks[k]["path"], "rb").read())
        m = self.disks[k]
        self.t.assertEqual(d64lay.validate(img), [], "%s: the D64 as V would find it (%s)" % (k, self.log[-12:]))
        self.t.assertEqual(slots(img), m["slots"], "%s: the directory" % k)
        for n in m["slots"]:
            if n is not None:
                self.t.assertEqual(d64lay.chain_of(img, n)[1], m["files"][n], "%s: %r's bytes on the disk" % (k, n))
        self.say("detach: the D64 checks (%d files)" % sum(n is not None for n in m["slots"]))
        self.attach(k)

    def first(self):
        return next(n for n in self.disks[self.cur]["slots"] if n is not None)

    def type(self, line, keep=False):
        """Type a direct-mode line tagged with its step, so the screen after it is this step's. BASIC's
        variables reset first: a LOAD sets VARTAB to its end, and past MEMSIZ ($C000 up) every next line is
        ?OUT OF MEMORY (BASIC's, before the hook is called)."""
        if not keep:                                    # (a SAVE keeps its VARTAB: the range's end)
            self.mon("> 002d 03 08 03 08 03 08")
        self.n += 1
        tag = ":rem %d" % self.n
        self.v.type(line + tag + "\n")
        return tag

    def mon(self, *cmds):
        for c in cmds:
            self.v._cmd(c)
        self.v._cmd("x")

    def load(self, spell, name, stop=False, rst_want=None):
        """LOAD spell,8,1 that must give the current disk's file name: its bytes, end, ST, and rst FAST
        (a stop: rst STOP, or FAST if the LOAD ended first). Returns the rst."""
        v, L = self.v, self.L
        want = self.disks[self.cur]["files"][name]
        la, end = want[0] | want[1] << 8, (want[0] | want[1] << 8) + len(want) - 2
        self.mon("bank ram", "> %04x ee" % L["rst"], "bank cpu", "f %04x %04x a5" % (la, end - 1), "> 0801 00 00")
        if stop:
            v._cmd("warp off")
        tag = self.type('load"%s",8,1' % spell)
        if stop:
            t0 = time.time()                    # (a screen poll for "loading" sees it only after the LOAD: too late)
            time.sleep(stop)
            self.say("RUN/STOP %.2f s after the line" % (time.time() - t0))
            v.focus()
            v.xdown("Escape")
            try:
                s = v.wait_for("ready.", timeout=180, after=tag)
            finally:
                v.xup("Escape")
            v._cmd("warp on")
            v._cmd("x")
        else:
            s = v.wait_for("ready.", timeout=180, after=tag)
        rst, nacc = R().rst_nacc(v, L)
        tail = s.split(tag)[-1].lower()
        lo, hi = v.mem(0x0330, 0x0331)
        self.t.assertNotEqual(lo | hi << 8, trv.ILOAD_ROM, "the hook was lost (%s)" % self.log[-12:])
        if stop and rst == STOP:
            self.say('load"%s" %s: stopped (rst 9, nacc %d)' % (spell, name, nacc))
            return rst
        got = bytes(v.mem(la, end - 1))
        ae, af = v.mem(0xAE, 0xAF)
        st, = v.mem(0x90, 0x90)
        self.say('load"%s" %s: rst %d nacc %d bytes %s end %04x st %02x' % (
            spell, name, rst, nacc, got == want[2:], ae | af << 8, st))
        ctx = '%s load"%s" (%s): %s' % (self.cur, spell, name, self.log[-12:])
        self.t.assertNotIn("error", tail, ctx)
        self.t.assertEqual(sum(a != b for a, b in zip(got, want[2:])), 0, "the bytes, " + ctx)
        self.t.assertEqual(ae | af << 8, end, "the end address, " + ctx)
        self.t.assertEqual(st & 0xBF, 0, "ST, " + ctx)
        # ld.s refuses a load address below $033C (r7: zero page, the stack, the KERNAL's tables, the hook's
        # own stub) and an end past $D000: the ROM loads those, at ROM speed. Anything else must be fast.
        self.t.assertEqual(rst, (7 if la < 0x033C or end > 0xD000 else FAST) if rst_want is None else rst_want, "rst, " + ctx)
        return rst

    def star(self, spell="*"):
        return self.load(spell, self.first())

    def dir(self):
        self.mon("bank ram", "> %04x ee" % self.L["rst"], "bank cpu")
        tag = self.type('load"$",8')
        s = self.v.wait_for("ready.", timeout=180, after=tag)
        rst, _ = R().rst_nacc(self.v, self.L)
        self.say('load"$": rst %02x' % rst)
        self.t.assertNotIn("error", s.split(tag)[-1].lower(), "LOAD\"$\" on %s" % self.cur)
        self.t.assertEqual(rst, ROM, "LOAD\"$\" is the ROM's, the hook untouched (%s)" % self.cur)

    def handoff(self, nodisk=False):
        """A LOAD the hook hands to the ROM: a name the disk does not hold, or (nodisk) no disk in the drive.
        It must end in ?FILE NOT FOUND (no hang), rst not FAST, the hook kept, memory at $2000 untouched."""
        v, L = self.v, self.L
        self.mon("bank ram", "> %04x ee" % L["rst"], "bank cpu", "f 2000 20ff a5")
        if nodisk:
            v._cmd("detach 8")
            v._cmd("x", wait=1)
        tag = self.type('load"nope%d",8,1' % self.n if not nodisk else 'load"*",8,1')
        s = v.wait_for("ready.", timeout=180, after=tag)
        rst, _ = R().rst_nacc(v, L)
        tail = s.split(tag)[-1].lower()
        lo, hi = v.mem(0x0330, 0x0331)
        self.say("%s: rst %d, %r" % ("no disk" if nodisk else "missing name", rst, tail.split("ready.")[0].strip()[-40:]))
        ctx = "%s %s: %s" % (self.cur, "no disk" if nodisk else "missing", self.log[-12:])
        self.t.assertNotEqual(lo | hi << 8, trv.ILOAD_ROM, "the hook was lost, " + ctx)
        self.t.assertIn("file not found", tail, ctx)
        self.t.assertNotEqual(rst, FAST, ctx)
        self.t.assertEqual(bytes(v.mem(0x2000, 0x20ff)), b"\xa5" * 256, "memory untouched, " + ctx)
        if nodisk:
            self.attach(self.cur)

    def save(self, name, la, n):
        """SAVE name,8 of n fresh bytes at la (TXTTAB, VARTAB set to them), through the hook's fast path."""
        v, m = self.v, self.disks[self.cur]
        p = prg(la, n, b"%s/%s/%d" % (self.cur.encode(), name, self.n))
        path = os.path.join(trv.ROOT, "build", "t_swap_save.prg")
        with open(path, "wb") as f:
            f.write(p)
        end = la + n
        v._cmd('l "%s" 0' % path)
        self.mon("> 002b %02x %02x" % (la & 255, la >> 8) + (" %02x %02x" % (end & 255, end >> 8)) * 3, "> %04x 00" % CNT)
        self.t.assertEqual(bytes(v.mem(la, end - 1)), p[2:], "the SAVE's bytes in memory")
        d0 = v._cmd("m 8:024f 024f"); v._cmd("x")              # the drive's bufuse, for a fallback's report
        tag = self.type('save"%s",8' % name.decode().lower(), keep=True)
        s = v.wait_for("ready.", timeout=180, after=tag)
        cnt, = v.mem(CNT, CNT)
        if cnt:
            d1 = v._cmd("m 8:024f 024f"); v._cmd("x")
            print("swap: the drive's $024F before %r after %r" % (d0[-60:], d1[-60:]), file=sys.stderr)
        self.mon("> 002b 01 08 03 08", "> 0801 00 00")
        self.say("save %s %d bytes at %04x: ROM's ISAVE %d times" % (name, n, la, cnt))
        self.t.assertNotIn("error", s.split(tag)[-1].lower(), "SAVE %r on %s" % (name, self.cur))
        self.t.assertEqual(cnt, 0, "SAVE %r on %s went to the ROM (%s)" % (name, self.cur, self.log[-12:]))
        sl = m["slots"]
        i = sl.index(None) if None in sl else len(sl)       # the DOS takes the first free entry
        sl[i:i + 1] = [name]
        m["files"][name] = p

    def scratch(self, name):
        tag = self.type('open15,8,15,"s0:%s":close15' % name.decode().lower())
        self.v.wait_for("ready.", timeout=120, after=tag)
        m = self.disks[self.cur]
        m["slots"][m["slots"].index(name)] = None
        while m["slots"] and m["slots"][-1] is None:
            m["slots"].pop()
        self.say("scratch %s" % name)


class Boot:
    """The release disk booted, the hook in, and the disks under build/ (a mixin: no tests of its own)."""
    TAG = "m"

    def boot(self):
        r, c = corpus()
        p = os.path.join(trv.ROOT, "build", "t_swap_%s_boot.d64" % self.TAG)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "wb") as f:
            f.write(c["R"][0])
        v = Vice(p, boot_device=None)
        v.wait_for("ready.", timeout=60)
        v.type('load"*",8,1\n')                           # the stage by the ROM, then RUN: the hook in
        v.wait_for("ready.", timeout=60, after='"*",8,1')
        v.type("run\n")
        deadline = time.time() + 120                   # ("ready." after "run" can be the LOAD's, before RUN shows)
        while True:
            lo, hi = v.mem(0x0330, 0x0331)
            if lo | hi << 8 != trv.ILOAD_ROM and "ready." in v.screen().split("run")[-1]:
                break
            self.assertLess(time.time(), deadline, "the stage did not install the hook:\n" + v.screen())
            time.sleep(0.5)
        L = r["labels"]
        s = Sess(self, v, L, c, self.TAG)
        s.cur = "R"
        s.mon("> 03e0 ee %02x %02x 4c ed f5" % (CNT & 255, CNT >> 8),     # sorig: the ROM's ISAVE, counted
              "> %04x e0 03" % L["sorig"])
        return v, s



class Swap(Boot, unittest.TestCase):
    def test_matrix(self):
        v, s = self.boot()
        with v:
            for k in ("A", "B", "C", "D", "E"):
                s.attach(k)
                s.star("*")                                # the very first access after the change
                for sp in (":*", "0:*", "*x"):
                    s.star(sp)
                sl = [n for n in s.disks[k]["slots"] if n]
                s.load(sl[-1].decode().lower(), sl[-1])
                s.attach("R")
                s.attach(k)
                s.dir()
                s.star("*")
            s.attach("R")
            s.star("*")
            s.attach("W2")                                 # ID "TC", the release disk's: SAVE first
            s.save(b"NEW", 0x2000, 5 * 254 + 17)
            s.star("*")
            s.load("new", b"NEW")
            s.detach_check()
            s.star("*")
            s.attach("A")                                  # "TC" again: another disk, the same ID
            s.star("*")
            s.attach("C")                                  # "S2" after B's "S2" earlier, and now after A
            s.star(":*")
            s.attach("B")
            s.star("0:*")


class Walk(Boot, unittest.TestCase):
    TAG = "w"
    WRITE = ("W1", "W2")

    def test_walk(self):
        seed = int(os.environ.get("HOOK_SWAP_SEED", "1"))
        steps = int(os.environ.get("HOOK_SWAP_STEPS", "40"))
        rnd = random.Random(seed)
        srnd = random.Random(-seed)                                     # RUN/STOP's delays (rnd's walk unchanged)
        print("swap walk: seed %d, %d steps" % (seed, steps), file=sys.stderr)
        v, s = self.boot()
        stops = tried = 0
        with v:
            s.attach(rnd.choice(sorted(s.disks)))
            for i in range(steps):
                m = s.disks[s.cur]
                live = [n for n in m["slots"] if n is not None]
                w = s.cur in self.WRITE
                ops = ["swap"] * 4 + ["star"] * 5 + ["named"] * 3 + ["dir"]
                ops += ["save"] * (3 if w else 0) + ["scratch"] * (1 if w and len(live) > 2 else 0)
                ops += ["stop"] * (2 if BIG in live else 0) + ["check"] * (1 if w else 0)
                ops += ["miss"] * 3 + ["nodisk"] * 2 if HAND else []         # the ROM's hand (HOOK_SWAP_HAND=1)
                op = rnd.choice(ops)
                if op == "swap":
                    s.attach(rnd.choice([k for k in sorted(s.disks) if k != s.cur]))
                    if s.cur in self.WRITE and rnd.random() < 0.5:
                        s.save(b"S%d" % i, rnd.choice((0x2000, 0x4000)),
                               rnd.choice((1, 253, 254, 255, 507, 508, 3000)))      # SAVE right after a swap
                    else:
                        s.star(rnd.choice(("*", ":*", "0:*", "*x")))                # "*" right after a swap
                elif op == "star":
                    s.star(rnd.choice(("*", ":*", "0:*", "*x")))
                elif op == "named":
                    n = rnd.choice([n for n in live if n in m["files"]])     # PRGs (not the art, the text)
                    s.load(n.decode().lower(), n)
                elif op == "dir":
                    s.dir()
                elif op == "save":
                    s.save(b"S%d" % i, rnd.choice((0x2000, 0x4000)), rnd.randrange(1, 40 * 254))
                elif op == "scratch":
                    s.scratch(rnd.choice([n for n in live if n != BIG]))
                elif op == "stop":
                    tried += 1
                    stops += s.load("big", BIG, stop=srnd.uniform(0.3, 3.0)) == STOP
                    s.star("*")                            # fast and byte-exact after the stop
                elif op == "check":
                    s.detach_check()
                elif op in ("miss", "nodisk"):
                    s.handoff(nodisk=op == "nodisk")
                    s.star(rnd.choice(("*", ":*", "0:*", "*x")))            # fast again right after the ROM's
            for k in self.WRITE:
                if s.cur != k:
                    s.attach(k)
                s.detach_check()
        print("swap walk: seed %d, %d steps, %d stops of %d tried" % (seed, steps, stops, tried), file=sys.stderr)
        if tried:
            self.assertGreater(stops, 0, "RUN/STOP never landed inside a LOAD (seed %d)" % seed)


if __name__ == "__main__":
    unittest.main()
