"""Hostile-timing fuzz of the installed hook: test_hkhammer's reload loop, on a machine drawn from a seed.

BREADBIN_FUZZ_SEED=seed[:reloads] (default 1:12) picks, reproducibly:
  the C64 model (PAL c64/c64c/c64old, NTSC ntsc/newntsc/oldntsc; not drean, which the hook declines),
  the CIA model, the drive's speed (-drive8rpm, 292.5 to 307.5 rpm) and its wobble (frequency, amplitude),
and before every reload: sprites (any of the 8 on, expanded or not, anywhere on the raster) and YSCROLL
(0 to 7, which moves every bad line). The stage's install runs on the same machine with the C64 as reset
leaves it (its wire contract says no sprites). The JiffyDOS mixes come from run.sh (BREADBIN_CI_JIFFY,
BREADBIN_CI_JIFFY_PARTS); tools/ci/hkfuzz.py draws those from the seed too and runs many seeds at once.
Fails as the hammer does: the first reload that is not fast (rst 0, every block) and byte-exact.
  BREADBIN_FUZZ_SEED=7 tools/ci/run.sh test-only T="experiments.gcr.test_hkfuzz.Fuzz" """
import os
import random
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_hkhammer import Pal  # noqa: E402
from test_hkboot import RAM  # noqa: E402

_S = os.environ.get("BREADBIN_FUZZ_SEED", "1:12").split(":")
SEED, RELOADS = int(_S[0]), int(_S[1]) if len(_S) > 1 else 12
MASK = int(_S[2], 16) if len(_S) > 2 else 0xff   # seed:reloads:mask, $D015 ANDed with mask (a control run)
PLAIN = len(_S) > 3 and _S[3] == "plain"        # seed:reloads:mask:plain, ILOAD back to the ROM's before each reload
ON = len(_S) > 3 and _S[3] == "on"              # seed:reloads:mask:on, the screen-on hook build in place of the release one
PAL, NTSC = 985248.0, 1022727.0
OLDK = ("c64old", "oldntsc")   # VICE gives these KERNAL r1 (tools/setup-vice-roms.sh installs only r3)
MODELS = (("c64", PAL), ("c64c", PAL), ("c64old", PAL), ("ntsc", NTSC), ("newntsc", NTSC), ("oldntsc", NTSC))


def machine(seed):
    r = random.Random(seed)
    model, hz = r.choice(MODELS)
    rpm = r.randint(29250, 30750)
    args = ("-model", model, "-ciamodel", str(r.randint(0, 1)), "-drive8rpm", str(rpm))
    if model in OLDK and "-kernal" not in os.environ.get("BREADBIN_VICE_ARGS", "") \
            and not os.path.exists("/usr/share/vice/C64/kernal-901227-01.bin"):
        args += ("-kernal", "kernal-901227-03.bin")   # the old models want KERNAL r1, not installed: VICE would exit
    if r.random() < 0.75:           # else VICE's default wobble
        args += ("-drive8wobblefrequency", str(r.randint(0, 20000)), "-drive8wobbleamplitude", str(r.randint(0, 1000)))
    return args, hz


ARGS, HZ = machine(SEED)


class Fuzz(Pal):
    EXTRA = RAM + ARGS
    HZ = HZ
    N = RELOADS

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        if ON:
            cls.hook = cls.reldisk.hook_build(scron=True)
            print("hkfuzz on: the screen-on hook, %d bytes" % len(cls.hook["prg"]), file=sys.stderr)

    def step(self, m, secs, what):
        """test_hkboot's step, and on a timeout the registers, the stack page and $C000 (who called the bus code)."""
        try:
            return m.go(secs)
        except TimeoutError:
            try:
                print("hkfuzz diag (%s): c64 %s" % (what, " ".join(m.cmd("r").split()[-14:])), file=sys.stderr)
                m.cmd("bank cpu")
                print("hkfuzz diag stack: %s" % m.mem(0x0100, 256).hex(), file=sys.stderr)
                print("hkfuzz diag 0330: %s" % m.mem(0x0330, 4).hex(), file=sys.stderr)
            except Exception as e:     # diagnostics only
                print("hkfuzz diag failed: %r" % e, file=sys.stderr)
            self.fail("timed out: " + what)

    def before_reload(self, m, i):
        r = random.Random(SEED * 1000 + i)
        on = r.choice((0x00, 0xff, r.randint(0, 255)))
        xs = [r.randint(0, 0x1ff) for _ in range(8)]
        regs = [b for k in range(8) for b in (xs[k] & 0xff, r.randint(0, 255))]
        regs.append(sum(1 << k for k in range(8) if xs[k] > 0xff))
        ys = r.randint(0, 7)
        on &= MASK
        self.vic = (on, 0x18 | ys)
        m.cmd("bank cpu")
        m.cmd("> d000 " + " ".join("%02x" % b for b in regs))
        m.cmd("> d011 %02x" % (0x18 | ys))
        m.cmd("> d015 %02x" % on)
        m.cmd("> d017 %02x" % r.randint(0, 255))
        m.cmd("> d01d %02x" % r.randint(0, 255))
        if PLAIN:                   # the control: the KERNAL's own LOAD (its RESTOR table's ILOAD, $FD4C)
            m.cmd("bank rom")
            v = m.mem(0xfd4c, 2)
            m.cmd("bank cpu")
            m.cmd("> 0330 %02x %02x" % (v[0], v[1]))
            print("hkfuzz plain: ILOAD $%02x%02x" % (v[1], v[0]), file=sys.stderr)
        print("hkfuzz seed %d reload %d: sprites %02x yscroll %d%s" % (SEED, i, on, ys, " plain" if PLAIN else ""), file=sys.stderr)

    def after_reload(self, m, i):
        """The hook (hout) puts $D015 and $D011 back: sprites it switched off for the LOAD stay off otherwise."""
        got = (m.mem(0xd015, 1)[0], m.mem(0xd011, 1)[0] & 0x7f)   # $D011 bit 7 reads the raster's bit 8
        if got != self.vic:
            return "VIC not restored: d015 %02x d011 %02x, wanted %02x %02x" % (got + self.vic)


print("hkfuzz seed %d: %d reloads, vice %s, jiffy %s" % (SEED, RELOADS, " ".join(ARGS),
                                                       os.environ.get("BREADBIN_VICE_ARGS", "") or "none"), file=sys.stderr)

if __name__ == "__main__":
    unittest.main()
