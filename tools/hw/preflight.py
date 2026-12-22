#!/usr/bin/env python3
"""Media pre-flight: is the disk in the physical 1541 the image it should be, sector by sector?

    python3 tools/hw/preflight.py check IMAGE.d64              # hardware: read-only, takes the ultimate lock itself
    python3 tools/hw/preflight.py check IMAGE.d64 --dry-run    # the whole flow against tools/fake_ultimate.py
    python3 tools/hw/preflight.py read IMAGE.d64               # read the last run's results again, changing nothing

Every one of the 683 sectors is read by the drive's own job queue (preflight.s: up to 5 tries a sector, as the
DOS does) and summed in the drive, so a bad sector is found wherever it is, not only where some file crosses it
(a nibbler copy once left all of track 19 unreadable; a file compare saw it only by luck). Nothing is written
to the disk. As in loadkit.py: run_prg, then NO contact for a fixed wait (a REST memory read halts the 6510
and breaks an IEC transfer), then one read of the results.

Expected per sector: job result 1 and the image's sums; where the image carries an error table (175,531 bytes;
35-track images only), a sector it marks bad must fail with that code (copy protection is not ours to judge).
Prints one JSON object last: {"passed", "complete", "bad": [[track, sector, "got", "want"], ...], ...}.
Exit: 0 every sector matches; 1 some do not; 2 no complete result or the harness failed."""
import argparse
import json
import os
import signal
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.insert(0, HERE)

import loadkit  # noqa: E402
import ultimate  # noqa: E402

RES = 0x2000
NSEC = 683
RESN = 16 + 3 * NSEC
WAIT = 300                       # an estimate until a hardware run: docs/design/fast2.md, "Media pre-flight"
JOB = {1: "ok", 2: "20 READ ERROR (header)", 3: "21 READ ERROR (sync)", 4: "22 READ ERROR (data block)",
       5: "23 READ ERROR (checksum)", 7: "25 WRITE ERROR", 8: "26 WRITE PROTECT ON", 9: "27 READ ERROR (header sum)",
       11: "29 DISK ID MISMATCH", 15: "74 DRIVE NOT READY"}


def spt(t):
    return 21 if t <= 17 else 19 if t <= 24 else 18 if t <= 30 else 17


def order():
    """(track, sector) in the order the results come back: by track and sector (the drive reads 0,2,4..,1,3,5..
    but files each result under its sector)."""
    return [(t, s) for t in range(1, 36) for s in range(spt(t))]


def expected(d64):
    """{(t, s): (job result, add, xor)}; add/xor None where the image's error table says the read must fail.
    An error table code of 0 or 1 is "no error"; d64 codes are the job results the drive returns."""
    if len(d64) not in (174848, 175531):
        raise ValueError("%d bytes is not a 35-track d64" % len(d64))
    errs = d64[174848:] if len(d64) == 175531 else bytes(NSEC)
    out, i = {}, 0
    for t in range(1, 36):
        for s in range(spt(t)):
            b = d64[256 * i:256 * (i + 1)]
            e = errs[i]
            out[(t, s)] = (1,) + sums(b) if e in (0, 1) else (e, None, None)
            i += 1
    return out


def sums(b):
    """preflight.s's per-sector sums: s1 += byte, s2 += s1, both mod 256."""
    s1 = s2 = 0
    for c in b:
        s1 = (s1 + c) & 255
        s2 = (s2 + s1) & 255
    return s1, s2


def build():
    with tempfile.TemporaryDirectory() as tmp:
        cfg, obj, prg = (os.path.join(tmp, n) for n in ("pf.cfg", "pf.o", "pf.prg"))
        with open(cfg, "w") as f:
            f.write("MEMORY { M: start=$0000, size=$10000, file=%O; }\nSEGMENTS { CODE: load=M, type=rw; }\n")
        subprocess.run(["ca65", os.path.join(HERE, "preflight.s"), "-o", obj], check=True)
        subprocess.run(["ld65", "-C", cfg, obj, "-o", prg], check=True)
        with open(prg, "rb") as f:
            return f.read()


def describe(e, a, x, want):
    if want[0] == 1:
        return JOB.get(e, "job result %d" % e) if e != 1 else "data differs (sums %02x/%02x, image %02x/%02x)" % (
            a, x, want[1], want[2])
    return JOB.get(e, "job result %d" % e)


def parse(block, d64):
    """-> {complete, passed, status, track, bad: [[t, s, got, want]], counts}."""
    if len(block) < RESN or block[:2] != b"PF":
        return {"complete": False, "passed": False, "error": "no PF marker: not finished, or never started"}
    status, reached = block[2], block[3]
    if status:
        why = ("the drive code did not run for the track (stale tag)" if status == 0x40 else
               ("KERNAL error %d" % status) if status < 0x80 else ("bus status $%02x" % (status & 0x7F)))
        return {"complete": False, "passed": False, "track": reached, "error": why}
    want, bad, ok = expected(d64), [], 0
    for i, (t, s) in enumerate(order()):
        e, a, x = block[16 + 3 * i:19 + 3 * i]
        w = want[(t, s)]
        good = e == w[0] and (w[0] != 1 or (a, x) == w[1:])
        if good:
            ok += 1
        else:
            bad.append([t, s, describe(e, a, x, w), JOB.get(w[0], "job result %d" % w[0])])
    bad.sort()
    return {"complete": True, "passed": not bad, "ok": ok, "bad": bad}


def run(u, d64, prg, wait, log, sleep=time.sleep):
    """Read-only: no media write, no format. The Ultimate's own drives and software IEC go off for the run
    (only the physical drive may answer as 8) and are put back. -> (exit code, parsed or None)."""
    u.resume()
    saved = loadkit.snapshot(u)
    speed = loadkit.cfg_get(u, loadkit.CPUSPEED)
    if speed is not None and str(speed).strip() != "1":
        raise loadkit.Refused("CPU Speed is %r: set it to 1 MHz" % speed)
    res, code = None, 2
    try:
        loadkit.quiet_bus(u, log, sleep)
        sleep(3)
        u.writemem(RES, bytes(RESN))     # the machine is idle: an old run's results cannot pass for this one
        u.run_prg(prg)
        log("pre-flight started: NO contact for %d s" % wait)
        sleep(wait)
        block = u.readmem(RES, RESN)
        res = parse(block, d64)
        code = 2 if not res["complete"] else 0 if res["passed"] else 1
    finally:
        restored = loadkit.restore(u, saved, log, sleep)
    return (code if restored else 2), res


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("what", choices=("check", "read", "build"))
    ap.add_argument("image", nargs="?")
    ap.add_argument("--wait", type=int, default=WAIT)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--out", help="build: write the PRG here")
    a = ap.parse_intermixed_args(argv)
    if a.what == "build":
        prg = build()
        out = a.out or os.path.join(ROOT, "build", "preflight.prg")
        os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
        with open(out, "wb") as f:
            f.write(prg)
        return 0
    if not a.image:
        ap.error("an image is needed")
    try:
        code, res = _main(a)
    except Exception as e:             # a harness failure is never "bad sectors"
        code, res = 2, {"complete": False, "passed": False, "error": "%s: %s" % (type(e).__name__, e)}
    print(json.dumps(dict(res or {}, exit=code)))
    return code


def _main(a):
    with open(a.image, "rb") as f:
        d64 = f.read()
    expected(d64)
    log = lambda m: print(m, file=sys.stderr, flush=True)  # noqa: E731
    if not a.dry_run:
        if not os.environ.get("BREADBIN_ULTIMATE"):
            raise RuntimeError("set BREADBIN_ULTIMATE (or .breadbin-local.env), or use --dry-run")
        if " ultimate=" not in " " + os.environ.get("BREADBIN_LOCK_HELD", ""):
            lock = os.path.join(ROOT, "tools", "with-lock")
            os.execv(lock, [lock, "-r", "ultimate", "--", sys.executable, os.path.abspath(__file__)]
                     + sys.argv[1:])
    if a.dry_run:
        fake = fake_server(d64)
        u = ultimate.Ultimate(fake.host, port=fake.port)
        try:
            code, res = run(u, d64, build(), 0, log, sleep=lambda s: None)
        finally:
            fake.stop()
    elif a.what == "read":
        u = ultimate.Ultimate.from_env()
        res = parse(u.readmem(RES, RESN), d64)
        code = 2 if not res["complete"] else 0 if res["passed"] else 1
    else:
        def stop(signum, frame):     # a timeout or hangup: run()'s finally still restores the config
            raise SystemExit(2)
        for sig in (signal.SIGTERM, signal.SIGHUP):
            signal.signal(sig, stop)
        u = ultimate.Ultimate.from_env()
        try:
            import bench
            bench.check(u)
            code, res = run(u, d64, build(), a.wait, log)
        except loadkit.Refused as e:
            log("REFUSED: %s" % e)
            code, res = 2, {"error": str(e)}
    return code, res


def fake_block(d64, bad=(), status=0):
    """The result block preflight.s would leave for this image, with (t, s, job result) entries in bad."""
    want, out = expected(d64), bytearray(b"PF" + bytes([status, 35]) + bytes(12))
    bad = {(t, s): e for t, s, e in bad}
    for t, s in order():
        w = want[(t, s)]
        e = bad.get((t, s), w[0])
        out += bytes([e, w[1] or 0, w[2] or 0])
    return bytes(out)


def fake_server(d64, bad=()):
    import fake_ultimate
    f = fake_ultimate.FakeUltimate()
    f.configs = {loadkit.SOFTIEC: "UCI Only", loadkit.BUSID: "9", loadkit.KERNALROM: "JiffyDOS-C64.bin"}

    def on_readmem(a, n):
        if a == RES:
            f.poke(RES, fake_block(d64, bad))
    f.on_readmem = on_readmem
    return f.start()


if __name__ == "__main__":
    sys.exit(main())
