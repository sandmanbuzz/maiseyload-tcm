"""VICE run of the release disk (tools/reldisk.py) as a user meets it: autostart the first file (the hook's
installer), LIST the directory, then LOAD the first file again through the installed hook.

    tools/ci/run.sh test-only T="tests.test_release_vice"
"""
import os
import sys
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
