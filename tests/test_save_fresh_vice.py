"""SAVE into a DOS fresh from its reset: every SAVE that follows a LOAD through the hook (srv5 hands the
drive back by the DOS's reset), or a power-on. Such a DOS tries drive 1 once, in its first file search,
and under the original 1541 ROM's code (JiffyDOS's 1541 ROM has it) the BAM buffer that attempt leaves
stayed out of the write channel's reach: the SAVE after a LOAD was fast, the one after it the ROM's
(bufuse $024F $EA), and the file that needed a new directory sector went to the ROM with a block left
taken in the BAM. sv.s's v_m1 now tells the DOS there is no drive 1 before the OPEN.

    tools/ci/run.sh test-only T="tests.test_save_fresh_vice"
    BREADBIN_CI_JIFFY=<dir> BREADBIN_CI_JIFFY_PARTS=drive tools/ci/run.sh test-only T="tests.test_save_fresh_vice"
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_swap_vice as tsw  # noqa: E402  (a module import: a class import would run its tests here too)


class OnBoot(tsw.Boot):
    """tsw.Boot, then the screen-on build over it: LOAD"MANXLOAD/TCM",8,1 and RUN as a user picks it. That
    build QUITs after every LOAD (no srv5 kept), so every SAVE after a LOAD meets a fresh DOS there too."""

    def boot(self):
        v, s = super().boot()
        try:
            tag = s.type('load"%s",8,1' % tsw.R().ON.lower())
            v.wait_for("ready.", timeout=120, after=tag)
            tag = s.type("run", keep=True)
            v.wait_for("manxload / tcm", timeout=60, after=tag)
            v.wait_for("ready.", timeout=60, after="manxload / tcm")
            s.L = tsw.reldisk.hook_build(scron=True)["labels"]
            s.mon("> 002b 01 08 03 08", "> 0801 00 00")
        except BaseException:
            v.close()
            raise
        return v, s


class SaveFresh(tsw.Boot, unittest.TestCase):
    TAG = "f"

    def bufuse(self, s):
        r = s.v._cmd("m 8:024f 024f")
        s.v._cmd("x")
        return int(r.split(">8:024f")[-1].split()[0], 16)

    def test_saves_in_a_row(self):
        """A LOAD (srv5 resident), then three SAVEs with nothing between: each one fast, the buffers as
        the stock DOS leaves them ($F0: the BAM in buffer 4, nothing else held)."""
        v, s = self.boot()
        with v:
            s.attach("W2")
            s.star("*")
            for i, n in enumerate((508, 3749, 100)):
                s.save(b"ROW%d" % i, 0x2000, n)
                self.assertEqual(self.bufuse(s), 0xF0, "the drive's bufuse after SAVE %d" % i)
            s.star("*")
            for i in range(3):
                s.load("row%d" % i, b"ROW%d" % i)
            s.detach_check()

    def test_job0_slot(self):
        """Job 0's slot as 127 one-block SAVEs in a row used to leave it ($7F: v_m1 counted there, and the
        next SAVE made it $80, a READ job): every SAVE after it fast, the slot 1 (OK) after each, the D64
        as V would find it."""
        v, s = self.boot()
        with v:
            s.attach("W2")
            s.star("*")
            for i in range(3):
                s.mon("> 8:0000 7f")
                s.save(b"JOB%d" % i, 0x2000, 100)
                r = v._cmd("m 8:0000 0000")
                v._cmd("x")
                self.assertEqual(int(r.split(">8:0000")[-1].split()[0], 16), 1, "job 0's slot after SAVE %d" % i)
            s.dir()
            s.detach_check()

    def test_new_directory_sector(self):
        """A LOAD before every SAVE (each SAVE meets a fresh DOS), nine files onto a disk of one: the
        eighth needs a second directory sector. Every one fast, and the D64 as V would find it."""
        v, s = self.boot()
        with v:
            s.attach("W2")
            for i in range(9):
                s.star("*")
                s.save(b"NEW%d" % i, 0x2000, 300 + i)
            s.dir()
            s.load("new8", b"NEW8")
            s.detach_check()


class SaveFreshOn(OnBoot, SaveFresh):
    TAG = "fo"


if __name__ == "__main__":
    unittest.main()
