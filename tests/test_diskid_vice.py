"""A disk whose BAM ID ($A2/$A3 of 18/0) is not its headers' (owner, 2026-12-16: a cracked game's blanked
ID, a BAM edited by hand) loads fast after a disk change: the hook takes the disk's ID from the header of
the first directory block it reads (18/1), never from the BAM (18/0 is not read). A D64 cannot say this (VICE and the Ultimate build every header from the BAM's
ID), so the disks are G64s with headers "G7" and a BAM ID of $A0 $A0, then "XY".

    tools/ci/run.sh test-only T="tests.test_diskid_vice"
"""
import os
import struct
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools"))
import test_release_vice as trv  # noqa: E402  (module imports: a class import would run its tests here too)
import test_star_vice as tsv  # noqa: E402
import d64lay  # noqa: E402
import gcr  # noqa: E402

OFF = [0]
for _t in range(1, 36):
    OFF.append(OFF[-1] + gcr.sectors(_t) * 256)


def g64(img, ident):
    """A G64 of a 35-track D64 image, every header carrying ident (2 bytes), whatever the BAM says."""
    nt, size = 84, 7928
    hdr = b"GCR-1541" + bytes([0, nt]) + struct.pack("<H", size)
    offs, speeds, body = [], [], b""
    base = len(hdr) + 8 * nt
    for ht in range(nt):
        t = ht // 2 + 1
        if ht % 2 or t > 35:
            offs.append(0)
            speeds.append(0)
            continue
        n = gcr.sectors(t)
        raw = gcr.track_gcr(t, [bytes(img[OFF[t - 1] + 256 * s:OFF[t - 1] + 256 * s + 256]) for s in range(n)],
                            ident[0], ident[1])
        offs.append(base + len(body))
        speeds.append(3 if t <= 17 else 2 if t <= 24 else 1 if t <= 30 else 0)
        body += struct.pack("<H", len(raw)) + raw + b"\x00" * (size - len(raw))
    return hdr + struct.pack("<%dI" % nt, *offs) + struct.pack("<%dI" % nt, *speeds) + body


class DiskId(unittest.TestCase):
    FAST = 0

    def test_bam_id_not_headers(self):
        r, a, pa, _ = tsv.Star.disks(self)
        L = r["labels"]
        self.FAST = tsv.Star.FAST
        d = d64lay.Disk(name=b"GAMES", ident=b"G7")
        games = {n: d64lay.rand_prg(k, k, 0x1000) for n, k in ((b"GAME1", 5), (b"GAME2", 7))}
        for n, p in games.items():
            d.add(n, p)
        paths = []
        for tag, bam in (("blank", b"\xa0\xa0"), ("other", b"XY")):
            img = bytearray(d.img)
            img[OFF[17] + 0xA2:OFF[17] + 0xA4] = bam
            p = os.path.join(trv.ROOT, "build", "t_diskid_%s.g64" % tag)
            open(p, "wb").write(g64(img, b"G7"))
            paths.append((tag, p))
        with trv.Vice(pa, boot_device=None) as v:
            v.wait_for("ready.", timeout=60)
            v.type('load"*",8,1\n')
            v.wait_for("ready.", timeout=60, after='"*",8,1')
            v.type("run\n")
            v.wait_for("ready.", timeout=60, after="run")
            for tag, p in paths:
                v._cmd('attach "%s" 8' % p)
                v._cmd("x")
                for n, want in (("*", games[b"GAME1"]), ("game2", games[b"GAME2"]), ("0:*", games[b"GAME1"])):
                    print("diskid %s:" % tag, end=" ", file=sys.stderr)
                    tsv.Star.load(self, v, L, n, want)


if __name__ == "__main__":
    unittest.main()
