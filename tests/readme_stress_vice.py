"""The README typer read to the end many times, to catch a hang (owner, 2026-12-16: one hang partway down
a page, no repro). Each round boots the mock disk, installs the hook or not, LOADs README and turns pages to
READY; a page that does not move in 30 s is a hang, reported with the screen and the CPU registers.

    BREADBIN_README_ROUNDS=10 tools/ci/run.sh test-only T="tests.readme_stress_vice"
"""
import os
import sys
import time
import unittest

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, os.path.join(ROOT, "tools"))
from vicetest import Vice  # noqa: E402
import reldisk  # noqa: E402

ROUNDS = int(os.environ.get("BREADBIN_README_ROUNDS", "5"))
SUBS = {"NAME": "MAISEYLOAD", "BUILD": "BUILD TEST", "RATIO": "20", "LOAD": "8,174", "SAVE": "3,079",
        "ONFILE": "MANXLOAD/TCM"}
LAST = [ln.rstrip() for ln in reldisk.ascii_of(reldisk.story(SUBS)).lower().split("\r") if ln.strip()][-1]


class ReadmeStress(unittest.TestCase):
    def rounds(self, hook, warp):
        img, _ = reldisk.build("MAISEYLOAD", "BUILD TEST", reldisk.hook_prg(), readme=reldisk.typer_prg(),
                               readme_text=reldisk.story(SUBS), file="MAISEYLOAD/TCM")
        path = os.path.join(ROOT, "build", "t_stress.d64")
        with open(path, "wb") as f:
            f.write(img)
        hangs = []
        for n in range(ROUNDS):
            with Vice(path, warp=warp, boot_device=8 if hook else None) as v:
                if hook:
                    v.wait_for("ready.", timeout=60, after="run")
                else:
                    v.wait_for("ready.", timeout=60)
                v.type('load"readme",8\n')
                v.wait_for("ready.", timeout=120, after='"readme",8')
                v.type("run\n")
                old, still, pages = "", time.time(), 0
                while True:
                    s = v.screen()
                    if s != old:
                        old, still = s, time.time()
                    if LAST in s.lower() and "ANY KEY" not in s:
                        v.focus()                           # the last page: RUN/STOP until the clear, then let go
                        v.xdown("Escape")
                        try:
                            while any(v.screen_lines()) and time.time() - still < 30:
                                time.sleep(0.2)
                        finally:
                            v.xup("Escape")
                        v.wait_for("ready.", timeout=60)
                        break
                    if "ANY KEY: MORE" in s:
                        pages += 1
                        v.type(" ")
                        time.sleep(1)
                        continue
                    if time.time() - still > 30:
                        regs = v._cmd("r")
                        hangs.append((n, pages, s, regs))
                        print("HANG round %d page %d\n%s\n%s" % (n, pages, s, regs), file=sys.stderr)
                        break
                    time.sleep(0.3)
                print("round %d: %d pages" % (n, pages), file=sys.stderr)
        self.assertEqual(hangs, [])

    def test_hook_warp(self):
        self.rounds(True, True)

    def test_rom_warp(self):
        self.rounds(False, True)

    def test_hook_real(self):
        self.rounds(True, False)
