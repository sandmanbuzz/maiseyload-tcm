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


def status(dev, tag):
    """Lines that print the drive's status as `s<tag> <code> <text>`: INPUT# is illegal in direct mode,
    so it goes in a program line."""
    return ['1open15,%d,15:input#15,a,b$:close15:print"s%s"a;b$' % (dev, tag), "run"]


class UjRace(unittest.TestCase):
    def go(self, tag, lines, n=N):
        img = os.path.join(ROOT, "build", "uj_%s.d64" % tag)
        os.makedirs(os.path.dirname(img), exist_ok=True)
        with open(img, "wb") as f:
            f.write(loadkit.build()["d64"])
        v = Vice(img, warp=True, boot_device=None)
        hung, errors, screens = [], [], []
        try:
            v.wait_for("ready.", timeout=60)
            for i in range(n):
                mark = "k%d%s" % (i, tag[0])
                v.type("clr:print chr$(147)\n")    # a clean file table and a clean screen per try
                time.sleep(1)
                for k, line in enumerate(lines):
                    v.type(line + "\n")
                    if k < len(lines) - 1:
                        time.sleep(3)       # the reset (RAM test included) is long over
                v.type('print"%s"+"%s"\n' % (mark[0], mark[1:]))    # the typed line never holds the mark
                try:
                    s = v.wait_for(mark, timeout=30)
                    screens.append(s)
                    if "error" in s:
                        errors.append((i, [l for l in s.splitlines() if "error" in l]))
                except TimeoutError:
                    c6 = v.mem(0xC6, 0xC6)[0]
                    cpu = " | ".join(v._cmd(c).strip().replace("\n", " / ")
                                     for c in ("r", "m 01f0 01ff", "device 8:", "r", "m 1800 1800", "m 180c 180e", "m 007c 007c", "m 1c00 1c00", "device c:"))
                    hung.append((i, c6, cpu))
                    break
            screen = v.screen()
        finally:
            v.close()
        print("\n--- %s: %d tries, hung %s, errors %s ---\n%s" % (tag, n, hung, errors, screens[0] if screens else screen),
              file=sys.stderr)
        self.errors, self.screens = errors, screens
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
        self.assertEqual(self.go("two", ['open15,8,15,"uj"', "close15"] + status(8, "a")), [])
        self.assertEqual(self.errors, [])

    # breadbin tools/hw/nibcopy.py's sequence: the drive is renumbered to 9 by M-W, then "UI" on 9 resets
    # it (back to 8 from its switches). A step runs only after the previous one is back at READY.
    RENUM = 'open15,8,15,"m-w"+chr$(119)+chr$(0)+chr$(2)+chr$(41)+chr$(73):close15'

    def test_nibcopy_ui_one_line_is_clean(self):
        """Finding: unlike UJ, nibcopy's one-line UI on the renumbered drive did not hang (10 of 10,
        stock and JiffyDOS ROMs). Every try proves the drive answered at 9 before ("se 0 ok") and is
        back at 8 with its power-up message after ("sf 73")."""
        hung = self.go("ui1", [self.RENUM] + status(9, "e") + ['open15,9,15,"ui":close15'] + status(8, "f"))
        self.assertEqual((hung, self.errors), ([], []))
        for i, s in enumerate(self.screens):
            self.assertIn("se 0 ok", s, i)
            self.assertIn("sf 73", s, i)

    def test_nibcopy_ui_close_later_is_clean(self):
        """The fix: close15 on its own, after the reset. The drive is at 8 by then, so the close
        finds nobody at 9 and returns (no wait on the bus); the drive answers at 8 again."""
        self.assertEqual(self.go("ui2", [self.RENUM, 'open15,9,15,"ui"', "close15",
                                         ] + status(8, "b")), [])
        self.assertEqual(self.errors, [])



if __name__ == "__main__":
    unittest.main()
