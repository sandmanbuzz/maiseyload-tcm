"""Host tests for tools/reldisk.py: the release disk's directory bytes and the name rules."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import reldisk  # noqa: E402
import d64lay  # noqa: E402  (reldisk put experiments/gcr on the path)

TREE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class RelDisk(unittest.TestCase):
    PRG = b"\x01\x08" + bytes(range(256)) * 3            # 770 bytes: 4 blocks

    def test_layout(self):
        img, ents = reldisk.build("MAISEYLOAD", "BUILD 1E3F", self.PRG, readme=b"\x01\x08\x00\x00",
                                  readme_text=b"HELLO\r", art=["=" * 16, " {B0}{AE} CAT"], file="MAISEYLOAD/TCM")
        self.assertEqual(d64lay.validate(bytearray(img)), [])
        self.assertEqual(ents, [(0x82, 4, b"MAISEYLOAD/TCM"), (0xC0, 0, b"BUILD 1E3F"), (0xC0, 0, b"=" * 16),
                                (0xC0, 0, b" \xb0\xae CAT"), (0x82, 1, b"README"), (0x81, 1, b"README TEXT")])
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

    def test_stage(self):
        """The boot stage first, the hook second at interleave 13; the stage holds the hook's first T/S, its
        blocks, the XOR of their data and its end address, as read back from the disk; 3 blocks at most."""
        prg = b"\x01\x08" + bytes(range(256)) * 40                  # 10,242 bytes: 41 blocks
        on = b"\x01\x08" + bytes(range(256)) * 2
        info = {}
        img, ents = reldisk.build("MAISEYLOAD", "BUILD 1E3F", prg, file="MAISEYLOAD/TCM", hook="MAISEYLOAD/HOOK",
                                  on=("MANXLOAD/TCM", on, "MANX: SCREEN ON"), info=info)
        img = bytearray(img)
        self.assertEqual(d64lay.validate(img), [])
        self.assertEqual([(t, n, nm) for t, n, nm in ents],
                         [(0x82, 3, b"MAISEYLOAD/TCM"), (0x82, 41, b"MAISEYLOAD/HOOK"), (0x82, 3, b"MANXLOAD/TCM"),
                          (0xC0, 0, b"MANX: SCREEN ON"), (0xC0, 0, b"BUILD 1E3F")])
        chain, data = d64lay.chain_of(img, b"MAISEYLOAD/HOOK")
        self.assertEqual(data, prg)
        self.assertEqual(chain, info["chain"])
        self.assertEqual(chain[1], (chain[0][0], chain[0][1] + reldisk.HOOKIL), "interleave 13")
        st = d64lay.chain_of(img, b"MAISEYLOAD/TCM")[1]
        self.assertEqual(st, info["stage"])
        self.assertLessEqual(len(st), 254 * 3, "the stage grew past 3 blocks")
        L = info["labels"]
        ck = 0
        for t, s_ in chain:
            o = d64lay.offset(t, s_)
            for b in img[o + 2:o + 256]:
                ck ^= b
        rc = lambda a: L["rcvi"] - 0x07FF + a - L["rcv"]              # noqa: E731  a receiver address's offset
        dv = lambda a: L["drvi"] - 0x07FF + a - 0x0500                # noqa: E731  a drive part address's offset
        self.assertEqual(st[rc(L["en"]) + 2:rc(L["en"]) + 4], bytes([0x49, ck]), "eor #CK")
        self.assertEqual(st[dv(L["nb"]) - 4:dv(L["nb"])], bytes([0xA9, chain[0][0], 0xA2, chain[0][1]]), "T0, S0")
        self.assertEqual(st[dv(0x0507):dv(0x0509)], bytes([0xA9, len(chain)]), "HB in the drive part")
        end = 0x0801 + len(prg) - 2
        self.assertEqual(st[L["pe"] - 0x07FF:L["pe"] - 0x07FF + 2], bytes([0xA9, end & 255]), "END")
        self.assertIn(b"MAISEYLOAD/HOOK", st, "the fallback's name")
        fl = d64lay.chain_of(img, b"MAISEYLOAD/TCM")[0]
        self.assertNotEqual(fl[0], chain[0])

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
        self.assertIn(b"8,174 bytes a second in. 3,079 out.", t)
        flat = b" ".join(lines)                                   # Krill's notice whole (BSD-3 condition 2)
        self.assertIn(b"Read loop derived from study and consultation of Loader by Krill which is copyright 2022 Gunnar Ruthenberg, under the licence below. REDISTRIBUTION AND USE", flat)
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
        import ldboot
        self.assertIn(b"M-R\x86\xd5\x03" + ldboot.SIG, p, "the typer's 1541 check is the stage's")
        self.assertIn(b"M-W\x7e\x00\x01\x00", p, "the typer clears the DOS's last-LOAD track")
        self.assertLess(len(p), 254 * 6)

    def test_hook_builds(self):
        """The product hook and its screen-on build: two different PRGs at $0801, each the size its blocks
        say. No hash pinned: the hook changes under fixes; a swap or a mix-up is what is caught here."""
        h, on = reldisk.hook_prg(), reldisk.hook_prg(scron=True)
        self.assertEqual((h[:2], on[:2]), (b"\x01\x08", b"\x01\x08"))
        self.assertNotEqual(h, on, "the screen-on build is the hook itself")
        self.assertEqual(h, reldisk.hook_prg(), "the hook's build is not deterministic")
        for p in (h, on):
            self.assertIn(b"\x9e2061\x00", p[:16], "the installer's SYS")

    def run_main(self, *args):
        """main() into a temporary D64: (exit code, its JSON, the image)."""
        import contextlib
        import io
        import json
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            out = os.path.join(tmp, "r.d64")
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = reldisk.main(["--out", out, *args])
            img = open(out, "rb").read() if os.path.exists(out) else None
        return rc, json.loads(buf.getvalue()), img

    def test_main_stage_and_on(self):
        """The CLI as the release builds it: the stage first, --prg as MAISEYLOAD/HOOK at interleave 13,
        --on-prg as MANXLOAD/TCM with its note under it, the build line; each file's bytes under its own
        name (a --prg/--on-prg swap fails here), the stage's chain T/S that of the hook it was built for."""
        import tempfile
        hook = b"\x01\x08" + bytes([0x11]) * 2538                # 2,540 bytes: 10 blocks
        on = b"\x01\x08" + bytes([0x22]) * 1268                  # 1,270 bytes: 5 blocks
        with tempfile.TemporaryDirectory() as tmp:
            hp, op = os.path.join(tmp, "h.prg"), os.path.join(tmp, "o.prg")
            open(hp, "wb").write(hook)
            open(op, "wb").write(on)
            rc, js, img = self.run_main("--name", "MAISEYLOAD", "--file", "MAISEYLOAD/TCM", "--build", "BUILD 1E3F",
                                        "--prg", hp, "--on-file", "MANXLOAD/TCM", "--on-prg", op, "--on-note", "MANX: SCREEN ON")
        self.assertEqual(rc, 0, js)
        self.assertEqual([e[0] for e in js["entries"]], ["PRG", "PRG", "PRG", "DEL<", "DEL<"])
        self.assertEqual([e[2] for e in js["entries"]], ["MAISEYLOAD/TCM", "MAISEYLOAD/HOOK", "MANXLOAD/TCM", "MANX: SCREEN ON", "BUILD 1E3F"])
        self.assertEqual([e[1] for e in js["entries"]], [3, 10, 5, 0, 0])
        img = bytearray(img)
        self.assertEqual(d64lay.validate(img), [])
        hc, hd = d64lay.chain_of(img, b"MAISEYLOAD/HOOK")
        self.assertEqual(hd, hook, "--prg is not MAISEYLOAD/HOOK")
        self.assertEqual(d64lay.chain_of(img, b"MANXLOAD/TCM")[1], on, "--on-prg is not MANXLOAD/TCM")
        self.assertEqual(hc[1], (hc[0][0], hc[0][1] + reldisk.HOOKIL), "interleave 13")
        st = d64lay.chain_of(img, b"MAISEYLOAD/TCM")[1]
        info = {}
        reldisk.build("MAISEYLOAD", "BUILD 1E3F", hook, file="MAISEYLOAD/TCM", hook="MAISEYLOAD/HOOK",
                      on=("MANXLOAD/TCM", on, "MANX: SCREEN ON"), info=info)
        self.assertEqual(st, info["stage"], "the CLI's stage is not build()'s for this hook")
        self.assertEqual(info["chain"], hc)

    def test_main_default_prgs(self):
        """Without --prg and --on-prg the CLI builds both from this tree: the hook under MAISEYLOAD/HOOK, the
        screen-on build under --on-file, not the other way round."""
        rc, js, img = self.run_main("--name", "MAISEYLOAD", "--file", "MAISEYLOAD/TCM", "--build", "B",
                                    "--on-file", "MANXLOAD/TCM")
        self.assertEqual(rc, 0, js)
        img = bytearray(img)
        self.assertEqual(d64lay.chain_of(img, b"MAISEYLOAD/HOOK")[1], reldisk.hook_prg())
        self.assertEqual(d64lay.chain_of(img, b"MANXLOAD/TCM")[1], reldisk.hook_prg(scron=True))
        n = -(-(len(reldisk.hook_prg())) // 254)
        self.assertEqual(js["entries"][1], ["PRG", n, "MAISEYLOAD/HOOK"])

    SPEC = [bytes.fromhex(r) for r in (
        "20202020adc02053435245454e204f4e",
        "20202020202020202020202020202020",
        "a6a6a6a6a62020202020202020202020",
        "a6a6a6a6a6a620202020202020202020",
        "dfa6a6a6a6a6a6202020202020202020",
        "204d4f5553452f54434d202020202020",
        "2020dfa2a2a2a2a2a220202020202020",
        "202020dfa6a6a6a6a6a6202020202020",
        "20202050454e44494e472f54434d2020",
        "2020202020dfafafafd3afaf20202020",
        "202020202020dfa6a6a6a6a6a6202020",
        "20202020202020dfa6a6a6a6a6a62020",
        "2020202020204b495454454ece54434d",
        "202020202020202020dfa6a6a6a6a6a6",
        "20202020202020202020dfa6a6a6a6a6",
        "20202020202054434d202e2032303236",
    )]

    def test_dirart(self):
        """release/dirart.txt is the owner's directory art byte for byte (art/dir-art-spec.md rows 4-19); with --art
        the disk lists the three PRGs, the art and the README pair last: 21 entries, no build row, 3 dir sectors."""
        rc, js, img = self.run_main("--name", "MAISEYLOAD", "--file", "MAISEYLOAD/TCM", "--build", "B",
                                    "--on-file", "MANXLOAD/TCM", "--art", os.path.join(TREE, "release", "dirart.txt"),
                                    "--typer", "--story", "--ratio", "20", "--load", "8,174", "--save", "3,079")
        self.assertEqual(rc, 0, js)
        img = bytearray(img)
        self.assertEqual(d64lay.validate(img), [])
        names = [e[2] for e in js["entries"]]
        self.assertEqual(len(names), 21, names)
        self.assertEqual(names[:3], ["MAISEYLOAD/TCM", "MAISEYLOAD/HOOK", "MANXLOAD/TCM"])
        self.assertEqual(names[-2:], ["README", "README TEXT"])
        self.assertTrue(all(e[0] == "DEL<" for e in js["entries"][3:19]))
        raw, t, s = [], 18, 1
        sectors = []
        while t:
            sectors.append((t, s))
            blk = img[d64lay.offset(t, s):d64lay.offset(t, s) + 256]
            raw += [blk[i + 5:i + 21] for i in range(0, 256, 32) if blk[i + 2]]
            t, s = blk[0], blk[1]
        self.assertEqual(sectors, [(18, 1), (18, 4), (18, 7)])
        self.assertEqual([bytes(r) for r in raw[3:19]], self.SPEC)

    def test_main_refuses(self):
        for args in (("--on-prg", "x.prg"), ("--on-note", "N"), ("--story",), ("--story", "--ratio", "20", "--load", "1")):
            rc, js, img = self.run_main("--name", "Z", "--build", "B", "--prg", "/dev/null", *args)
            self.assertEqual(rc, 1, args)
            self.assertIn("error", js)
            self.assertIsNone(img)

    def test_names_refused(self):
        for bad in ("A" * 17, "lower", "/\\_/\\", "Q\"", "{A0}", "^", "_"):
            with self.assertRaises(ValueError, msg=bad):
                reldisk.pet(bad)
        self.assertEqual(reldisk.pet("[ART] {C1}"), b"[ART] \xc1")
        self.assertEqual(len(reldisk.pet("X" * 16)), 16)


if __name__ == "__main__":
    unittest.main()
