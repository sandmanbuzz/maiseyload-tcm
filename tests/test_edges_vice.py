"""The edges of what the hook loads fast: the lowest load address ($033C, the cassette buffer: just past the
stub's variables) and the highest end ($D000, the I/O page). Inside them every file is fast, whatever its
last block's length; outside, the ROM loads it (rst 7) with the same bytes, end address and ST.

    tools/ci/run.sh test-only T="tests.test_edges_vice"
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_swap_vice as tsw  # noqa: E402  (a module import: a class import would run its tests here too)
import test_save_fresh_vice as tsf  # noqa: E402

FILES = [   # name, load address, bytes
    (b"CASS", 0x0340, 150),            # the cassette buffer
    (b"CASS0", 0x033C, 190),           # its first byte, the lowest fast address
    (b"TOP", 0xC000, 0x1000),          # ends at $D000: 17 blocks, the last one short
    (b"TOPFULL", 0xD000 - 16 * 254 + 2, 16 * 254 - 2),   # ends at $D000 on a block's last byte
    (b"TOP1", 0xCF80, 0x80),           # one block, ends at $D000
    (b"TOP1FULL", 0xCF04, 252),        # one whole block, ends at $D000
    (b"TOP2", 0xCF00, 0x100),          # two blocks, the second 4 bytes
    (b"OVER", 0xC000, 0x1001),         # ends at $D001: the ROM's (it stores the last byte into the I/O page)
    (b"OVER1", 0xCF80, 0x81),          # the same in one block
    (b"OVER2", 0xCF00, 0x101),         # and in two
    (b"OVER0", 0xCF05, 0x100),         # block 0 ends on $D000 itself, a block after it
    (b"INBUF", 0x0200, 40),            # below $033C: the ROM's
]


class Edges(tsw.Boot, unittest.TestCase):
    TAG = "e"

    def test_edges(self):
        img, sl, files = tsw.disk(b"E9", [(n, la, k, 10, None) for n, la, k in FILES])
        v, s = self.boot()
        with v:
            p = os.path.join(tsw.trv.ROOT, "build", "t_edges.d64")
            with open(p, "wb") as f:
                f.write(img)
            s.disks["ED"] = {"path": p, "slots": list(sl), "files": dict(files)}
            s.attach("ED")
            for n, la, k in FILES + FILES[:3]:
                want = 7 if la < 0x033C or la + k > 0xD000 else tsw.FAST
                guard = 0x0400 <= la and not 0xA000 <= la - 4 < 0xC000   # (the monitor reads BASIC's ROM there)
                s.mon("> d000 00 00 00 00", *(["> %04x 5a 5a 5a 5a" % (la - 4)] if guard else []))
                s.load(n.decode().lower(), n, rst_want=want)
                if guard:
                    self.assertEqual(bytes(v.mem(la - 4, la - 1)), b"ZZZZ", "%r: bytes below the file" % n)
                if want == tsw.FAST:
                    self.assertEqual(bytes(v.mem(0xD000, 0xD003)), bytes(4), "%r: a store into the I/O page" % n)
            s.mon("> d000 00")
            s.star("*")


class EdgesOn(tsf.OnBoot, Edges):
    """The same through the screen-on build (no BST: the other block path)."""
    TAG = "eo"


if __name__ == "__main__":
    unittest.main()
