#!/usr/bin/env python3
"""The C64's clocks against the host's: the 6510 (by the jiffy clock), CIA1's time-of-day clock, and the debug stream.

    python3 tools/hw/clockhw.py [--mode NTSC|PAL|NTSC-50|...] [--secs 120] [--no-stream]

Why: DTB times with the TOD clock, our e2e figure counts 6510 cycles in the debug stream, and the two disagree by
about 3.5 % at the PAL clock (docs/evidence). This measures each against host time over --secs, at READY after a
reset: jiffies a second times the KERNAL's timer period is the 6510's clock; TOD tenths a second times 5 or 6
($DC0E bit 7) is the TOD pin's frequency; stream words a second is what the e2e figure divides by.
Reads only, apart from starting the TOD clock (it is idle after a reset; the KERNAL does not use it). No IEC
contact. Takes the ultimate lock; --mode switches System Mode for the run and the configuration is put back.
Prints one JSON line. Exit 0 measured, 2 refused or the harness failed."""
import argparse
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import loadkit  # noqa: E402  (puts tools/ on sys.path)
import ultimate  # noqa: E402

PERIOD = {0: 0x4295 + 1, 1: 0x4025 + 1}   # $02A6 (0 NTSC, 1 PAL): the KERNAL's CIA1 timer A period in cycles


def bcd(b):
    return (b >> 4) * 10 + (b & 15)


def sample(u):
    """-> host time, jiffies, TOD in tenths. TOD read hours first (latches) and tenths last (unlatches)."""
    t = time.time()
    j = u.readmem(0xA0, 3)
    h, m, s, d = (u.readmem(a, 1)[0] for a in (0xDC0B, 0xDC0A, 0xDC09, 0xDC08))
    t = (t + time.time()) / 2
    return t, j[0] << 16 | j[1] << 8 | j[2], ((bcd(h & 0x1F) * 60 + bcd(m)) * 60 + bcd(s)) * 10 + (d & 15)


def measure(u, a):
    u.reset()
    time.sleep(5)
    pal, cra = u.readmem(0x2A6, 1)[0], u.readmem(0xDC0E, 1)[0]
    for adr, v in ((0xDC0B, 1), (0xDC0A, 0), (0xDC09, 0), (0xDC08, 0)):   # hours stops it, tenths starts it
        u.writemem(adr, bytes([v]))
    w = None
    if not a.no_stream:
        import debugstream
        w = debugstream.Watch(u).start()
    try:
        t0, j0, d0 = sample(u)
        n0, g0 = (w.n, w.gaps) if w else (0, 0)
        time.sleep(a.secs)
        t1, j1, d1 = sample(u)
        n1, g1 = (w.n, w.gaps) if w else (0, 0)
    finally:
        if w:
            w.stop()
    dt = t1 - t0
    jps = (j1 - j0) / dt
    r = {"mode": loadkit.cfg_get(u, loadkit.SYSMODE), "secs": round(dt, 2), "pal_flag": pal, "tod_50hz": bool(cra & 0x80),
         "jiffies_per_s": round(jps, 4), "cpu_hz": round(jps * PERIOD[pal & 1]),
         "tod_tenths_per_s": round((d1 - d0) / dt, 4), "tod_pin_hz": round((d1 - d0) / dt * (5 if cra & 0x80 else 6), 3)}
    if w:
        r.update({"stream_words_per_s": round((n1 - n0) / dt), "stream_lost_packets": g1 - g0})
    return r


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--mode", default="", help="System Mode for the run (default: leave the machine's)")
    ap.add_argument("--secs", type=float, default=120)
    ap.add_argument("--no-stream", action="store_true", help="skip the debug stream")
    a = ap.parse_args(argv)
    if not os.environ.get("BREADBIN_ULTIMATE"):
        print(json.dumps({"error": "set BREADBIN_ULTIMATE"}))
        return 2
    if " ultimate=" not in " " + os.environ.get("BREADBIN_LOCK_HELD", ""):
        lock = os.path.join(loadkit.ROOT, "tools", "with-lock")
        os.execv(lock, [lock, "-r", "ultimate", "--", sys.executable, os.path.abspath(__file__)]
                 + (argv if argv is not None else sys.argv[1:]))
    u = ultimate.Ultimate.from_env()
    try:
        import bench
        bench.check(u)                   # before System Mode changes: the declared bench, a live hold
    except loadkit.Refused as e:
        print(json.dumps({"ok": False, "refused": str(e)}))
        return 1
    out, code = {}, 2
    try:
        u.resume()
        saved = loadkit.snapshot(u)
        saved["config"][loadkit.SYSMODE] = loadkit.cfg_get(u, loadkit.SYSMODE)
        try:
            if a.mode:
                loadkit.cfg_put(u, loadkit.SYSMODE, a.mode)
                u.reboot()
                time.sleep(loadkit.REBOOT)
            out, code = measure(u, a), 0
            try:                # firmware identity only: hostname, unique id and MACs stay out of the output
                info = u.info()
                out["firmware"] = {k: info.get(k) for k in ("product", "firmware_version", "git_commit_hash",
                                                            "fpga_version", "core_version")}
            except (ultimate.UltimateError, OSError, AttributeError) as e:
                out["firmware"] = {"error": str(e)}
        finally:
            if not loadkit.restore(u, saved, lambda m: print(m, file=sys.stderr), time.sleep):
                code = 2
    except (ultimate.UltimateError, OSError) as e:
        out = {"error": "harness failed: %s" % e}
    print(json.dumps(out))
    return code


if __name__ == "__main__":
    sys.exit(main())
