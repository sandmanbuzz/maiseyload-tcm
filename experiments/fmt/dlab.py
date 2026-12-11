"""Lab for the format utility (docs/design/fast-format.md): a VICE with a blank disk on drive 8 and no
breadbin; the monitor is switched to the drive CPU to poke code and read results. Lab code."""
import os
import re
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "tools"))
from vicetest import Vice  # noqa: E402

BUILD = os.path.join(ROOT, "build")


def blank_image(tag, kind="d64", name="lab", ident="aa"):
    """A DOS-formatted (by c1541) blank image; kind d64 or g64."""
    os.makedirs(BUILD, exist_ok=True)
    path = os.path.join(BUILD, "fmt_%s.%s" % (tag, kind))
    if os.path.exists(path):
        os.unlink(path)
    subprocess.run(["c1541", "-format", "%s,%s" % (name, ident), kind, path], check=True,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return path


class DLab:
    def __init__(self, image, extra=(), warp=True):
        self.v = Vice(image, warp=warp, boot_device=None, extra=extra)
        self.v.wait_for("ready.", timeout=60)
        self.v.type('open15,8,15\n')      # the drive's DOS comes up
        time.sleep(1.0)
        self.v._cmd("r")                  # into the monitor
        self.v._cmd("device 8:")
        self.cpu = "8"

    def poke(self, addr, data):
        for i in range(0, len(data), 32):
            self.v._cmd("> 8:%04x %s" % (addr + i, " ".join("%02x" % b for b in data[i:i + 32])))

    def peek(self, a, b):
        out = self.v._cmd("m 8:%04x 8:%04x" % (a, b))
        mem = {}
        for m in re.finditer(r">8:([0-9a-f]{4})\s+((?:[0-9a-f]{2} +){1,16})", out):
            for i, h in enumerate(m.group(2).split()):
                mem[int(m.group(1), 16) + i] = int(h, 16)
        return bytes(mem[x] for x in range(a, b + 1))

    def go(self, secs):
        """Let the emulator run for secs of wall time, then stop in the monitor again."""
        self.v._cmd("x")
        time.sleep(secs)
        self.v.sock.sendall(b"\n")
        self.v._running = True            # the entry prompt is still to come
        self.v._cmd("device 8:")

    def job(self, code, track, sector, secs=3.0, buf=0):
        """Queue a DOS job on buffer buf (its code in the buffer at $0300+256*buf), wait for it to finish."""
        self.poke(0x06 + 2 * buf, bytes((track, sector)))
        self.poke(buf, bytes((code,)))
        for _ in range(4):
            self.go(secs)
            r = self.peek(buf, buf)[0]
            if os.environ.get("FMTDBG"):
                z = self.peek(0, 0x4f)
                print("dlab: job $%02x zp20=%02x 22=%02x 3d=%02x 3e=%02x 3f=%02x 48=%02x 1c00=%02x" % (
                    r, z[0x20], z[0x22], z[0x3d], z[0x3e], z[0x3f], z[0x48], self.peek(0x1c00, 0x1c00)[0]), file=sys.stderr)
            if r < 0x80:
                return r
        print("dlab: zp %s" % self.peek(0, 0x2f).hex(), file=sys.stderr)
        print("dlab: buf %s" % self.peek(0x300, 0x31f).hex(), file=sys.stderr)
        print("dlab: dis %s" % self.v._cmd("d 8:fe70 8:feb0"), file=sys.stderr)
        print("dlab: via2 %s" % self.peek(0x1c00, 0x1c0f).hex(), file=sys.stderr)
        print("dlab: regs %s" % " ".join(self.v._cmd("r").split()[-12:]), file=sys.stderr)
        raise TimeoutError("job $%02x did not finish" % code)

    def close(self):
        self.v.close()
