"""VICE run of the release disk (tools/reldisk.py) as a user meets it: autostart the first file (the hook's
installer), LIST the directory, then LOAD the first file again through the installed hook.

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

ILOAD_ROM = 0xF4A5


class Release(unittest.TestCase):
    NAME, FILE, ON, BUILD = "ZOOMIES", "ZOOMIES/TCM", "ZOOMIES-ON/TCM", "BUILD TEST"
    ART = ["================", "IN MEMORY OF", " MOUSE", "================"]

    def test_autostart_list_and_reload(self):
        prg = reldisk.hook_prg()
        img, ents = reldisk.build(self.NAME, self.BUILD, prg, readme_text=b"HELLO\r", art=self.ART, file=self.FILE,
                                  on=(self.ON, reldisk.hook_prg(scron=True)))
        self.run_disk(img, ents, self.FILE.lower(), prg)

    def test_screen_on(self):
        """The screen-on build as a user picks it: LOAD"ZOOMIES-ON/TCM",8,1 by hand (it is second), RUN, then
        the same LOAD again through it."""
        on = reldisk.hook_prg(scron=True)
        img, ents = reldisk.build(self.NAME, self.BUILD, reldisk.hook_prg(), file=self.FILE, on=(self.ON, on))
        self.run_disk(img, ents, self.ON.lower(), on, first=self.ON.lower())

    def test_readme(self):
        """LOAD"README",8 and RUN with the hook installed: the typer types README TEXT a page at a time, a key
        turns the page, and it ends at READY with the hook still in."""
        subs = {"NAME": self.NAME, "BUILD": self.BUILD, "LOAD": "8,174", "SAVE": "3,079", "ONFILE": self.ON}
        text = reldisk.story(subs).decode("ascii").lower().split("\r")
        img, _ = reldisk.build(self.NAME, self.BUILD, reldisk.hook_prg(), readme=reldisk.typer_prg(),
                               readme_text=reldisk.story(subs), file=self.FILE)
        path = os.path.join(ROOT, "build", "t_release.d64")
        with open(path, "wb") as f:
            f.write(img)
        with Vice(path) as v:
            v.wait_for("ready.", timeout=60, after="run")
            v.type('load"readme",8\n')
            v.wait_for("ready.", timeout=60, after='"readme",8')
            v.type("run\n")
            s = v.wait_for("run/stop: out", timeout=60)          # the first page: the screen was cleared
            pages, seen = 1, []
            while True:
                seen += [ln.rstrip() for ln in s.splitlines()]
                if "any key: more" not in s:
                    break
                self.assertLess(pages, 20, "the typer does not end")
                v.type(" ")
                deadline, old = time.time() + 60, s
                while True:                                          # another page with its prompt, or READY at the end
                    s = v.screen()                                   # (warp can type a page between two polls)
                    if s != old and ("any key: more" in s or "ready." in s):
                        break
                    self.assertLess(time.time(), deadline, "no page and no READY:\n" + s)
                    time.sleep(0.5)
                pages += 1
            print("pages", pages, file=sys.stderr)
            for ln in (text[0], text[1], "loader by krill.", "beat, and to everyone who ever waited", "for a 1541."):
                self.assertIn(ln, seen, "%r not typed" % ln)
            lo, hi = v.mem(0x0330, 0x0331)
            self.assertNotEqual(lo | hi << 8, ILOAD_ROM, "the hook was lost")

    def run_disk(self, img, ents, reload, prg, first=None):
        path = os.path.join(ROOT, "build", "t_release.d64")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(img)
        with Vice(path) as v:                                   # autostart: LOAD"*",8,1 and RUN
            v.wait_for("ready.", timeout=60, after="run")
            if first:                                           # then the one asked for, by hand
                v.type('load"%s",8,1\n' % first)
                v.wait_for("ready.", timeout=60, after='"%s",8,1' % first)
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
            v.type('load"%s",8\n' % reload)                                # through the hook now
            v.wait_for("ready.", timeout=60, after='"%s",8' % reload)
            got = bytes(v.mem(0x0801, 0x0801 + len(prg) - 3))
            self.assertEqual(got, prg[2:], "the reload through the hook differs from the file")
            lo, hi = v.mem(0x0330, 0x0331)
            self.assertNotEqual(lo | hi << 8, ILOAD_ROM, "the hook was lost on reload")


if __name__ == "__main__":
    unittest.main()
