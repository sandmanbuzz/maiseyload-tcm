"""Rotate one track of a G64 so a header lands a given time after another sector's data block (skew lab).
Usage: python3 experiments/fmt/g64rot.py IN OUT --track 17 --ms 100 [--from 18/1 --sector 0]
Positions are fractions of a revolution from the stored start (see skew.py); ms are at 300 rpm. Lab code."""
import argparse
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import g64  # noqa: E402
import skew  # noqa: E402


def main():
    a = argparse.ArgumentParser()
    a.add_argument("src")
    a.add_argument("dst")
    a.add_argument("--track", type=int, default=17)
    a.add_argument("--sector", type=int, default=0)
    a.add_argument("--from", dest="ref", default="18/1")
    a.add_argument("--ms", type=float, required=True)
    o = a.parse_args()
    d = bytearray(open(o.src, "rb").read())
    tr = g64.read_g64(o.src)
    rt, rs = map(int, o.ref.split("/"))
    end = skew.headers(tr[rt])[rs][1]
    now = skew.headers(tr[o.track])[o.sector][0]
    want = (end + o.ms / 200.0) % 1.0
    raw = tr[o.track]
    k = round(((want - now) % 1.0) * len(raw)) % len(raw)   # move every bit k bytes later
    rot = raw[-k:] + raw[:-k] if k else raw
    ntr = d[9]
    off = struct.unpack("<%dI" % ntr, d[12:12 + 4 * ntr])[2 * (o.track - 1)]
    d[off + 2:off + 2 + len(raw)] = rot
    open(o.dst, "wb").write(d)
    got = skew.headers(g64.read_g64(o.dst)[o.track])[o.sector][0]
    print('{"track": %d, "shift_bytes": %d, "ms_after": %.1f}' % (o.track, k, ((got - end) % 1.0) * 200))


if __name__ == "__main__":
    main()
