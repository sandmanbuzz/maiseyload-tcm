"""LOAD"*" through the hook (owner, 2026-12-16): "*", ":*", "0:*" and "*X" are always the disk's first match,
fast, never the DOS's last file (a 1541 keeps that file's track and sector in $7E/$026F until its reset, even
across a disk change). A "*" the hook gives to the ROM clears $7E first (h7e), so the ROM agrees.

    tools/ci/run.sh test-only T="tests.test_star_vice"
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_release_vice import Release, Vice, reldisk, ROOT, ILOAD_ROM  # noqa: E402
import d64lay  # noqa: E402


class Star(unittest.TestCase):
    EXTRA = ()
    FAST = 0                    # the rst a load through the hook gives here (0 fast; 11 another device)

    def disks(self):
        R = Release
        r = reldisk.hook_build()
        a, _ = reldisk.build(R.NAME, R.BUILD, hook=R.HOOK, prg=r["prg"], readme_text=b"HELLO\r", art=R.ART,
                             file=R.FILE, on=(R.ON, reldisk.hook_prg(scron=True), R.NOTE))
        d = d64lay.Disk(name=b"GAMES", ident=b"G7")
        self.games = {n: d64lay.rand_prg(k, k, 0x1000) for n, k in ((b"GAME1", 5), (b"GAME2", 7))}
        for n, p in self.games.items():
            d.add(n, p)
        pa, pb = (os.path.join(ROOT, "build", "t_star_%s_%s.d64" % (type(self).__name__, x)) for x in "ab")
        os.makedirs(os.path.dirname(pa), exist_ok=True)
        open(pa, "wb").write(a)
        open(pb, "wb").write(bytes(d.img))
        return r, bytearray(a), pa, pb

    def load(self, v, L, name, want):
        Release.poke_rst(v, L)
        v.type('load"%s",8,1\n' % name)
        v.wait_for("ready.", timeout=90, after='"%s",8,1' % name)
        rst, nacc = Release.rst_nacc(v, L)
        got = bytes(v.mem(want[0] | want[1] << 8, (want[0] | want[1] << 8) + len(want) - 3))
        print("star %s: rst %d nacc %d bytes %s" % (name, rst, nacc, got == want[2:]), file=sys.stderr)
        self.assertEqual(got, want[2:], "%s: the bytes" % name)
        self.assertEqual(rst, self.FAST, "%s: rst" % name)
        lo, hi = v.mem(0x0330, 0x0331)
        self.assertNotEqual(lo | hi << 8, ILOAD_ROM, "the hook was lost")

    def test_star(self):
        r, a, pa, pb = self.disks()
        L = r["labels"]
        tcm = d64lay.chain_of(a, Release.FILE.encode())[1]
        with Vice(pa, boot_device=None, extra=self.EXTRA) as v:
            v.wait_for("ready.", timeout=60)
            v.type('load"*",8,1\n')                       # the stage by the ROM: the DOS's $7E is its file
            v.wait_for("ready.", timeout=60, after='"*",8,1')
            v.type("run\n")                               # the hook installed
            v.wait_for("ready.", timeout=60, after="run")
            for n in ("*", ":*", "0:*", "*x"):
                self.load(v, L, n, tcm)
            v._cmd('attach "%s" 8' % pb)
            v._cmd("x")
            self.load(v, L, "game2", self.games[b"GAME2"])
            for n in ("*", "0:*", "*", ":*"):
                self.load(v, L, n, self.games[b"GAME1"])


class StarRom(Star):
    """Another device on the bus (drive 9): every load goes to the ROM (rst 11), "*" too, after h7e."""
    EXTRA = ("-drive9type", "1541")
    FAST = 11


if __name__ == "__main__":
    unittest.main()
