"""Lab tests for the 1581 half of the format utility (docs/design/fast-format.md). Not in the regression suite:
tools/ci/run.sh test-only T="experiments.fmt.test_fmt81.F1"   (needs the 1581 ROM in VICE's DRIVES directory)"""
import os
import re
import subprocess
import sys
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import dlab  # noqa: E402


def blank_d81(tag, name="lab", ident="aa"):
    path = os.path.join(dlab.BUILD, "fmt81_%s.d81" % tag)
    if os.path.exists(path):
        os.unlink(path)
    subprocess.run(["c1541", "-format", "%s,%s" % (name, ident), "d81", path], check=True,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return path


class F1(unittest.TestCase):
    """What the 1581 DOS passes to its write-track routine: stop at $C3D6 during N0 and dump zero page."""
    def test_dos_n0_params(self):
        img = blank_d81("f1")
        L = dlab.DLab(img, extra=["-drive8type", "1581"])
        try:
            L.v._cmd("break c3d6")
            L.v._cmd("x")
            L.v.type('print#15,"n0:lab,aa"\n')
            time.sleep(8)
            L.v.sock.sendall(b"\n")
            L.v._running = True
            out = L.v._cmd("r")
            print("F1: regs", out.strip().splitlines()[-3:], file=sys.stderr)
            zp = L.peek(0, 0xff)
            print("F1: zp", zp.hex(), file=sys.stderr)
            print("F1: 1d7", L.peek(0x1d7, 0x1f9).hex(), file=sys.stderr)
            print("F1: buf0c00", L.peek(0xc00, 0xc1f).hex(), file=sys.stderr)
            print("F1: cia4000", L.peek(0x4000, 0x400f).hex(), file=sys.stderr)
        finally:
            L.close()


def stopwatch(L):
    """Main-CPU cycle counter (emulated), via the monitor's register line."""
    time.sleep(0.5)
    L.v.sock.sendall(b"\n")
    L.v._running = True
    out = L.v._cmd("r")
    m = re.search(r"\.;[0-9a-f]{4}.*\s(\d+)\s*$", out, re.M)
    if not m:
        out = L.v._cmd("r")
        m = re.search(r"\.;[0-9a-f]{4}.*\s(\d+)\s*$", out, re.M)
    if not m:
        raise RuntimeError("no stopwatch in %r" % out)
    return int(m.group(1))


class F2(unittest.TestCase):
    """The DOS's N0 on a pre-filled D81: emulated time, and what its data sectors hold after it."""
    def test_dos_n0_image(self):
        img = blank_d81("f2")
        with open(img, "r+b") as f:      # stale pattern everywhere
            f.write(bytes([0x5a]) * 819200)
        L = dlab.DLab(img, extra=["-drive8type", "1581"])
        try:
            L.v._cmd("x")
            t0 = stopwatch(L)
            L.v._cmd("x")
            L.v.type('print#15,"n0:lab,aa":input#15,a,b$:poke828,a+1\n')
            for _ in range(120):
                time.sleep(1)
                t1 = stopwatch(L)
                got = L.v._cmd("m c:033c c:033c")
                L.v._cmd("x")
                if re.search(r">C:033c\s+([0-9a-f]{2})", got) and not re.search(r">C:033c\s+00", got):
                    break
            print("F2: N0 took %.1f emulated s (%s)" % ((t1 - t0) / 1022730, got.strip().splitlines()[0]), file=sys.stderr)
        finally:
            L.close()
        d = open(img, "rb").read()
        stale = [(i // 256 // 40 + 1, i // 256 % 40) for i in range(0, len(d), 256) if d[i] == 0x5a]
        print("F2: sectors still stale:", stale[:20], len(stale), file=sys.stderr)
        for t, s_ in ((40, 0), (40, 1), (40, 2), (40, 3)):
            o = ((t - 1) * 40 + s_) * 256
            print("F2: T%d/%d %s" % (t, s_, d[o:o + 16].hex()), file=sys.stderr)


def sec_off(t, s):
    return ((t - 1) * 40 + s) * 256


class F3(unittest.TestCase):
    """Quick N0:name (no id) on a D81 whose track 40 sector 0 is a stub: which stubs does the DOS accept, and what
    does it leave in sectors 0-3 (the reference for the PRG's own BAM and directory)?"""
    def run_n(self, tag, stub, cmd='n0:newname'):
        img = blank_d81(tag)
        with open(img, "r+b") as f:
            f.write(bytes([0x5a]) * 819200)
            f.seek(sec_off(40, 0))
            f.write(stub)
        L = dlab.DLab(img, extra=["-drive8type", "1581"])
        try:
            L.v._cmd("x")
            L.v.type('print#15,"%s":input#15,a,b$:poke828,a+1\n' % cmd)
            for _ in range(60):
                time.sleep(1)
                got = L.v._cmd("m c:033c c:033c")
                L.v._cmd("x")
                if not re.search(r">C:033c\s+00", got):
                    break
            print("F3 %s: poke=%s" % (tag, got.strip().splitlines()[0]), file=sys.stderr)
        finally:
            L.close()
        d = open(img, "rb").read()
        for s_ in range(4):
            print("F3 %s: T40/%d %s" % (tag, s_, d[sec_off(40, s_):sec_off(40, s_) + 40].hex()), file=sys.stderr)
        return d

    def test_stubs(self):
        self.run_n("f3a", bytes([40, 3, 0x44, 0]))
        self.run_n("f3b", bytes([0x5a]) * 4)


CODE81 = os.path.join(dlab.BUILD, "fmt1581.bin")


def make81():
    subprocess.run(["make", "-s", "-C", os.path.dirname(os.path.abspath(__file__)), "-f", "Makefile.fmt",
                    "../../build/fmt1581.bin"], check=True)


class F4(unittest.TestCase):
    """The 1581 drive code as job $E0 in buffer 8 on a D81 full of $5A: it finishes with status 1, and every
    sector of the image reads zero afterwards."""
    def test_format(self):
        make81()
        img = blank_d81("f4")
        with open(img, "r+b") as f:
            f.write(bytes([0x5a]) * 819200)
        L = dlab.DLab(img, extra=["-drive8type", "1581"])
        try:
            L.poke(0x0b00, open(CODE81, "rb").read())
            L.poke(0x1b, bytes((1, 0)))
            L.poke(0x0a, b"\xe0")
            r = 0xe0
            for _ in range(60):
                L.go(5.0)
                r = L.peek(0x0a, 0x0a)[0]
                cyl = L.peek(0x0b00 + 0xe0, 0x0b00 + 0xe0)[0] if False else None
                if r < 0x80:
                    break
            print("F4: job status $%02x" % r, file=sys.stderr)
        finally:
            L.close()
        d = open(img, "rb").read()
        nz = [(i // 256 // 40 + 1, i // 256 % 40) for i in range(0, len(d), 256) if any(d[i:i + 256])]
        print("F4: sectors not zero: %d, first %s" % (len(nz), nz[:10]), file=sys.stderr)
        self.assertEqual(r, 1)
        self.assertEqual(nz, [])


class F5(unittest.TestCase):
    """The whole PRG on a D81 full of $5A in VICE 1581 (real DOS ROM): name hello, id xy; then the image has the
    directory, 3160 blocks free, and nothing but track 40 sectors 0-3 is non-zero."""
    WARP = True

    def test_prg(self):
        from vicetest import Vice
        here = os.path.dirname(os.path.abspath(__file__))
        subprocess.run(["make", "-s", "-C", here, "-f", "Makefile.fmt", "../../build/fmtprg.prg"], check=True)
        img = blank_d81("f5", name="stale", ident="zz")
        with open(img, "r+b") as f:
            f.write(bytes([0x5a]) * 819200)
        subprocess.run(["c1541", "-format", "stale,zz", "d81", img, "-write", os.path.join(dlab.BUILD, "fmtprg.prg"), "format"],
                       check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        v = Vice(img, warp=self.WARP, boot_device=None, extra=["-drive8type", "1581"])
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
            try:
                v.wait_for("done", timeout=240)
            except TimeoutError as e:
                print("F5: screen: %s" % [l for l in v.screen_lines() if l.strip()], file=sys.stderr)
                v.sock.sendall(b"\n")
                v._running = True
                for c in ("device 8:", "m 8:0000 8:001f", "r"):
                    print("F5 dbg %s: %s" % (c, v._cmd(c)), file=sys.stderr)
                raise
            print("F5: %.1f s wall; screen: %s" % (time.time() - t1, [l for l in v.screen_lines() if l.strip()]), file=sys.stderr)
        finally:
            v.close()
        out = subprocess.run(["c1541", "-attach", img, "-list"], capture_output=True, text=True).stdout
        print("F5 list:\n%s" % out, file=sys.stderr)
        d = open(img, "rb").read()
        nz = [(i // 256 // 40 + 1, i // 256 % 40) for i in range(0, len(d), 256) if any(d[i:i + 256])]
        print("F5: non-zero sectors: %s" % nz, file=sys.stderr)
        for s_ in range(4):
            print("F5: T40/%d %s" % (s_, d[sec_off(40, s_):sec_off(40, s_) + 40].hex()), file=sys.stderr)
        self.assertIn('"hello', out)
        self.assertIn("3160 blocks free", out)
        self.assertEqual([x for x in nz if x[0] != 40 or x[1] > 3], [])


class F6(unittest.TestCase):
    """Job $90 (write) of track 40 sector 0 from buffer 8: which status does the 1581 DOS leave, and is the sector written?"""
    def test_write_job(self):
        img = blank_d81("f6")
        L = dlab.DLab(img, extra=["-drive8type", "1581"])
        try:
            L.poke(0x0b00, bytes([0x28, 3, 0x44, 0]) + bytes([0x41]) * 28)
            L.poke(0x1b, bytes((40, 0)))
            L.poke(0x0a, b"\x90")
            r = 0x90
            for _ in range(20):
                L.go(2.0)
                r = L.peek(0x0a, 0x0a)[0]
                if r < 0x80:
                    break
            print("F6: job status $%02x" % r, file=sys.stderr)
        finally:
            L.close()
        d = open(img, "rb").read()
        print("F6: T40/0 %s" % d[sec_off(40, 0):sec_off(40, 0) + 16].hex(), file=sys.stderr)


class F7(unittest.TestCase):
    """Where does the 1581 DOS keep the disk ID? Full N0:lab,qz, then find 'qz' in the drive's RAM."""
    def test_id_location(self):
        img = blank_d81("f7", name="old", ident="aa")
        L = dlab.DLab(img, extra=["-drive8type", "1581"])
        try:
            L.v._cmd("x")
            L.v.type('print#15,"n0:lab,qz":input#15,a,b$:poke828,a+1\n')
            for _ in range(60):
                time.sleep(3)
                got = L.v._cmd("m c:033c c:033c")
                L.v._cmd("x")
                if not re.search(r">C:033c\s+00", got):
                    break
            L.v.sock.sendall(b"\n")
            L.v._running = True
            L.v._cmd("device 8:")
            m = L.peek(0, 0x1fff)
            hits = [hex(i) for i in range(len(m) - 1) if m[i] == 0x51 and m[i + 1] == 0x5a]
            print("F7: 'qz' hits (petscii upper 51 5a): %s" % hits, file=sys.stderr)
            hits = [hex(i) for i in range(len(m) - 1) if m[i] == 0x71 and m[i + 1] == 0x7a]
            print("F7: 'qz' hits (71 7a): %s" % hits, file=sys.stderr)
        finally:
            L.close()


class F8(F3):
    """Quick N0:name on a full stub with ID 'xy' at $16: does the DOS keep it?"""
    def test_stubs(self):
        st = bytearray(256)
        st[0:4] = bytes([40, 3, 0x44, 0])
        st[4:20] = b"\xa0" * 16
        st[0x14:0x16] = b"\xa0\xa0"
        st[0x16:0x18] = b"xy"
        st[0x18:0x1d] = bytes([0xa0, 0x33, 0x44, 0xa0, 0xa0])
        d = self.run_n("f8", bytes(st), cmd='i0":print#15,"n0:newname')
        print("F8: T40/0 id %s" % d[sec_off(40, 0) + 0x16:sec_off(40, 0) + 0x18].hex(), file=sys.stderr)


class F9(unittest.TestCase):
    """Negative control: the drive code writes $11 instead of zero. The verify must say 6 and the PRG must not say DONE."""
    def test_verify_fails(self):
        from vicetest import Vice
        here = os.path.dirname(os.path.abspath(__file__))
        b = dlab.BUILD
        subprocess.run(["make", "-s", "-C", here, "-f", "Makefile.fmt", "../../build/fmt1581.bin", "../../build/fmt1541.bin"], check=True)
        subprocess.run(["ca65", "-DFAULT81", "fmt1581.s", "-o", os.path.join(b, "fmt1581f.o")], check=True, cwd=here)
        subprocess.run(["ld65", "-C", os.path.join(here, "fmt1581.cfg"), os.path.join(b, "fmt1581f.o"), "-o", os.path.join(b, "fmt1581f.bin")], check=True, cwd=here)
        subprocess.run(["ca65", "-DFAULT81", "fmtprg.s", "-o", os.path.join(b, "fmtprgf.o")], check=True, cwd=here)
        subprocess.run(["ld65", "-C", os.path.join(here, "fmtprg.cfg"), os.path.join(b, "fmtprgf.o"), "-o", os.path.join(b, "fmtprgf.prg")], check=True, cwd=here)
        subprocess.run(["make", "-s", "-C", here, "-f", "Makefile.fmt", "../../build/fmt1581.bin"], check=True)   # restore the good verify bin
        img = blank_d81("f9", name="stale", ident="zz")
        subprocess.run(["c1541", "-format", "stale,zz", "d81", img, "-write", os.path.join(b, "fmtprgf.prg"), "format"],
                       check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        v = Vice(img, warp=True, boot_device=None, extra=["-drive8type", "1581"])
        try:
            v.wait_for("ready.", timeout=60)
            v.type('load"format",8\n')
            v.wait_for("ready.", timeout=60)
            v.type('run\n')
            for want, text in (("device", "\n"), ("name?", "hello\n"), ("id (", "xy\n"), ("(y/n)", "y")):
                v.wait_for(want, timeout=30)
                v.type(text)
            v.wait_for("on track", timeout=240)
            scr = [l for l in v.screen_lines() if l.strip()]
            print("F9: screen: %s" % scr, file=sys.stderr)
            self.assertFalse(any("done" in l for l in scr))
            self.assertTrue(any("error" in l and " 6 " in l for l in scr), scr)
        finally:
            v.close()


class F10(unittest.TestCase):
    """A write-protected D81: the PRG says so, writes nothing, and ends at READY."""
    def test_write_protected(self):
        from vicetest import Vice
        here = os.path.dirname(os.path.abspath(__file__))
        subprocess.run(["make", "-s", "-C", here, "-f", "Makefile.fmt", "../../build/fmtprg.prg"], check=True)
        img = blank_d81("f10", name="stale", ident="zz")
        subprocess.run(["c1541", "-attach", img, "-write", os.path.join(dlab.BUILD, "fmtprg.prg"), "format"],
                       check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        before = open(img, "rb").read()
        os.chmod(img, 0o444)
        v = Vice(img, warp=True, boot_device=None, extra=["-attach8ro", "-drive8type", "1581"])
        try:
            v.wait_for("ready.", timeout=60)
            v.type('load"format",8\n')
            v.wait_for("ready.", timeout=60)
            v.type('run\n')
            for want, text in (("device", "\n"), ("name?", "hello\n"), ("id (", "xy\n"), ("(y/n)", "y")):
                v.wait_for(want, timeout=30)
                v.type(text)
            try:
                v.wait_for("ready.", timeout=60, after="(y/n)")
            finally:
                print("F10: screen: %s" % [l for l in v.screen_lines() if l.strip()], file=sys.stderr)
        finally:
            v.close()
            os.chmod(img, 0o644)
        self.assertEqual(open(img, "rb").read(), before)


class F11(unittest.TestCase):
    """No disk in the 1581 (detached after the PRG is loaded): the PRG says so before it sends any drive code."""
    def test_no_disk(self):
        from vicetest import Vice
        here = os.path.dirname(os.path.abspath(__file__))
        subprocess.run(["make", "-s", "-C", here, "-f", "Makefile.fmt", "../../build/fmtprg.prg"], check=True)
        img = blank_d81("f11", name="stale", ident="zz")
        subprocess.run(["c1541", "-attach", img, "-write", os.path.join(dlab.BUILD, "fmtprg.prg"), "format"],
                       check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        v = Vice(img, warp=True, boot_device=None, extra=["-drive8type", "1581"])
        try:
            v.wait_for("ready.", timeout=60)
            v.type('load"format",8\n')
            v.wait_for("ready.", timeout=60)
            v.type('run\n')
            for want, text in (("device", "\n"), ("name?", "hello\n"), ("id (", "xy\n"), ("(y/n)", "")):
                v.wait_for(want, timeout=30)
                v.type(text)
            v._cmd("detach 8")
            v.type("y")
            try:
                v.wait_for("no disk", timeout=60)
            finally:
                print("F11: screen: %s" % [l for l in v.screen_lines() if l.strip()], file=sys.stderr)
        finally:
            v.close()


class F12(unittest.TestCase):
    """The DOS's track cache: read a sector of track 5 (cached) from a $5A disk, format, read it again: it must be 0, not $5A.
    The PRG and a small BASIC checker are loaded from a 1541 at device 9 so that loading does not replace the 1581's cache."""
    def test_stale_cache(self):
        from vicetest import Vice
        here = os.path.dirname(os.path.abspath(__file__))
        subprocess.run(["make", "-s", "-C", here, "-f", "Makefile.fmt", "../../build/fmtprg.prg"], check=True)
        img = blank_d81("f12", name="stale", ident="zz")
        with open(img, "r+b") as f:
            f.write(bytes([0x5a]) * 819200)
        txt = os.path.join(dlab.BUILD, "fmt_f12.txt")
        open(txt, "w").write('10 open15,8,15:open2,8,2,"#"\n20 print#15,"u1:2 0 5 3":print#15,"b-p:2 0"\n'
                             '30 get#2,a$:print"v=";asc(a$+chr$(0)):close2:close15\n')
        chk = os.path.join(dlab.BUILD, "fmt_f12.prg")
        subprocess.run(["petcat", "-w2", "-o", chk, "--", txt], check=True, capture_output=True)
        pimg = os.path.join(dlab.BUILD, "fmt_f12p.d64")
        if os.path.exists(pimg):
            os.unlink(pimg)
        subprocess.run(["c1541", "-format", "prg,zz", "d64", pimg, "-write", os.path.join(dlab.BUILD, "fmtprg.prg"), "format",
                        "-write", chk, "chk"], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        v = Vice(img, warp=True, boot_device=None, extra=["-drive8type", "1581", "-drive9type", "1541", "-9", pimg])
        try:
            v.wait_for("ready.", timeout=60)

            def check():
                v.type('load"chk",9\n')
                v.wait_for("ready.", timeout=60, after="loading")
                v.type("run\n")
                v.wait_for("v=", timeout=60, after="run")
                return [l for l in v.screen_lines() if l.startswith("v=")][-1]
            before = check()
            v.type('load"format",9\n')
            v.wait_for("ready.", timeout=60, after="loading")
            v.type('run\n')
            for want, text in (("device", "\n"), ("name?", "hello\n"), ("id (", "xy\n"), ("(y/n)", "y")):
                v.wait_for(want, timeout=30)
                v.type(text)
            v.wait_for("done", timeout=240)
            v.wait_for("ready.", timeout=30, after="done")
            after = check()
            print("F12: before %r after %r" % (before, after), file=sys.stderr)
        finally:
            v.close()
        self.assertEqual(before.split()[-1], "90")
        self.assertEqual(after.split()[-1], "0")


class F13(unittest.TestCase):
    """A never-formatted disk (all zero image: I0 answers an error other than 74): the PRG must format it, not refuse."""
    def test_blank_disk(self):
        from vicetest import Vice
        here = os.path.dirname(os.path.abspath(__file__))
        subprocess.run(["make", "-s", "-C", here, "-f", "Makefile.fmt", "../../build/fmtprg.prg"], check=True)
        pimg = os.path.join(dlab.BUILD, "fmt_f13p.d64")
        if os.path.exists(pimg):
            os.unlink(pimg)
        subprocess.run(["c1541", "-format", "prg,zz", "d64", pimg, "-write", os.path.join(dlab.BUILD, "fmtprg.prg"), "format"],
                       check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        img = os.path.join(dlab.BUILD, "fmt_f13.d81")
        open(img, "wb").write(bytes(819200))
        v = Vice(img, warp=True, boot_device=None, extra=["-drive8type", "1581", "-drive9type", "1541", "-9", pimg])
        try:
            v.wait_for("ready.", timeout=60)
            v.type('load"format",9\n')
            v.wait_for("ready.", timeout=60, after="loading")
            v.type('run\n')
            for want, text in (("device", "\n"), ("name?", "hello\n"), ("id (", "xy\n"), ("(y/n)", "y")):
                v.wait_for(want, timeout=30)
                v.type(text)
            v.wait_for("done", timeout=240)
            print("F13: screen: %s" % [l for l in v.screen_lines() if l.strip()], file=sys.stderr)
        finally:
            v.close()
        out = subprocess.run(["c1541", "-attach", img, "-list"], capture_output=True, text=True).stdout
        self.assertIn("3160 blocks free", out)
