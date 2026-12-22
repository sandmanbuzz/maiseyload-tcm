"""Hammer for the Drean silent misload (release.md, "Seen on the merged tip"): the staged install on a PAL-N
C64, then HKH_RELOADS (default 30) LOADs of MAISEYLOAD/HOOK through the installed hook in one session, each
at another point of the disk's turn (VICE's default rpm wobble moves it too). Every reload's rst, blocks and
bytes are checked; a wrong one prints which offsets and blocks differ and how (XOR), and its memory goes to
/out when run.sh has BREADBIN_CI_OUT. Fails on the first silent misload (rst 0, every block, wrong bytes).
  tools/ci/run.sh test-only T="experiments.gcr.test_hkhammer.Drean"   (Pal, Ntsc: the same on those)"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_hkboot import HkBoot, RAM, HOOK  # noqa: E402


class Drean(HkBoot):
    EXTRA = RAM + ("-model", "drean")
    HZ = 1023440.0
    ONLY_NEW = True
    PLAIN = False
    DECLINE = True          # hookins.s declines PAL-N: the ROM's LOADs, exact (a few prove it)
    N = int(os.environ.get("HKH_RELOADS", "5"))

    def reload(self, m, t, p, L, prg, staged):
        bad = []
        for i in range(self.N):
            self.before_reload(m, i)
            m.cmd("bank ram")
            m.cmd("> %04x ee" % L["rst"])
            m.cmd("bank cpu")
            m.cmd("> 0801 00 00 00")
            m.cmd('keybuf load\\x22%s\\x22,8\\x0d' % HOOK.lower())
            m.cmd("break exec a483")
            self.step(m, self.WAIT, "READY after reload %d" % i)
            m.cmd("del")
            m.cmd("bank ram")
            rst, nacc = m.mem(L["rst"], 1)[0], m.mem(L["nacc"], 1)[0]
            m.cmd("bank cpu")
            got = m.mem(0x0801, len(prg) - 2)
            off = [j for j in range(len(got)) if got[j] != prg[2 + j]]
            print("hkhammer %s reload %d: rst %d nacc %d bad %d sw %d" % (type(self).__name__, i, rst, nacc, len(off), m.sw()),
                  file=sys.stderr)
            why = self.after_reload(m, i)
            if why:
                print("hkhammer %s reload %d: %s" % (type(self).__name__, i, why), file=sys.stderr)
                bad.append((i, rst, nacc, why))
                break
            if off:
                blocks = sorted({(j + 2) // 254 for j in off})
                print("hkhammer bad blocks %s first %s" % (blocks[:30], ["%04x:%02x^%02x" % (0x801 + j, got[j], got[j] ^ prg[2 + j])
                                                                          for j in off[:24]]), file=sys.stderr)
                for b in blocks[:6]:
                    lo = max(0, b * 254 - 2)
                    js = [j for j in off if lo <= j < lo + 254]
                    print("hkhammer block %d: %d bad, in-block offsets %s" % (b, len(js), [(j + 2) % 254 for j in js][:40]),
                          file=sys.stderr)
                if os.path.isdir("/out"):
                    with open("/out/hkhammer_%s_%d.bin" % (type(self).__name__.lower(), i), "wb") as f:
                        f.write(got)
                bad.append((i, rst, nacc, len(off)))
                break
        t[p + "rst"], t[p + "nacc"], t[p + "reload"] = rst, nacc, not bad
        print("hkhammer %s: %d reloads, bad %s" % (type(self).__name__, i + 1, bad), file=sys.stderr)


    def before_reload(self, m, i):
        """What the C64 looks like before reload i (test_hkfuzz sets sprites and the scroll)."""

    def after_reload(self, m, i):
        """What reload i left wrong besides the bytes, or None (test_hkfuzz: the sprites and the scroll back); bank cpu."""


class Pal(Drean):
    EXTRA = RAM
    HZ = 985248.0
    DECLINE = False
    N = int(os.environ.get("HKH_RELOADS", "30"))


class Ntsc(Pal):
    EXTRA = RAM + ("-ntsc",)
    HZ = 1022727.0


class OldNtsc(Pal):
    EXTRA = RAM + ("-model", "ntsc", "-VICIImodel", "6567r56a")   # as test_hkboot.HkBootOldNtsc
    HZ = 1022727.0


if __name__ == "__main__":
    unittest.main()
