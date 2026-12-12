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
