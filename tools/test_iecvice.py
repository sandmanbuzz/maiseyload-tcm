"""Host-side checks for iecvice: site scan, exec-hit parsing, the line model and the replay."""
import gzip
import os
import tempfile
import unittest

import iecvice as iv

# Two exec hits as the VICE monitor prints them (C64 then drive), plus a store hit for the check.
TEXT = """#84 (Trace  exec ee9c)  253/$0fd,  37/$25
.C:ee9c  8D 00 DD    STA $DD00      - A:17 X:01 Y:87 SP:ec NV-..I.C  1000
#7 (Trace store dd00)  253/$0fd,  40/$28
.8:0412  AD 00 1C    LDA $1C00      - A:00 X:00 Y:00 SP:ff ..-..I..  1003
#90 (Trace  exec 0640)   10/$00a,   2/$02
.8:0640  8E 00 18    STX $1800      - A:00 X:02 Y:00 SP:ff ..-..I..  1100
#91 (Trace store 1800)   10/$00a,   4/$04
.C:ee9f  60          RTS            - A:17 X:01 Y:87 SP:ec NV-..I.C  1104
#92 (Trace  exec 0650)   10/$00a,   9/$09
.8:0650  A9 00       LDA #$00       - A:00 X:08 Y:00 SP:ff ..-..I..  1110
"""


class IecviceTests(unittest.TestCase):
    def test_sites_fold_via_mirrors_and_skip_other_targets(self):
        drv = bytearray(0x800)
        drv[0x100:0x103] = b"\x8d\x10\x18"        # STA $1810: VIA 1 mirror of $1800
        drv[0x200:0x203] = b"\x8d\x00\x1c"        # STA $1C00: VIA 2, not the bus
        c64 = bytearray(0x10000)
        c64[0x900:0x903] = b"\x8e\x02\xdd"        # STX $DD02
        got = {(s["side"], s["pc"], s["target"]) for s in iv.sites({"drvram": bytes(drv), "c64ram": bytes(c64)})}
        self.assertEqual(got, {("8", 0x100, 0x1800), ("C", 0x900, 0xDD02)})

    def test_execs_parse_and_keep_order(self):
        hits = iv.execs(TEXT)
        self.assertEqual([(h[0], h[1], h[2]) for h in hits], [(1000, "C", 0xEE9C), (1100, "8", 0x640),
                                                              (1110, "8", 0x650)])

    def test_harvest_keeps_only_hits_whose_printed_store_agrees(self):
        got = [(h["side"], h["pc"], h["target"]) for h in iv.harvest(TEXT + """#93 (Trace store 1800)  1/$001,  1/$01
.8:0700  9D F0 17    STA $17F0,X    - A:00 X:10 Y:00 SP:ff ..-..I..  1200
""")]
        self.assertEqual(got, [("8", 0x700, 0x1800)])     # the other two hits printed the other CPU

    def test_store_decodes_register_and_index(self):
        self.assertEqual(iv.store("C", b"\x8d\x00\xdd", 0x17, 0, 0), (0xDD00, 0x17, 3))
        self.assertEqual(iv.store("C", b"\x9d\xfe\xdc", 0x17, 2, 0), (0xDD00, 0x17, 4))
        self.assertEqual(iv.store("8", b"\x8f\x00\x18", 0x0F, 0x0A, 0), (0x1800, 0x0A, 3))
        self.assertIsNone(iv.store("8", b"\xa9\x00", 0, 0, 0))
        self.assertIsNone(iv.store("C", b"\x8d\x00\xdc", 0, 0, 0))

    def test_lines_model(self):
        idle = iv.lines((0x00, 0x3F), (0x00, 0x1A))
        self.assertEqual(idle, iv.CLK | iv.DATA | iv.ATN)
        self.assertEqual(iv.lines((0x08, 0x3F), (0x00, 0x1A)) & iv.DATA, 0)    # ATN held, ATNA 0: drive holds DATA
        self.assertEqual(iv.lines((0x08, 0x3F), (0x10, 0x1A)) & iv.DATA, iv.DATA)
        self.assertEqual(iv.lines((0x00, 0x3F), (0x08, 0x1A)) & iv.CLK, 0)

    def test_analyse_replays_and_checks(self):
        with tempfile.TemporaryDirectory() as d:
            with gzip.open(os.path.join(d, "iec-pal-load.txt.gz"), "wt") as f:
                f.write(TEXT)
            edges, s = iv.analyse(d, "pal", nbytes=100)
        self.assertEqual(s["stores"], {"1800": 1, "dd00": 1})
        self.assertTrue(s["check"]["ok"])
        self.assertEqual(s["not_stores"], 1)
        # $17 out: bit 4 holds CLK (ATN, DATA free); then the drive's PB1 holds DATA, three cycles in
        self.assertEqual(edges, [[1003, iv.DATA | iv.ATN, 0xEE9C], [1103, iv.ATN, 0x10640]])
        self.assertEqual(s["e2e"]["cycles"], edges[-1][0] - edges[0][0])
        self.assertNotIn("window", s)

    def test_window_from_border_marks(self):
        on = "#5 (Trace store d020)  1/$001,  2/$02\n.C:0b62  EE 20 D0    INC $D020      - A:00 X:00 Y:20 SP:f2 N.-.....  990\n"
        drv = "#5 (Trace store d020)  1/$001,  2/$02\n.8:0412  AD 00 1C    LDA $1C00      - A:00 X:00 Y:00 SP:ff ..-..I..  1050\n"
        off = "#5 (Trace store d020)  1/$001,  2/$02\n.C:0b6e  CE 20 D0    DEC $D020      - A:03 X:9C Y:CF SP:f2 N.-B....  1090\n"
        with tempfile.TemporaryDirectory() as d:
            with gzip.open(os.path.join(d, "iec-pal-load.txt.gz"), "wt") as f:
                f.write(on + TEXT.replace("#90", drv + "#90") + off)
            edges, s = iv.analyse(d, "pal", nbytes=100)
        self.assertEqual(s["marks"], [[990, "store d020"], [1090, "store d020"]])   # the drive-context hit is no mark
        self.assertEqual(s["window"]["edges_before"], 0)
        self.assertEqual(s["window"]["edges_after"], 1)                        # the edge at 1103 is past the border
        self.assertEqual(s["window"]["bus_ms"], 0.0)


if __name__ == "__main__":
    unittest.main()
