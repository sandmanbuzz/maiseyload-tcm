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


CODE = os.path.join(dlab.BUILD, "fmt1541.bin")


class E2(unittest.TestCase):
    """The track formatter on a G64 that holds a stale, differently-IDed disk: decode the raw tracks."""
    TRACKS = (1, 17, 18, 24, 25, 30, 31, 35)

    def test_tracks(self):
        import subprocess
        import g64
        subprocess.run(["make", "-s", "-C", os.path.dirname(os.path.abspath(__file__)), "-f", "Makefile.fmt"], check=True)
        img = dlab.blank_image("e2", kind="g64", name="stale", ident="zz")
        L = dlab.DLab(img)
        res = {}
        try:
            L.poke(0x0300, open(CODE, "rb").read())
            L.poke(0x06E0, b"XY")                   # ID1, ID2
            self.assertEqual(L.job(0xC0, 1, 0), 1)
            for t in self.TRACKS:
                r = L.job(0xE0, t, 0, secs=2.0)
                res[t] = r
                print("E2: track %d job status $%02x" % (t, r), file=sys.stderr)
        finally:
            L.close()
        tr = g64.read_g64(img)
        for t in self.TRACKS:
            self.assertEqual(res[t], 1, "track %d" % t)
            s = g64.summarize(tr[t], t)
            n = {1: 21, 18: 19, 25: 18, 31: 17}[max(k for k in (1, 18, 25, 31) if k <= t)]
            print("E2: track %d: %d bytes, %d hdr %d data %d junk" % (t, s["bytes"], s["hdrs"], s["data"], s["junk"]), file=sys.stderr)
            self.assertEqual(s["sectors"], list(range(n)), "track %d sectors" % t)
            self.assertEqual((s["data"], s["junk"]), (n, 0))
            self.assertTrue(s["hdr_ok"] and s["data_ok"])
            for r in s["recs"]:
                if r["kind"] == "hdr":
                    self.assertEqual((r["track"], r["id1"], r["id2"]), (t, 0x58, 0x59))
                else:
                    self.assertEqual(r["data"], bytes([0x4B]) + bytes([1]) * 255)


if __name__ == "__main__":
    unittest.main()
