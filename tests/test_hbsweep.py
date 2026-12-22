"""Lab: the hand-back race sweep (2026-12-22). HandBack and Release.test_validate stalled at LOAD"$"'s
"loading" under the JiffyDOS ROMs, twice in 19 runs on rel/1.0.1 (none in 15 on main). Typed commands land at
a host-timed point (VICE warps), so the gap between a fast hook LOAD's end and the next ATN varies with load.
This pins it: an ML routine at $C000 does the fast LOAD (srv5 left in drive 8), waits a set number of cycles,
then the KERNAL's LOAD"$" (the hook passes "$" through, hpv), and flags done. The delays sweep in emulated
time; a stall is a delay where done never comes.

    BREADBIN_HBSWEEP="0:300:10" BREADBIN_CI_JIFFY=<dir> tools/ci/run.sh test-only T="tests.test_hbsweep"

BREADBIN_HBSWEEP is start:stop:step in units of about 1 ms (1,000 cycles), or a list "a,b,c". Prints one line per
delay: ok, or STALL with both CPUs' registers (then a fresh VICE for the rest).

Found (JiffyDOS ROMs both sides, 0:300:10): v1.0 stalled at 100, rel/1.0.1 at 100 and on another run at 140,
main none in 31 but its Release.test_scratch stalled the same way in the same run. So the stall is in v1.0 too
and is not a function of the gap alone: the drive is back in its ROM ($ec14-$ec98), the C64 in the
JiffyDOS KERNAL's bus code ($f4f3, $fbc1, $fbee)."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_release_vice as trv  # noqa: E402  (modules, not classes: unittest would collect them here)
import test_star_vice as tsv  # noqa: E402
import d64lay  # noqa: E402

ML = 0xC000
NAMEP, DLY, DLYF, RES, DONE = 0xC100, 0xC0F0, 0xC0F1, 0xC0F2, 0xC0F4


def routine():
    """SETNAM/SETLFS/LOAD the file (SA 1), wait DLY x ~1,000 + DLYF x 5 cycles, LOAD"$" to $4000, DONE=$A5."""
    n = len(trv.Release.FILE)
    c = bytes([
        0xA9, n, 0xA2, NAMEP & 255, 0xA0, NAMEP >> 8, 0x20, 0xBD, 0xFF,     # SETNAM
        0xA9, 1, 0xA2, 8, 0xA0, 1, 0x20, 0xBA, 0xFF,                        # SETLFS 1,8,1
        0xA9, 0, 0x20, 0xD5, 0xFF,                                          # LOAD
        0x8D, RES & 255, RES >> 8,
        0xAC, DLY & 255, DLY >> 8,                                          # LDY DLY
        0xF0, 0x08,                                                         # BEQ fine
        0xA2, 199, 0xCA, 0xD0, 0xFD, 0x88, 0xD0, 0xF8,                      # ms: LDX #199 / DEX / BNE / DEY / BNE
        0xAE, DLYF & 255, DLYF >> 8,                                        # fine: LDX DLYF
        0xF0, 0x03, 0xCA, 0xD0, 0xFD,                                       # BEQ +3 / DEX / BNE
        0xA9, 1, 0xA2, (NAMEP + 0x20) & 255, 0xA0, (NAMEP + 0x20) >> 8, 0x20, 0xBD, 0xFF,   # SETNAM "$"
        0xA9, 1, 0xA2, 8, 0xA0, 0, 0x20, 0xBA, 0xFF,                        # SETLFS 1,8,0
        0xA9, 0, 0xA2, 0x00, 0xA0, 0x40, 0x20, 0xD5, 0xFF,                  # LOAD to $4000
        0x8D, (RES + 1) & 255, (RES + 1) >> 8,
        0xA9, 0xA5, 0x8D, DONE & 255, DONE >> 8, 0x60])
    assert len(c) < DLY - ML
    return c


def delays():
    s = os.environ["BREADBIN_HBSWEEP"]
    if ":" in s:
        a, b, k = (int(x) for x in s.split(":"))
        return list(range(a, b + 1, k))
    return [int(x) for x in s.split(",")]


@unittest.skipUnless(os.environ.get("BREADBIN_HBSWEEP"), "a lab sweep: set BREADBIN_HBSWEEP")
class Sweep(unittest.TestCase):
    def test_sweep(self):
        r, a, pa, _ = tsv.Star.disks(self)
        a = bytes(a)
        tcm = d64lay.chain_of(a, trv.Release.FILE.encode())[1]
        lo, hi = tcm[0] | tcm[1] << 8, (tcm[0] | tcm[1] << 8) + len(tcm) - 2
        print("hbsweep: %s at $%04x-$%04x" % (trv.Release.FILE, lo, hi), file=sys.stderr)
        self.assertTrue(hi < ML or lo > NAMEP + 0x40, "the file overlaps the routine")
        fine = 0
        todo, stalls = delays(), []
        while todo:
            with trv.Vice(pa, boot_device=None) as v:
                v.wait_for("ready.", timeout=60)
                v.type('load"*",8,1\n')
                v.wait_for("ready.", timeout=60, after='"*",8,1')
                v.type("run\n")
                v.wait_for("ready.", timeout=60, after="run")
                v._cmd("> %04x %s" % (ML, " ".join("%02x" % b for b in routine())))
                v._cmd("> %04x %s" % (NAMEP, " ".join("%02x" % b for b in trv.Release.FILE.encode().lower())))
                v._cmd("> %04x 24" % (NAMEP + 0x20))
                while todo:
                    d = todo.pop(0)
                    v._cmd("> %04x %02x %02x 00 00 00" % (DLY, d & 255, fine))
                    tag = "sys49152:rem %d" % d
                    v.type(tag + "\n")
                    try:
                        v.wait_for("ready.", timeout=45, after=tag)
                        ok = v.mem(DONE, DONE)[0] == 0xA5
                    except TimeoutError:
                        ok = False
                    if ok:
                        hdr = bytes(v.mem(0x4000, 0x4003))
                        print("hbsweep %d+%d: ok res %s dir %s" % (d, fine, bytes(v.mem(RES, RES + 1)).hex(), hdr.hex()),
                              file=sys.stderr)
                        continue
                    v._cmd("device 8:")
                    regs = " ".join(v._cmd("r").split()[-12:])
                    v._cmd("device c:")
                    print("hbsweep %d+%d: STALL drive %s; c64 %s" % (d, fine, regs, " ".join(v._cmd("r").split()[-12:])),
                          file=sys.stderr)
                    stalls.append(d)
                    break
        print("hbsweep: stalls %s of %d+%d.." % (stalls, len(delays()), fine), file=sys.stderr)
        self.assertEqual(stalls, [])


if __name__ == "__main__":
    unittest.main()
