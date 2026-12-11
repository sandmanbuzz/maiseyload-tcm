"""Lab tests for the format utility (docs/design/fast-format.md). Not in the regression suite:
tools/ci/run.sh test-only T="experiments.fmt.test_fmt.E1" """
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import dlab  # noqa: E402


class E1(unittest.TestCase):
    """Job $E0 on buffer 0: does the DOS seek, start the motor and call our code, and what does it return?"""
    def test_job_e0(self):
        img = dlab.blank_image("e1")
        L = dlab.DLab(img)
        try:
            code = bytes.fromhex("a522 8d8003 ad001c 8d8103 a9aa 8d8203 a901 4c69f9".replace(" ", ""))
            L.poke(0x0300, code)
            L.poke(0x0380, bytes(4))
            rb = L.job(0xC0, 1, 0)                 # bump: the DOS's own start of a format ($22 = 1)
            self.assertEqual(rb, 1)
            for t in (17, 35, 1, 18):
                L.poke(0x0380, bytes(4))
                r = L.job(0xE0, t, 0)
                res = L.peek(0x0380, 0x0383)
                print("E1: track %d: job status $%02x, $22=%d via1pb=$%02x marker=$%02x" % (t, r, res[0], res[1], res[2]),
                      file=sys.stderr)
                self.assertEqual(res[2], 0xAA)
                self.assertEqual(r, 1)
                self.assertEqual(res[0], t)
        finally:
            L.close()


if __name__ == "__main__":
    unittest.main()
