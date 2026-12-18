"""Ledger E14 (2026-12-18): after `open15,8,15,"uj":close15` on the physical 1541 the C64 never
came back to READY. (the key buffer stuck at 8). Hypothesis: UJ resets the drive while the C64's
close is still on the bus. VICE says yes (test_one_line_hangs has the mechanism); a close typed
seconds later is clean. This lab test asks VICE (true drive emulation) the same question,
with the stock ROMs and, under BREADBIN_CI_JIFFY, the JiffyDOS ROMs: N times each, the command
on one line (open and close back to back) and on two lines (close typed after the reset is over).

    tools/ci/run.sh test-only T="experiments.gcr.test_uj_race"
"""
import os
import sys
import time
import unittest

LAB = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(LAB))
for p in (LAB, os.path.join(ROOT, "tools"), os.path.join(ROOT, "tools", "hw")):
    sys.path.insert(0, p)

import loadkit  # noqa: E402
from vicetest import Vice  # noqa: E402

N = int(os.environ.get("UJ_N", "10"))


class UjRace(unittest.TestCase):
    def go(self, tag, lines):
        img = os.path.join(ROOT, "build", "uj_%s.d64" % tag)
        os.makedirs(os.path.dirname(img), exist_ok=True)
        with open(img, "wb") as f:
            f.write(loadkit.build()["d64"])
        v = Vice(img, warp=True, boot_device=None)
        hung = []
        try:
            v.wait_for("ready.", timeout=60)
            for i in range(N):
                mark = "k%d%s" % (i, tag[0])
                for k, line in enumerate(lines):
                    v.type(line + "\n")
                    if k < len(lines) - 1:
                        time.sleep(3)       # the reset (RAM test included) is long over
                v.type('print"%s"+"%s"\n' % (mark[0], mark[1:]))    # the typed line never holds the mark
                try:
                    v.wait_for(mark, timeout=30)
                except TimeoutError:
                    c6 = v.mem(0xC6, 0xC6)[0]
                    cpu = " | ".join(v._cmd(c).strip().replace("\n", " / ")
                                     for c in ("r", "m 01f0 01ff", "device 8:", "r", "m 1800 1800", "m 180c 180e", "m 007c 007c", "m 1c00 1c00", "device c:"))
                    hung.append((i, c6, cpu))
                    break
            screen = v.screen()
        finally:
            v.close()
        print("\n--- %s: %d tries, hung %s ---\n%s" % (tag, N, hung, screen), file=sys.stderr)
        return hung

    def test_one_line_hangs(self):
        """Finding (2026-12-18, stock and JiffyDOS ROMs alike): hangs on the first try. The C64 sits
        in the KERNAL's byte-send wait ($ED5D, no timeout) with DATA held low; the drive idles
        ($EC0x) with ATN asserted and never serves it: VIA1 CA1 enabled (IER $82) but its flag
        clear (IFR $40) and no ATN pending ($7C = 0). The close's ATN edge came while UJ's reset
        was re-initialising VIA1, so it was lost, and the drive's ATN acknowledge (hardware, ATNA
        = 0) keeps DATA low for good. Only a hard reset of the drive or the bus clears it."""
        hung = self.go("one", ['open15,8,15,"uj":close15'])
        self.assertEqual([h[:2] for h in hung], [(0, 8)], hung)

    def test_two_lines(self):
        self.assertEqual(self.go("two", ['open15,8,15,"uj"', "close15"]), [])


if __name__ == "__main__":
    unittest.main()
