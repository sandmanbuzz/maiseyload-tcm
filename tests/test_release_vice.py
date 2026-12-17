"""VICE run of the release disk (tools/reldisk.py) as a user meets it: autostart the first file (the boot
stage, which fast-loads the hook PRG and starts its installer), LIST the directory, then LOAD the hook PRG
and the stage again through the installed hook.

    tools/ci/run.sh test-only T="tests.test_release_vice"
"""
import os
import sys
import time
import unittest

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, os.path.join(ROOT, "tools"))
from vicetest import Vice  # noqa: E402
import reldisk  # noqa: E402
import d64lay  # noqa: E402  (reldisk put experiments/gcr on the path)

ILOAD_ROM = 0xF4A5


class Release(unittest.TestCase):
    NAME, FILE, HOOK, ON, BUILD = "MAISEYLOAD", "MAISEYLOAD/TCM", "MAISEYLOAD/HOOK", "MANXLOAD/TCM", "BUILD TEST"
    NOTE = "MANX: SCREEN ON"
    ART = ["================", "IN MEMORY OF", " MOUSE", "================"]
    with open(os.path.join(ROOT, "release", "dirart.txt"), encoding="ascii") as f:
        DIRART = [ln.rstrip("\n") for ln in f if ln.rstrip("\n")]    # the shipped art: no build line, no -ON note
    DIRTEXT = ["mouse/tcm", "pending/tcm", "tcm . 2026"]                 # its rows that list as plain text

    def test_autostart_list_and_reload(self):
        r = reldisk.hook_build()
        img, ents = reldisk.build(self.NAME, self.BUILD, hook=self.HOOK, prg=r["prg"], readme_text=b"HELLO\r",
                                  art=self.ART, file=self.FILE, on=(self.ON, reldisk.hook_prg(scron=True), self.NOTE))
        self.run_disk(img, ents, self.HOOK, r, again=self.FILE)

    def test_screen_on(self):
        """The screen-on build as a user picks it: LOAD"MANXLOAD/TCM",8,1 by hand (it is second), RUN, then
        the same LOAD again through it."""
        on, res = reldisk.hook_build(scron=True), reldisk.hook_build()
        img, ents = reldisk.build(self.NAME, self.BUILD, hook=self.HOOK, prg=res["prg"], file=self.FILE,
                                  on=(self.ON, on["prg"], self.NOTE))
        self.run_disk(img, ents, self.ON, on, first=self.ON.lower(), first_r=res, hand=True, again=self.FILE)

    def test_readme(self):
        """LOAD"README",8 and RUN with the hook installed: the typer types README TEXT a page at a time, a key
        turns the page, and it ends at READY with the hook still in, and still fast: the typer's M-W into a
        1541 (its last-LOAD track) leaves the resident drive code alone. LOAD"*",8,1 and RUN typed, not VICE's
        autostart."""
        subs = {"NAME": self.NAME, "BUILD": self.BUILD, "RATIO": "20", "LOAD": "8,174", "SAVE": "3,079", "ONFILE": self.ON}
        text = reldisk.ascii_of(reldisk.story(subs)).lower().split("\r")
        last = [ln.rstrip() for ln in text if ln.strip()][-1]              # the last page has no prompt
        r = reldisk.hook_build()
        img, ents = reldisk.build(self.NAME, self.BUILD, hook=self.HOOK, prg=r["prg"], readme=reldisk.typer_prg(),
                                  readme_text=reldisk.story(subs), file=self.FILE)
        path = os.path.join(ROOT, "build", "t_release.d64")
        with open(path, "wb") as f:
            f.write(img)
        with Vice(path, boot_device=None) as v:
            v.wait_for("ready.", timeout=60)
            v.type('load"*",8,1\n')
            v.wait_for("ready.", timeout=60, after='"*",8,1')
            v.type("run\n")
            v.wait_for("ready.", timeout=60, after="run")
            v.type('load"readme",8\n')
            v.wait_for("ready.", timeout=60, after='"readme",8')
            v.type("run\n")
            s = v.wait_for("RUN/STOP: OUT", timeout=60)          # the first page: the screen was cleared
            d018, d020, d021 = v.mem(0xd018, 0xd018)[0] & 0xfe, v.mem(0xd020, 0xd020)[0] & 15, v.mem(0xd021, 0xd021)[0] & 15
            self.assertEqual((d018, d020, d021), (0x1c, 0, 0), "Hoshi at $3000, black border and background")
            self.assertEqual(v.mem(0x0286, 0x0286)[0], 15)
            pages, seen = 1, []
            while True:
                seen += [ln.rstrip().lower() for ln in s.splitlines()]
                if "ANY KEY: MORE" not in s:
                    break
                self.assertLess(pages, 20, "the typer does not end")
                v.type(" ")
                deadline, old = time.time() + 60, s
                while True:                                          # another page with its prompt, or READY at the end
                    s = v.screen()                                   # (warp can type a page between two polls)
                    if s != old and ("ANY KEY: MORE" in s or last in s.lower()):
                        break
                    self.assertLess(time.time(), deadline, "no page and no READY:\n" + s)
                    time.sleep(0.5)
                pages += 1
            print("pages", pages, file=sys.stderr)
            for ln in (text[0], text[1], "krill which is copyright 2022 gunnar", "...and to everyone who ever waited for", last):
                self.assertIn(ln, seen, "%r not typed" % ln)
            time.sleep(3)
            self.assertNotIn("ready.", v.screen(), "the last page left without RUN/STOP")
            self.stop_out(v)
            lo, hi = v.mem(0x0330, 0x0331)
            self.assertNotEqual(lo | hi << 8, ILOAD_ROM, "the hook was lost")
            n = [n for _, n, name in ents if name == self.HOOK.encode()][0]
            self.poke_rst(v, r["labels"])
            v.type('?chr$(147)\nload"%s",8\n' % self.HOOK.lower())
            v.wait_for("ready.", timeout=60, after='"%s",8' % self.HOOK.lower())
            rst, nacc = self.rst_nacc(v, r["labels"])
            print("%s after the typer: rst %d, nacc %d of %d blocks" % (self.HOOK, rst, nacc, n), file=sys.stderr)
            self.assertEqual(bytes(v.mem(0x0801, 0x0801 + len(r["prg"]) - 3)), r["prg"][2:], "the LOAD after the typer")
            self.assertEqual((rst, nacc), (0, n), "the LOAD after the typer was not fast")

    def test_readme_last_page(self):
        """A text of exactly two pages: the last line fills the second page, and the typer stays on it with
        no prompt for a third and no READY; a key there does not leave (owner, 2026-12-16), RUN/STOP does."""
        lines = ["LINE %d" % i for i in range(1, 49)]
        img, _ = reldisk.build(self.NAME, self.BUILD, hook=self.HOOK, prg=reldisk.hook_prg(), readme=reldisk.typer_prg(),
                               readme_text="\r".join(lines).encode() + b"\r", file=self.FILE)
        path = os.path.join(ROOT, "build", "t_release.d64")
        with open(path, "wb") as f:
            f.write(img)
        with Vice(path) as v:
            v.wait_for("ready.", timeout=60, after="run")
            v.type('load"readme",8\n')
            v.wait_for("ready.", timeout=60, after='"readme",8')
            v.type("run\n")
            v.wait_for("RUN/STOP: OUT", timeout=60)
            v.type(" ")
            v.wait_for("line 48", timeout=60)
            time.sleep(3)
            v.type(" ")
            time.sleep(3)
            s = v.screen()
            print(s, file=sys.stderr)
            self.assertNotIn("RUN/STOP: OUT", s, "a prompt after the last page")
            self.assertNotIn("ready.", s, "a key left the last page")
            self.assertIn("line 48", s)
            self.stop_out(v)

    def test_readme_then_star(self):
        """The README's order on a fresh machine: LOAD"README",8, RUN, RUN/STOP out of the typer, then
        LOAD"*",8,1 and RUN as the README says. The 1541 DOS's "*" is the last file loaded with SA 0 or 1
        (README), not the first, once there is one ($7E): the typer clears it on its way out."""
        self.readme_then_star(stop=True)

    def test_readme_to_end_then_star(self):
        """The same with the typer read to its end (a one-line text: EOF, not RUN/STOP)."""
        self.readme_then_star(stop=False)

    def readme_then_star(self, stop):
        subs = {"NAME": self.NAME, "BUILD": self.BUILD, "RATIO": "20", "LOAD": "8,174", "SAVE": "3,079", "ONFILE": self.ON}
        info = {}
        img, _ = reldisk.build(self.NAME, self.BUILD, hook=self.HOOK, prg=reldisk.hook_prg(), readme=reldisk.typer_prg(),
                               readme_text=reldisk.story(subs) if stop else b"HI\r", file=self.FILE,
                               on=(self.ON, reldisk.hook_prg(scron=True), self.NOTE), info=info)
        stage, typer = info["stage"], reldisk.typer_prg()
        path = os.path.join(ROOT, "build", "t_release.d64")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(img)
        with Vice(path, boot_device=None) as v:                 # attached, nothing loaded: a fresh machine
            v.wait_for("ready.", timeout=60)
            v.type('load"readme",8\n')
            v.wait_for("ready.", timeout=60, after='"readme",8')
            v.type("run\n")
            v.wait_for("RUN/STOP: OUT" if stop else "hi", timeout=60, after="run")
            self.stop_out(v)
            v.type('?chr$(147)\nload"*",8,1\n')
            s = v.wait_for("ready.", timeout=60, after='"*",8,1')
            got = bytes(v.mem(0x0801, 0x0801 + len(stage) - 3))
            what = "the stage" if got == stage[2:] else "README" if got == typer[2:len(stage)] else "something else"
            print("load\"*\",8,1 after the typer:", what, file=sys.stderr)
            self.assertEqual(what, "the stage", s)
            v.type("run\n")
            v.wait_for("ready.", timeout=60, after="run")
            lo, hi = v.mem(0x0330, 0x0331)
            self.assertNotEqual(lo | hi << 8, ILOAD_ROM, "the stage did not install the hook")

    def test_del_load(self):
        """LOAD of a directory-art name (a DEL entry, its chain the directory's) through the hook answers as
        the ROM's LOAD does (the screen's last lines), and the hook stays in."""
        img, _ = reldisk.build(self.NAME, self.BUILD, hook=self.HOOK, prg=reldisk.hook_prg(), art=self.ART, file=self.FILE)
        path = os.path.join(ROOT, "build", "t_release.d64")
        with open(path, "wb") as f:
            f.write(img)
        with Vice(path) as v:
            v.wait_for("ready.", timeout=60, after="run")
            hook = v.mem(0x0330, 0x0331)
            got = []
            for vec in (None, bytes([ILOAD_ROM & 255, ILOAD_ROM >> 8])):
                if vec:
                    v._cmd("> 0330 %02x %02x" % tuple(vec))
                    v._cmd("x")
                v.type("?chr$(147)\n")
                v.type('load"in memory of",8\n')
                s = v.wait_for("ready.", timeout=120, after='"in memory of",8')
                got.append([ln.rstrip() for ln in s.split('"in memory of",8')[-1].splitlines() if ln.strip()])
                if not vec:
                    self.assertEqual(v.mem(0x0330, 0x0331), hook, "the hook was lost")
            print(got, file=sys.stderr)
            # a decline hands the call to the ROM's ILOAD, which prints SEARCHING FOR again (fast2.md, decline)
            hk = [ln for i, ln in enumerate(got[0]) if not (i and ln == got[0][i - 1] and ln.startswith("searching"))]
            self.assertEqual(hk, got[1], "the hook's answer differs from the ROM's")

    def test_scratch(self):
        """The DEL entries share the directory's first block (18/1) as their chain, so a scratch that freed it
        would free the live directory. They are locked: on the shipped directory, S0:MOUSE* scratches none,
        S0:* only the five files (the stage, the hook, the -ON build, README and its text), and the art is still
        listed after."""
        img, ents = reldisk.build(self.NAME, None, hook=self.HOOK, prg=reldisk.hook_prg(), readme=reldisk.typer_prg(),
                                  readme_text=b"HELLO\r", art=self.DIRART, file=self.FILE,
                                  on=(self.ON, reldisk.hook_prg(scron=True)))
        path = os.path.join(ROOT, "build", "t_release.d64")
        with open(path, "wb") as f:
            f.write(img)
        with Vice(path) as v:
            v.wait_for("ready.", timeout=60, after="run")
            v.type("new\n?chr$(147)\n")
            v.type('1 forn=1to2:readc$:open15,8,15,c$:input#15,a,b$,c:close15:print"s:"a;c:next\n')
            v.type('2 data"s0: mouse*","s0:*"\nrun\n')
            s = v.wait_for("s: ", timeout=120, after="run")
            deadline = time.time() + 60
            while "ready." not in s.split("run")[-1] and time.time() < deadline:   # both lines whole
                time.sleep(0.5)
                s = v.screen()
            print(s, file=sys.stderr)
            got = [ln.strip() for ln in s.split("run")[-1].splitlines() if ln.startswith("s:")]
            self.assertEqual(got, ["s: 1  0", "s: 1  5"], "scratched: none of the art, the five files")
            v.type('?chr$(147)\nload"$",8\n')
            v.wait_for("ready.", timeout=60, after='"$",8')
            v.type("list\n")
            s = v.wait_for("blocks free", timeout=30)
            for ln in self.DIRTEXT:
                self.assertIn(ln, s)
            self.assertIn("664 blocks free", s, "the BAM gave back every file block and kept the directory's")

    def test_validate(self):
        """The README tells a user to validate after a RUN/STOP in a SAVE: the stock DOS's V on the whole
        disk as shipped (the art is closed DEL entries with no blocks, three directory sectors) ends 00, and
        leaves the directory listing and the blocks-free count as they were (the count, not the BAM's bitmap),
        the header still on the screen under the listing."""
        subs = {"NAME": self.NAME, "BUILD": self.BUILD, "RATIO": "20", "LOAD": "8,174", "SAVE": "3,079", "ONFILE": self.ON}
        img, ents = reldisk.build(self.NAME, None, hook=self.HOOK, prg=reldisk.hook_prg(), readme=reldisk.typer_prg(),
                                  readme_text=reldisk.story(subs), art=self.DIRART, file=self.FILE,
                                  on=(self.ON, reldisk.hook_prg(scron=True)))
        path = os.path.join(ROOT, "build", "t_release.d64")
        with open(path, "wb") as f:
            f.write(img)
        with Vice(path) as v:
            v.wait_for("ready.", timeout=60, after="run")

            def listing():
                v.type("?chr$(147)\n")                             # a clear screen: one listing on it
                v.type('load"$",8\n')
                v.wait_for("ready.", timeout=60, after='"$",8')
                v.type("list\n")
                s = v.wait_for("blocks free", timeout=30)
                return [ln.rstrip() for ln in s.splitlines() if ln.strip()[:1].isdigit()]
            before = listing()
            v.type("new\n")
            v.wait_for("ready.", timeout=30, after="new")
            v.type('1 open15,8,15,"v":input#15,a,b$:close15:print"v:"a;b$\n')
            v.type("run\n")
            s = v.wait_for("v: ", timeout=180, after="run")    # V failing: a timeout with the screen
            print(s, file=sys.stderr)
            self.assertIn("v: 0 ok", s, "V did not end 00")
            after = listing()
            self.assertEqual(after, before, "V changed the directory or the blocks free")
            self.assertEqual(len(before), len(ents) + 2, "header, entries, blocks free")
            self.assertEqual(len(ents), 21)
            self.assertIn('"maiseyload', before[0], "the header scrolled off")
            for ln in self.DIRTEXT:
                self.assertTrue(any(ln in b for b in before), ln)

    def stop_out(self, v):
        """RUN/STOP out of the typer: held (VICE's Escape) until it clears the screen, let go (it waits for
        that, or BASIC would BREAK), then READY alone on a clear screen in the stock colours and font."""
        v.focus()
        v.xdown("Escape")
        try:
            deadline = time.time() + 60
            while any(v.screen_lines()):
                self.assertLess(time.time(), deadline, "no clear screen:\n" + v.screen())
                time.sleep(0.2)
        finally:
            v.xup("Escape")
        v.wait_for("ready.", timeout=60)
        s = v.screen()
        self.assertEqual([ln for ln in v.screen_lines() if ln], ["ready."], "READY alone after the typer:\n" + s)
        d018, d020, d021 = v.mem(0xd018, 0xd018)[0] & 0xfe, v.mem(0xd020, 0xd020)[0] & 15, v.mem(0xd021, 0xd021)[0] & 15
        self.assertEqual((d018, d020, d021, v.mem(0x0286, 0x0286)[0]), (0x14, 14, 6, 14), "the font and colours back")
        return s

    @staticmethod
    def poke_rst(v, L):
        v._cmd("bank ram")                                  # rst and nacc are under the KERNAL ROM
        v._cmd("> %04x ee" % L["rst"])
        v._cmd("bank cpu")
        v._cmd("x")

    @staticmethod
    def rst_nacc(v, L):
        v._cmd("bank ram")
        rst, = v.mem(L["rst"], L["rst"])
        nacc, = v.mem(L["nacc"], L["nacc"])
        v._cmd("bank cpu")
        v._cmd("x")
        return rst, nacc

    def run_disk(self, img, ents, reload, r, first=None, again=None, first_r=None, hand=False):
        """r: the build installed last (its prg is what reload names; its labels say whether the reload was
        fast: rst 0 and every block taken, not a quiet decline to the ROM's LOAD, which is byte-exact too).
        again: another file to LOAD through the hook after it (fast and the file's bytes).
        first_r: the build the stage installed (the RES hook): first's LOAD through it is checked the same
        way, its bytes before its RUN. hand: LOAD"*",8,1 and RUN typed, not VICE's autostart."""
        prg, L = r["prg"], r["labels"]
        nblk = [n for _, n, name in ents if name == reload.encode("latin-1")]
        self.assertEqual(len(nblk), 1, "%r not on the disk" % reload)
        reload = reload.lower()
        path = os.path.join(ROOT, "build", "t_release.d64")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(img)
        with Vice(path, boot_device=None if hand else 8) as v:  # autostart: LOAD"*",8,1 and RUN
            if hand:
                v.wait_for("ready.", timeout=60)
                v.type('load"*",8,1\n')
                v.wait_for("ready.", timeout=60, after='"*",8,1')
                v.type("run\n")
            v.wait_for("ready.", timeout=60, after="run")
            if first:                                           # then the one asked for, by hand
                if first_r:
                    self.poke_rst(v, first_r["labels"])
                v.type('load"%s",8,1\n' % first)
                v.wait_for("ready.", timeout=60, after='"%s",8,1' % first)
                if first_r:
                    rst, nacc = self.rst_nacc(v, first_r["labels"])
                    n1 = [n for _, n, name in ents if name == first.upper().encode("latin-1")][0]
                    print("%s through the stage's hook: rst %d, nacc %d of %d blocks" % (first, rst, nacc, n1), file=sys.stderr)
                    self.assertEqual(bytes(v.mem(0x0801, 0x0801 + len(prg) - 3)), prg[2:], "%s: the bytes" % first)
                    self.assertEqual((rst, nacc), (0, n1), "%s: not fast through the stage's hook" % first)
                v.type("run\n")
                v.wait_for("ready.", timeout=60, after="run")
            lo, hi = v.mem(0x0330, 0x0331)
            self.assertNotEqual(lo | hi << 8, ILOAD_ROM, "the installer did not take ILOAD")
            v.type('load"$",8\n')                                  # keybuf text: lower case is unshifted PETSCII
            v.wait_for("ready.", timeout=60, after="load")
            v.type("list\n")
            s = v.wait_for("blocks free", timeout=30).upper()     # screen_to_text gives lower case
            print(s, file=sys.stderr)
            self.assertIn('0 "%s" TC 2A' % self.NAME.ljust(16), s)
            for t, n, name in ents:
                line = '%-5d"%s"' % (n, name.decode("latin-1"))
                self.assertTrue(any(ln.startswith(line) and ln.rstrip().endswith(reldisk.TYPES[t])
                                    for ln in s.splitlines()), "%r not listed as %s" % (line, reldisk.TYPES[t]))
            v._cmd("bank ram")                                  # rst and nacc are under the KERNAL ROM
            v._cmd("> %04x ee" % L["rst"])
            v._cmd("bank cpu")
            v._cmd("x")
            v.type('load"%s",8\n' % reload)                                # through the hook now
            v.wait_for("ready.", timeout=60, after='"%s",8' % reload)
            v._cmd("bank ram")
            rst, = v.mem(L["rst"], L["rst"])
            nacc, = v.mem(L["nacc"], L["nacc"])
            v._cmd("bank cpu")
            v._cmd("x")
            print("reload: rst %d, nacc %d of %d blocks" % (rst, nacc, nblk[0]), file=sys.stderr)
            self.assertEqual(rst, 0, "the reload declined to the ROM's LOAD (reason %d)" % rst)
            self.assertEqual(nacc, nblk[0], "the walk did not take every block")
            got = bytes(v.mem(0x0801, 0x0801 + len(prg) - 3))
            self.assertEqual(got, prg[2:], "the reload through the hook differs from the file")
            lo, hi = v.mem(0x0330, 0x0331)
            self.assertNotEqual(lo | hi << 8, ILOAD_ROM, "the hook was lost on reload")
            if again:
                n2 = [n for _, n, name in ents if name == again.encode("latin-1")][0]
                data = d64lay.chain_of(bytearray(img), again.encode("latin-1"))[1]
                v._cmd("bank ram")
                v._cmd("> %04x ee" % L["rst"])
                v._cmd("bank cpu")
                v._cmd("x")
                v.type('load"%s",8\n' % again.lower())
                v.wait_for("ready.", timeout=60, after='"%s",8' % again.lower())
                v._cmd("bank ram")
                rst, = v.mem(L["rst"], L["rst"])
                nacc, = v.mem(L["nacc"], L["nacc"])
                v._cmd("bank cpu")
                v._cmd("x")
                print("reload %s: rst %d, nacc %d of %d blocks" % (again, rst, nacc, n2), file=sys.stderr)
                self.assertEqual(bytes(v.mem(0x0801, 0x0801 + len(data) - 3)), data[2:], "%s: the bytes" % again)
                self.assertEqual((rst, nacc), (0, n2), "%s: not fast through the hook" % again)


if __name__ == "__main__":
    unittest.main()
