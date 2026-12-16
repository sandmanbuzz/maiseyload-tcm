"""A disk command between LOADs (owner's demo, 2026-12-16): after a fast LOAD srv5 stays in drive 8; any
other bus access (a status read, the @ wedge, LOAD"$", the JiffyDOS KERNAL's own) hands the drive back to
the DOS (srv5.s hand). The next LOAD uploads again and must be fast: hand leaves $22 0, so kboot's I0 has
the DOS read a header (it used to claim track 9 and every other LOAD fell back, rst 10).

    tools/ci/run.sh test-only T="tests.test_handback_vice"
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_release_vice import Release, Vice  # noqa: E402
from test_star_vice import Star  # noqa: E402
import d64lay  # noqa: E402


class HandBack(unittest.TestCase):
    FAST = 0
    STEPS = ("open15,8,15:close15", 'load"$",8', "open15,8,15:close15", 'load"$",8')

    def test_handback(self):
        r, a, pa, _ = Star.disks(self)
        L = r["labels"]
        tcm = d64lay.chain_of(a, Release.FILE.encode())[1]
        with Vice(pa, boot_device=None) as v:
            v.wait_for("ready.", timeout=60)
            v.type('load"*",8,1\n')
            v.wait_for("ready.", timeout=60, after='"*",8,1')
            v.type("run\n")
            v.wait_for("ready.", timeout=60, after="run")
            Star.load(self, v, L, Release.FILE.lower(), tcm)
            for c in self.STEPS:
                v.type(c + "\n")
                v.wait_for("ready.", timeout=60, after=c)
                Star.load(self, v, L, Release.FILE.lower(), tcm)


if __name__ == "__main__":
    unittest.main()
