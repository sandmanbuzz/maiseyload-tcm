"""Lab tests for the format utility (docs/design/fast-format.md). Not in the regression suite:
tools/ci/run.sh test-only T="experiments.fmt.test_fmt.E1" """
import os
import sys
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import dlab  # noqa: E402
import g64  # noqa: E402

def order(t, n):
    """Physical sector order from sector 0: track 18 is interleaved 2 (0 10 1 11 ...), so the loader gets 18/1
    right after 18/0."""
    return [i // 2 + (i & 1) * 10 for i in range(n)] if t == 18 else list(range(n))


def phys(sm):
    """The headers in ring order, rotated to start at sector 0."""
    p = sm["phys"]
    return p[p.index(0):] + p[:p.index(0)] if 0 in p else p


def check_tracks(im, skip=()):
    """Every track of a G64 decodes clean: all sectors, my ids, checksums, no junk. -> list of complaints."""
    tr = g64.read_g64(im)
    bad = []
    for t in range(1, 36):
        if t in skip:
            continue
        sm = g64.summarize(tr[t], t)
        n = {1: 21, 18: 19, 25: 18, 31: 17}[max(k for k in (1, 18, 25, 31) if k <= t)]
        if (phys(sm), sm["data"], sm["junk"]) != (order(t, n), n, 0) or not (sm["hdr_ok"] and sm["data_ok"]):
            bad.append("track %d: %s" % (t, {k: sm[k] for k in ("sectors", "data", "junk", "hdr_ok", "data_ok")}))
            print("E: track %d recs: %s" % (t, [(r["kind"][0], r.get("sector"), r["pos"], r["sync_bits"]) for r in sm["recs"]][14:]),
                  file=sys.stderr)
    return bad


class E1(unittest.TestCase):
    """Job $E0 on buffer 0: does the DOS seek, start the motor and call our code, and what does it return?"""
    def test_job_e0(self):
        img = dlab.blank_image("e1")
        L = dlab.DLab(img)
        try:
            code = bytes.fromhex("a522 8d8003 ad001c 8d8103 a9aa 8d8203 a901 4c69f9".replace(" ", ""))
            L.poke(0x0300, code)
            L.poke(0x0380, bytes(4))
            rb = L.job(0xC0, 1, 0)                 # bump: the DOS's own start of a format ($22 = 1)
            self.assertEqual(rb, 1)
            for t in (17, 35, 1, 18):
                L.poke(0x0380, bytes(4))
                r = L.job(0xE0, t, 0)
                res = L.peek(0x0380, 0x0383)
                print("E1: track %d: job status $%02x, $22=%d via1pb=$%02x marker=$%02x" % (t, r, res[0], res[1], res[2]),
                      file=sys.stderr)
                self.assertEqual(res[2], 0xAA)
                self.assertEqual(r, 1)
                self.assertEqual(res[0], t)
        finally:
            L.close()


CODE = os.path.join(dlab.BUILD, "fmt1541.bin")


class E2(unittest.TestCase):
    """The track formatter on a G64 that holds a stale, differently-IDed disk: decode the raw tracks."""
    TRACKS = (1, 17, 18, 24, 25, 30, 31, 35)

    def test_tracks(self):
        import subprocess
        import g64
        subprocess.run(["make", "-s", "-C", os.path.dirname(os.path.abspath(__file__)), "-f", "Makefile.fmt"], check=True)
        img = dlab.blank_image("e2", kind="g64", name="stale", ident="zz")
        L = dlab.DLab(img)
        res = {}
        try:
            L.poke(0x0300, open(CODE, "rb").read())
            L.poke(0x06E0, b"XY")                   # ID1, ID2
            self.assertEqual(L.job(0xC0, 1, 0), 1)
            for t in self.TRACKS:
                r = L.job(0xE0, t, 0, secs=2.0)
                res[t] = r
                print("E2: track %d job status $%02x" % (t, r), file=sys.stderr)
        finally:
            L.close()
        tr = g64.read_g64(img)
        for t in self.TRACKS:
            self.assertEqual(res[t], 1, "track %d" % t)
            s = g64.summarize(tr[t], t)
            n = {1: 21, 18: 19, 25: 18, 31: 17}[max(k for k in (1, 18, 25, 31) if k <= t)]
            print("E2: track %d: %d bytes, %d hdr %d data %d junk" % (t, s["bytes"], s["hdrs"], s["data"], s["junk"]), file=sys.stderr)
            self.assertEqual(phys(s), order(t, n), "track %d sectors" % t)
            self.assertEqual((s["data"], s["junk"]), (n, 0))
            self.assertTrue(s["hdr_ok"] and s["data_ok"])
            for r in s["recs"]:
                if r["kind"] == "hdr":
                    self.assertEqual((r["track"], r["id1"], r["id2"]), (t, 0x58, 0x59))
                else:
                    self.assertEqual(r["data"], bytes([0x4B]) + bytes([1]) * 255)


class E3(unittest.TestCase):
    """All 35 tracks by jobs, then the DOS's quick N0:name for BAM and directory, then read with c1541."""
    def test_full(self):
        import subprocess
        subprocess.run(["make", "-s", "-C", os.path.dirname(os.path.abspath(__file__)), "-f", "Makefile.fmt"], check=True)
        img = dlab.blank_image("e3", kind="g64", name="stale", ident="zz")
        L = dlab.DLab(img)
        try:
            with open(CODE, "rb") as f:
                L.poke(0x0300, f.read())
            L.poke(0x06E0, b"XY")
            self.assertEqual(L.job(0xC0, 1, 0), 1)
            for t in range(1, 36):
                self.assertEqual(L.job(0xE0, t, 0, secs=2.0), 1, "track %d" % t)
        finally:
            L.close()
        print("E3: tracks only, bad: %s" % check_tracks(img), file=sys.stderr)
        import shutil
        import subprocess
        from vicetest import Vice

        def dos(im, cmd):
            v = Vice(im, warp=True, boot_device=None)
            try:
                v.wait_for("ready.", timeout=60)
                v.type('new\n')
                time.sleep(1)
                v.type('10 open15,8,15:input#15,a,b$:?"E"+"R0 ";a;b$\n')
                v.type('20 %s:input#15,a,b$:?"E"+"RR=";a;b$:close15\n' % cmd)
                v.type('run\n')
                v.wait_for("ERR=", timeout=400)
                print("E3: %s: %s" % (cmd, [l for l in v.screen_lines() if l.strip()][-4:]), file=sys.stderr)
            finally:
                v.close()
            out = subprocess.run(["c1541", "-attach", im, "-list"], capture_output=True, text=True).stdout
            print("E3 list:\n%s" % out, file=sys.stderr)
            return "664 blocks free" in out
        res = {}
        base = os.path.join(dlab.BUILD, "fmt_e3base.g64")
        shutil.copy(img, base)
        im = os.path.join(dlab.BUILD, "fmt_e3a.g64")
        shutil.copy(img, im)
        res["quick"] = dos(im, 'print#15,"n0:hello"')
        im = os.path.join(dlab.BUILD, "fmt_e3c.g64")
        shutil.copy(img, im)
        res["full"] = dos(im, 'print#15,"n0:hello,xy"')
        res["quick2"] = dos(im, 'print#15,"n0:again"')
        # the DOS's quick N0: refuses a disk without a DOS-version-A BAM (error 73, 6828b8c), so fmtprg writes a stub
        self.assertEqual(res, {"quick": False, "full": True, "quick2": True})


class E4(unittest.TestCase):
    """The host PRG end to end: LOAD"FORMAT",8 : RUN on a stock KERNAL, answer the prompts, read the result with c1541."""
    WARP = True
    EXTRA = ()

    def test_prg(self):
        import subprocess
        from vicetest import Vice
        here = os.path.dirname(os.path.abspath(__file__))
        subprocess.run(["make", "-s", "-C", here, "-f", "Makefile.fmt", "../../build/fmtprg.prg"], check=True)
        prg = os.path.join(dlab.BUILD, "fmtprg.prg")
        print("E4: PRG %d bytes" % os.path.getsize(prg), file=sys.stderr)
        im = os.path.join(dlab.BUILD, "fmt_e4.g64")
        if os.path.exists(im):
            os.unlink(im)
        subprocess.run(["c1541", "-format", "stale,zz", "g64", im, "-write", prg, "format"], check=True,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        v = Vice(im, warp=self.WARP, boot_device=None, extra=self.EXTRA)
        try:
            v.wait_for("ready.", timeout=60)
            v.type('load"format",8\n')
            v.wait_for("ready.", timeout=60)
            v.type('run\n')
            v.wait_for("device", timeout=30)
            v.type('\n')
            v.wait_for("name?", timeout=30)
            v.type('hello\n')
            v.wait_for("id (", timeout=30)
            v.type('xy\n')
            v.wait_for("(y/n)", timeout=30)
            t1 = time.time()
            v.type('y')
            v.wait_for("track 35", timeout=900)
            t2 = time.time()
            v.wait_for("done", timeout=900)
            print("E4: tracks %.1f s, BAM+dir %.1f s" % (t2 - t1, time.time() - t2), file=sys.stderr)
            print("E4: format %.1f s wall (warp)" % (time.time() - t1), file=sys.stderr)
            print("E4: screen: %s" % [l for l in v.screen_lines() if l.strip()], file=sys.stderr)
        finally:
            v.close()
        out = subprocess.run(["c1541", "-attach", im, "-list"], capture_output=True, text=True).stdout
        print("E4 list:\n%s" % out, file=sys.stderr)
        bad = check_tracks(im)
        print("E4: bad tracks: %s" % bad, file=sys.stderr)
        self.assertEqual(bad, [])
        self.assertIn('"hello', out)
        self.assertIn("664 blocks free", out)
        if os.path.isdir("/out"):           # run.sh with BREADBIN_CI_OUT: the formatted disk, for tools/dtb.py --blank
            import shutil
            shutil.copy(im, "/out/fmt_%s.g64" % type(self).__name__.lower())


class E4S(E4):
    """E4 with the drive at 297 rpm: the phase is disk time, so it should not move (fmt/skew)."""
    EXTRA = ("-drive8rpm", "29700")


class E4F(E4):
    """E4 with the drive at 303 rpm."""
    EXTRA = ("-drive8rpm", "30300")


class E5(E4):
    """The same at real speed: the wall time of the format is the drive's own (it is in the test output)."""
    WARP = False


class E6(unittest.TestCase):
    """Baseline at real speed: the DOS's own full N0:name,id (stock 1541 ROM, VICE true drive), wall time."""
    def test_dos_format(self):
        import subprocess
        from vicetest import Vice
        im = dlab.blank_image("e6", kind="g64", name="stale", ident="zz")
        v = Vice(im, warp=False, boot_device=None)
        try:
            v.wait_for("ready.", timeout=60)
            v.type('10 open15,8,15:print#15,"n0:hello,xy":input#15,a,b$:?"E"+"RR=";a;b$\n')
            v.type('run\n')
            t0 = time.time()
            v.wait_for("ERR=", timeout=600)
            print("E6: DOS N0:hello,xy %.1f s" % (time.time() - t0), file=sys.stderr)
        finally:
            v.close()


class E7(unittest.TestCase):
    """Drive-only time of the job per track at real speed (no host serial traffic): where do the 1.26 s per track go?"""
    def test_job_time(self):
        import subprocess
        subprocess.run(["make", "-s", "-C", os.path.dirname(os.path.abspath(__file__)), "-f", "Makefile.fmt"], check=True)
        img = dlab.blank_image("e7", kind="g64", name="stale", ident="zz")
        L = dlab.DLab(img, warp=False)
        try:
            with open(CODE, "rb") as f:
                L.poke(0x0300, f.read())
            L.poke(0x06E0, b"XY")
            self.assertEqual(L.job(0xC0, 1, 0), 1)
            ts = []
            for t in (1, 2, 3, 4, 5, 10, 17, 18, 19, 25, 31, 35):
                L.poke(6, bytes((t, 0)))
                L.poke(0, bytes((0xE0,)))
                n = 0
                while L.peek(0, 0)[0] >= 0x80 and n < 200:
                    L.go(0.1)
                    n += 1
                self.assertEqual(L.peek(0, 0)[0], 1, "track %d" % t)
                ts.append((t, n * 0.1))
            print("E7: job seconds per track: %s" % ts, file=sys.stderr)
        finally:
            L.close()


class E8(unittest.TestCase):
    """A write-protected disk: the PRG says so on the first track, writes nothing, and ends at READY."""
    def test_write_protected(self):
        import subprocess
        from vicetest import Vice
        here = os.path.dirname(os.path.abspath(__file__))
        subprocess.run(["make", "-s", "-C", here, "-f", "Makefile.fmt", "../../build/fmtprg.prg"], check=True)
        im = os.path.join(dlab.BUILD, "fmt_e8.g64")
        if os.path.exists(im):
            os.unlink(im)
        subprocess.run(["c1541", "-format", "stale,zz", "g64", im, "-write", os.path.join(dlab.BUILD, "fmtprg.prg"), "format"],
                       check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        before = open(im, "rb").read()
        os.chmod(im, 0o444)
        v = Vice(im, warp=True, boot_device=None, extra=["-attach8ro"])
        try:
            v.wait_for("ready.", timeout=60)
            v.type('load"format",8\n')
            v.wait_for("ready.", timeout=60)
            v.type('run\n')
            for want, text in (("device", "\n"), ("name?", "hello\n"), ("id (", "xy\n"), ("(y/n)", "y")):
                v.wait_for(want, timeout=30)
                v.type(text)
            v.wait_for("write protected", timeout=120)
            v.wait_for("ready.", timeout=30, after="write protected")
            print("E8: screen: %s" % [l for l in v.screen_lines() if l.strip()], file=sys.stderr)
        finally:
            v.close()
        self.assertEqual(open(im, "rb").read(), before)


class E9(unittest.TestCase):
    """Negative control: a drive code that writes one byte wrong. The verify must say 6 and the PRG must not say DONE."""
    def test_verify_fails(self):
        import subprocess
        from vicetest import Vice
        here = os.path.dirname(os.path.abspath(__file__))
        b = dlab.BUILD
        subprocess.run(["make", "-s", "-C", here, "-f", "Makefile.fmt", "../../build/fmt1541.bin"], check=True)
        subprocess.run(["ca65", "-DFAULT", os.path.join(here, "fmt1541.s"), "-o", os.path.join(b, "fmt1541f.o")], check=True)
        subprocess.run(["ld65", "-C", os.path.join(here, "fmt1541.cfg"), os.path.join(b, "fmt1541f.o"), "-o", os.path.join(b, "fmt1541f.bin")], check=True)
        subprocess.run(["make", "-s", "-C", here, "-f", "Makefile.fmt", "../../build/fmt1581v.bin"], check=True)
        subprocess.run(["ca65", "-DFAULT", os.path.join(here, "fmtprg.s"), "-o", os.path.join(b, "fmtprgf.o")], check=True, cwd=here)
        subprocess.run(["ld65", "-C", os.path.join(here, "fmtprg.cfg"), os.path.join(b, "fmtprgf.o"), "-o", os.path.join(b, "fmtprgf.prg")], check=True)
        im = os.path.join(b, "fmt_e9.g64")
        if os.path.exists(im):
            os.unlink(im)
        subprocess.run(["c1541", "-format", "stale,zz", "g64", im, "-write", os.path.join(b, "fmtprgf.prg"), "format"],
                       check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        v = Vice(im, warp=True, boot_device=None)
        try:
            v.wait_for("ready.", timeout=60)
            v.type('load"format",8\n')
            v.wait_for("ready.", timeout=60)
            v.type('run\n')
            for want, text in (("device", "\n"), ("name?", "hello\n"), ("id (", "xy\n"), ("(y/n)", "y")):
                v.wait_for(want, timeout=30)
                v.type(text)
            v.wait_for("on track", timeout=120)
            scr = [l for l in v.screen_lines() if l.strip()]
            print("E9: screen: %s" % scr, file=sys.stderr)
            self.assertFalse(any("done" in l for l in scr))
            self.assertTrue(any("error" in l and " 6 " in l for l in scr), scr)
        finally:
            v.close()


if __name__ == "__main__":
    unittest.main()


sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "tools", "hw"))
from rpmhw import gcr_header, rpm_of  # noqa: E402


class R1(unittest.TestCase):
    """rpm1541 (job $E0): the spindle speed from one header to the same header 4 revolutions on, against
    VICE's set speed. tools/ci/run.sh test-only T="experiments.fmt.test_fmt.R1" """
    def measure(self, extra, tracks=(1, 18, 35)):
        import subprocess
        subprocess.run(["make", "-s", "-C", os.path.dirname(os.path.abspath(__file__)), "-f", "Makefile.fmt",
                        "../../build/rpm1541.bin"], check=True)
        code = open(os.path.join(dlab.BUILD, "rpm1541.bin"), "rb").read()
        L = dlab.DLab(dlab.blank_image("r1", kind="g64"), extra=extra)
        out = {}
        try:
            L.poke(0x0300, code)
            for t in tracks:
                L.poke(0x0480, bytes(12))
                L.job(0xB0, t, 0)                 # SEEK: the head to track t first
                r = L.job(0xE0, t, 0)
                res = L.peek(0x0480, 0x048b)
                cyc = res[1] | res[2] << 8 | res[3] << 16
                out[t] = (r, res[0], res[4], rpm_of(cyc)[0])
                print("R1 %s: track %d: job $%02x status %d revs %d headers %d dos-track %d header %s cycles %d rpm %.2f" % (
                    extra, t, r, res[0], res[4], res[5], res[6], gcr_header(res[8:12]), cyc, out[t][3]), file=sys.stderr)
        finally:
            L.close()
        return out

    def test_rpm(self):
        for extra, want in (((), 300.0), (("-drive8rpm", "29000"), 290.0), (("-drive8rpm", "31000"), 310.0)):
            for t, (r, st, revs, rpm) in self.measure(extra).items():
                self.assertEqual((r, st, revs), (1, 1, 4), (extra, t))
                self.assertAlmostEqual(rpm, want, delta=0.5, msg=(extra, t))


class E10(unittest.TestCase):
    """The prompts take only printable keys, DEL and RETURN: HOME, CLR, the cursor keys and a quote cannot move or
    corrupt the input line (owner, 2026-12-16: HOME left the user unsure where to type)."""
    def test_prompt_keys(self):
        import subprocess
        from vicetest import Vice
        here = os.path.dirname(os.path.abspath(__file__))
        subprocess.run(["make", "-s", "-C", here, "-f", "Makefile.fmt", "../../build/fmtprg.prg"], check=True)
        im = os.path.join(dlab.BUILD, "fmt_e10.g64")
        if os.path.exists(im):
            os.unlink(im)
        subprocess.run(["c1541", "-format", "stale,zz", "g64", im, "-write", os.path.join(dlab.BUILD, "fmtprg.prg"), "format"],
                       check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        before = open(im, "rb").read()
        v = Vice(im, warp=True, boot_device=None)
        try:
            v.wait_for("ready.", timeout=60)
            v.type('load"format",8\n')
            v.wait_for("ready.", timeout=60)
            v.type('run\n')
            v.wait_for("device", timeout=30)
            v.type("\n")
            v.wait_for("name?", timeout=30)
            v._cmd("keybuf \\x13\\x91\\x93hel\\x22")   # HOME, cursor up, CLR, then a quote among the letters
            v._cmd("x", wait=0.25)
            v._cmd("keybuf lox\\x14\\x0d")              # a stray x, DEL, RETURN
            v._cmd("x", wait=0.25)
            v.wait_for("id (", timeout=30)
            v.type("ab\n")
            v.wait_for("(y/n)", timeout=30)
            v.type("n")
            v.wait_for("ready.", timeout=30, after="(y/n)")
            lines = [l for l in v.screen_lines() if l.strip()]
            print("E10: screen: %s" % lines, file=sys.stderr)
        finally:
            v.close()
        self.assertIn("name? hello", [l.strip() for l in lines])
        self.assertIn("id (blank: quick)? ab", [l.strip() for l in lines])
        self.assertEqual(lines[0].strip(), "fast format")
        self.assertEqual(open(im, "rb").read(), before)
