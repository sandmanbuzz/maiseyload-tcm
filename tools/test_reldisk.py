"""Host tests for tools/reldisk.py: the release disk's directory bytes and the name rules."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import reldisk  # noqa: E402
import d64lay  # noqa: E402  (reldisk put experiments/gcr on the path)


class RelDisk(unittest.TestCase):
    PRG = b"\x01\x08" + bytes(range(256)) * 3            # 770 bytes: 4 blocks

    def test_layout(self):
        img, ents = reldisk.build("MAISEYLOAD", "BUILD 1E3F", self.PRG, readme=b"\x01\x08\x00\x00",
                                  readme_text=b"HELLO\r", art=["=" * 16, " {B0}{AE} CAT"], file="MAISEYLOAD/TCM")
        self.assertEqual(d64lay.validate(bytearray(img)), [])
        self.assertEqual(ents, [(0x82, 4, b"MAISEYLOAD/TCM"), (0xC0, 0, b"BUILD 1E3F"), (0x82, 1, b"README"),
                                (0x81, 1, b"README TEXT"), (0xC0, 0, b"=" * 16), (0xC0, 0, b" \xb0\xae CAT")])
        bam = img[d64lay.offset(18, 0):d64lay.offset(18, 0) + 256]
        self.assertEqual(bam[0x90:0xa0], b"MAISEYLOAD".ljust(16, b"\xa0"))
        self.assertEqual(bam[0xa2:0xa4], b"TC")
        chain, data = d64lay.chain_of(bytearray(img), b"MAISEYLOAD/TCM")
        self.assertEqual(data, self.PRG)

    def test_del_chain(self):
        """A DEL entry's chain is the directory's (18/1), not 0/0: the DOS's V follows it and stops at track 0
        with 66 (seen in VICE, tests/test_release_vice.py test_validate); validate() says so too."""
        img, _ = reldisk.build("Z", "B", self.PRG, art=["A"])
        img, o = bytearray(img), d64lay.offset(18, 1)
        dels = [o + 32 * e for e in range(8) if img[o + 32 * e + 2] == reldisk.DEL_LOCKED]
        self.assertEqual([tuple(img[e + 3:e + 5]) for e in dels], [(18, 1)] * 2)
        img[dels[0] + 3:dels[0] + 5] = b"\x00\x00"
        self.assertEqual(len(d64lay.validate(img)), 1)

    def test_screen_on_second(self):
        on = b"\x01\x08" + bytes(range(256)) * 2
        img, ents = reldisk.build("Z", "B", self.PRG, file="Z/TCM", on=("Z-ON/TCM", on, "Z: SCREEN ON"))
        self.assertEqual(d64lay.validate(bytearray(img)), [])
        self.assertEqual([(t, n) for t, _, n in ents],
                         [(0x82, b"Z/TCM"), (0x82, b"Z-ON/TCM"), (0xC0, b"Z: SCREEN ON"), (0xC0, b"B")])
        self.assertEqual(d64lay.chain_of(bytearray(img), b"Z-ON/TCM")[1], on)

    def test_second_directory_block(self):
        img, ents = reldisk.build("X", "B", self.PRG, art=["L%d" % i for i in range(12)])
        self.assertEqual(d64lay.validate(bytearray(img)), [])
        self.assertEqual([n for _, _, n in ents][-1], b"L11")
        self.assertEqual(len(ents), 14)

    SUBS = {"NAME": "MAISEYLOAD", "BUILD": "BUILD 1E3F", "RATIO": "20", "LOAD": "8,174", "SAVE": "3,079", "ONFILE": "MANXLOAD/TCM"}

    def test_story(self):
        p = reldisk.story(self.SUBS)
        self.assertTrue(all(0x20 <= c <= 0x5D and c != 0x5C or 0xC1 <= c <= 0xDA or c == 13 for c in p))
        t = reldisk.ascii_of(p).encode()
        lines = t.split(b"\r")
        self.assertEqual(lines[-1], b"", "a CR ends every line")
        self.assertLessEqual(max(map(len, lines)), 39)
        self.assertNotIn(b"@", t)
        self.assertIn(b"8,174 BYTES A SECOND IN. 3,079 OUT.", t)
        flat = b" ".join(lines)                                   # Krill's notice whole (BSD-3 condition 2)
        self.assertIn(b"READ LOOP DERIVED FROM STUDY AND CONSULTATION OF LOADER BY KRILL WHICH IS COPYRIGHT 2022 GUNNAR RUTHENBERG, UNDER THE LICENCE BELOW. REDISTRIBUTION AND USE", flat)
        self.assertIn(b"EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE.", flat)

    def test_story_refuses(self):
        with self.assertRaises(ValueError):
            reldisk.story({k: v for k, v in self.SUBS.items() if k != "LOAD"})
        with self.assertRaises(ValueError):
            reldisk.story(dict(self.SUBS, NAME="X" * 40))

    def test_story_case(self):
        """Mixed case for the lower/upper set: a capital is $C1-$DA, a small letter $41-$5A."""
        import tempfile
        with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False) as f:
            f.write("Maisey @NAME@\n")
        try:
            self.assertEqual(reldisk.story({"NAME": "X"}, f.name), b"\xcdAISEY \xd8\r")
        finally:
            os.unlink(f.name)
        self.assertEqual(reldisk.ascii_of(b"\xcdAISEY \xd8\r"), "Maisey X\r")

    def test_charset(self):
        """release/hoshi.chr, which the typer includes, is what sfont makes of release/hoshi.png."""
        with open(os.path.join(os.path.dirname(reldisk.FONT), "hoshi.chr"), "rb") as f:
            c = f.read()
        try:
            import sfont
        except ImportError:                                         # no PIL (the CI container)
            sfont = None
        if sfont:
            self.assertEqual(c, sfont.charset(sfont.glyphs(reldisk.FONT)), "make hoshi.chr again")
        self.assertEqual(len(c), 1024)
        self.assertEqual(c[32 * 8:33 * 8], bytes(8), "screen code 32 is a space")
        for sc in (1, 26, 48, 57, 65, 90):                          # a z 0 9 A Z have ink
            self.assertNotEqual(c[sc * 8:sc * 8 + 8], bytes(8), sc)
        self.assertNotEqual(c[1 * 8:2 * 8], c[65 * 8:66 * 8], "a is not A")

    def test_typer(self):
        p = reldisk.typer_prg()
        self.assertEqual(p[:2], b"\x01\x08")
        self.assertIn(b"\x9e2061\x00", p)
        self.assertIn(b"README TEXT,S,R", p)
        self.assertLess(len(p), 254 * 6)

    def test_names_refused(self):
        for bad in ("A" * 17, "lower", "/\\_/\\", "Q\"", "{A0}", "^", "_"):
            with self.assertRaises(ValueError, msg=bad):
                reldisk.pet(bad)
        self.assertEqual(reldisk.pet("[ART] {C1}"), b"[ART] \xc1")
        self.assertEqual(len(reldisk.pet("X" * 16)), 16)


if __name__ == "__main__":
    unittest.main()
