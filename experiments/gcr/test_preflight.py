"""The media pre-flight's C64 and drive program (tools/hw/preflight.s) in VICE, before it meets the machine:
a good disk passes, a disk whose image error table marks track 19 bad (as the nibbler left the Memorex,
2026-12-17) fails on exactly those sectors with 23 READ ERROR, and a sector whose data differs from the
reference is found. Started as on hardware (a PRG at $0801, SYS 2061); results parsed by preflight.py.

    tools/ci/run.sh test-only T="experiments.gcr.test_preflight"
"""
import hashlib
import os
import sys
import time
import unittest

LAB = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(LAB))
for p in (LAB, os.path.join(ROOT, "tools"), os.path.join(ROOT, "tools", "hw")):
    sys.path.insert(0, p)

import loadkit  # noqa: E402
import preflight  # noqa: E402
from vicetest import Vice  # noqa: E402


def sector_index(t, s):
    return sum(preflight.spt(x) for x in range(1, t)) + s


class Preflight(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.prg = preflight.build()
        d64 = bytearray(loadkit.build()["d64"])
        for t, s in ((1, 0), (19, 6), (35, 16)):     # content where it matters: not all zero
            i = sector_index(t, s)
            d64[256 * i:256 * (i + 1)] = bytes((i * 7 + k * 13) & 255 for k in range(256))
        cls.d64 = bytes(d64)

    def go(self, tag, disk, ref, secs=600):
        img = os.path.join(ROOT, "build", "preflight_%s.d64" % tag)
        os.makedirs(os.path.dirname(img), exist_ok=True)
        with open(img, "wb") as f:
            f.write(disk)
        before = hashlib.sha256(disk).hexdigest()
        v = Vice(img, warp=True, boot_device=None)
        try:
            v.wait_for("ready.", timeout=60)
            body = self.prg[2:]
            for i in range(0, len(body), 32):
                v._cmd("> %04x %s" % (0x0801 + i, " ".join("%02x" % b for b in body[i:i + 32])))
            v._cmd("x")
            v.type("sys2061\n")
            end = time.time() + secs
            while True:                     # polling is harmless here; on hardware it is not
                time.sleep(5)
                if bytes(v.mem(preflight.RES, preflight.RES + 1)) == b"PF":
                    break
                if time.time() > end:
                    self.fail("%s: did not finish:\n%s" % (tag, v.screen()))
                v._cmd("x")
            res = preflight.parse(bytes(v.mem(preflight.RES, preflight.RES + preflight.RESN - 1)), ref)
            screen = v.screen()
        finally:
            v.close()
        with open(img, "rb") as f:
            self.assertEqual(hashlib.sha256(f.read()).hexdigest(), before, "%s: the image changed" % tag)
        print("\n--- %s ---\n%s\n%s" % (tag, screen, {k: v for k, v in res.items() if k != "bad"}), file=sys.stderr)
        return res

    def test_good(self):
        r = self.go("good", self.d64, self.d64)
        self.assertEqual((r["complete"], r["passed"], r["ok"]), (True, True, 683), r)

    def test_track19_bad(self):
        """The error table marks all of track 19 as 23 READ ERROR; the reference is the clean image."""
        errs = bytearray([1] * preflight.NSEC)
        for s in range(19):
            errs[sector_index(19, s)] = 5
        r = self.go("t19", self.d64 + bytes(errs), self.d64)
        self.assertTrue(r["complete"], r)
        self.assertEqual([(t, s) for t, s, _, _ in r["bad"]], [(19, s) for s in range(19)], r["bad"])
        self.assertTrue(all(g.startswith("23 READ ERROR") for _, _, g, _ in r["bad"]), r["bad"])
        self.assertEqual(r["ok"], 683 - 19)

    def test_data_differs(self):
        ref = bytearray(self.d64)
        i = sector_index(35, 16)
        ref[256 * i + 100] ^= 0x5A
        r = self.go("data", self.d64, bytes(ref))
        self.assertEqual([(t, s) for t, s, _, _ in r["bad"]], [(35, 16)], r["bad"])
        self.assertIn("data differs", r["bad"][0][2])


if __name__ == "__main__":
    unittest.main()
