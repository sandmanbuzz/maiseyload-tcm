#!/usr/bin/env python3
"""The physical 1541's spindle speed, measured by the drive itself (experiments/fmt/rpm1541.s; no strobe needed).

    python3 tools/hw/rpmhw.py [--tracks 1,18,35] [--dev 8] [--std ntsc|pal]

Reset; the drive code goes into C64 memory at $C000 by DMA, and a typed BASIC program M-Ws it to the drive's
$0300, then per track a SEEK job ($B0) and the measuring job ($E0) on buffer 0, M-Rs the drive's result block and
POKEs it to $C400 + 16 per track. NO contact for --wait seconds while it runs (a DMA halts the CPU and breaks an
IEC byte), then the screen must say RPM DONE and the results are read. Reads only: the disk is not written, but it
must be a formatted disk (the measure times one sector header to the same header 4 revolutions on).
Takes the ultimate lock, quiets the bus, restores the configuration. Exit: 0 measured; 1 a track failed; 2 refused."""
import argparse
import json
import os
import signal
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import loadkit  # noqa: E402
import dtbhw  # noqa: E402
import ultimate  # noqa: E402

BIN = os.path.join(loadkit.ROOT, "build", "rpm1541.bin")
CODE, RESULTS = 0xC000, 0xC400
NREV = 4
PROG = [
    "10 open15,{dev},15:a={code}:l={n}",
    "20 fori=0tol-1step30:n=l-i:ifn>30thenn=30",
    "30 s$=\"\":forj=0ton-1:s$=s$+chr$(peek(a+i+j)):next",
    "40 p=768+i:print#15,\"m-w\"chr$(pand255)chr$(p/256)chr$(n)s$:next",
    "50 k=0:z$=\"\":fori=1to12:z$=z$+chr$(0):next",
    "60 readt:ift=0thenclose15:print\"rpm done\":end",
    "70 print#15,\"m-w\"chr$(6)chr$(0)chr$(2)chr$(t)chr$(0):j=176:gosub100",
    "80 print#15,\"m-w\"chr$(128)chr$(4)chr$(12)z$:j=224:gosub100",
    "90 print#15,\"m-r\"chr$(128)chr$(4)chr$(12):b={res}+k*16",
    "95 fori=0to11:get#15,c$:pokeb+i,asc(c$+chr$(0)):next",
    "96 pokeb+12,j:pokeb+13,t:k=k+1:goto60",
    "100 print#15,\"m-w\"chr$(0)chr$(0)chr$(1)chr$(j)",
    "110 print#15,\"m-r\"chr$(0)chr$(0):get#15,c$:j=asc(c$+chr$(0)):ifj>127goto110",
    "120 return",
    "130 data {tracks},0",
]


def gcr_header(b):
    """(id, checksum, sector, track) from a header's GCR bytes 1..4 (byte 0 is $52)."""
    g = {0x0a: 0, 0x0b: 1, 0x12: 2, 0x13: 3, 0x0e: 4, 0x0f: 5, 0x16: 6, 0x17: 7,
         0x09: 8, 0x19: 9, 0x1a: 10, 0x1b: 11, 0x0d: 12, 0x1d: 13, 0x1e: 14, 0x15: 15}
    v = int.from_bytes(bytes((0x52,)) + bytes(b), "big")
    n = [g.get((v >> (35 - 5 * i)) & 31, -1) for i in range(8)]
    return tuple(n[i] << 4 | n[i + 1] for i in range(0, 8, 2))


def rpm_of(cyc):
    """RPM from the cycles of NREV header matches. A missed match of the reference header adds whole
    revolutions (VICE drops about one header a revolution on the outer zone): count the revolutions from the
    cycles themselves, at 200,000 a revolution, unambiguous within 10 % of 300 RPM for up to 5 of them."""
    revs = round(cyc / 200000) if cyc else 0
    return (60e6 * revs / cyc, revs) if NREV <= revs <= NREV + 1 else (0.0, revs)


def decode(block, track):
    """One track's 16-byte result block ($0480.. of the drive, then the E0 job code and the track asked)."""
    cyc = block[1] | block[2] << 8 | block[3] << 16
    rpm, revs = rpm_of(cyc)
    hdr = gcr_header(block[8:12])
    ok = block[12] == 1 and block[0] == 1 and block[4] == NREV and block[6] == track and hdr[3] == track and rpm > 0
    return {"track": track, "ok": ok, "rpm": round(rpm, 2), "cycles": cyc, "revs": revs, "status": block[0],
            "job": block[12], "headers": block[5], "dos_track": block[6], "header": hdr}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--tracks", default="1,18,35")
    ap.add_argument("--dev", type=int, default=8)
    ap.add_argument("--std", choices=sorted(dtbhw.MODES), default="ntsc")
    ap.add_argument("--wait", type=int, default=30)
    ap.add_argument("--out", default=os.path.join(loadkit.ROOT, "build", "rpmhw"))
    a = ap.parse_args(argv)
    tracks = [int(t) for t in a.tracks.split(",")]
    if not os.environ.get("BREADBIN_ULTIMATE"):
        print(json.dumps({"error": "set BREADBIN_ULTIMATE"}))
        return 2
    subprocess.run(["make", "-s", "-C", os.path.join(loadkit.ROOT, "experiments", "fmt"), "-f", "Makefile.fmt",
                    "../../build/rpm1541.bin"], check=True)
    if " ultimate=" not in " " + os.environ.get("BREADBIN_LOCK_HELD", ""):
        lock = os.path.join(loadkit.ROOT, "tools", "with-lock")
        os.execv(lock, [lock, "-r", "ultimate", "--", sys.executable, os.path.abspath(__file__)]
                 + (argv if argv is not None else sys.argv[1:]))
    code_bytes = open(BIN, "rb").read()
    os.makedirs(a.out, exist_ok=True)
    path = os.path.join(a.out, "%s-%s.log" % (a.std, time.strftime("%Y%m%d-%H%M%S")))
    code, results = 2, []
    with open(path, "w") as lf:
        def log(msg):
            text = "%s %s" % (time.strftime("%H:%M:%S"), msg)
            print(text, flush=True)
            lf.write(text + "\n")
            lf.flush()

        def stop(signum, frame):
            raise SystemExit(2)
        for s in (signal.SIGTERM, signal.SIGHUP):
            signal.signal(s, stop)
        sleep = time.sleep
        try:
            u = ultimate.Ultimate.from_env()
            u.resume()
            saved = loadkit.snapshot(u)
            saved["config"][loadkit.SYSMODE] = loadkit.cfg_get(u, loadkit.SYSMODE)
            log("before: %s, %s" % (saved["drives"], {k[1]: v for k, v in saved["config"].items()}))
            loadkit.check_machine(u)
            try:
                if dtbhw.MODES[a.std]:
                    loadkit.cfg_put(u, loadkit.SYSMODE, dtbhw.MODES[a.std])
                    u.reboot()
                    sleep(loadkit.REBOOT)
                loadkit.quiet_bus(u, log, sleep)
                sleep(3)
                u.reset()
                sleep(6)
                u.writemem(CODE, code_bytes)
                u.writemem(RESULTS, bytes(16 * len(tracks)))
                for x in PROG:
                    dtbhw.line(u, x.format(dev=a.dev, code=CODE, n=len(code_bytes), res=RESULTS,
                                           tracks=",".join(map(str, tracks))), sleep)
                dtbhw.line(u, "run", sleep)
                log("rpm1541: %d bytes to drive %d, tracks %s; no contact for %d s" % (
                    len(code_bytes), a.dev, tracks, a.wait))
                sleep(a.wait)
                text = ""
                for _ in range(6):
                    text = dtbhw.screen(u)
                    if "rpm done" in text or "error" in text:
                        break
                    log("not finished yet, another 10 s")
                    sleep(10)
                log("screen:\n%s" % "\n".join(x for x in text.split("\n") if x.strip()))
                if "rpm done" in text:
                    raw = u.readmem(RESULTS, 16 * len(tracks))
                    for k, t in enumerate(tracks):
                        results.append(decode(raw[16 * k:16 * k + 16], t))
                        log(json.dumps(results[-1]))
                    code = 0 if all(r["ok"] for r in results) else 1
                else:
                    code = 1
            finally:
                if not loadkit.restore(u, saved, log, sleep):
                    code = 2
        except loadkit.Refused as e:
            log("REFUSED: %s" % e)
        except (ultimate.UltimateError, OSError) as e:
            log("HARNESS FAILED: %s" % e)
    print(json.dumps({"exit": code, "tracks": results, "log": os.path.relpath(path, loadkit.ROOT)}))
    return code


if __name__ == "__main__":
    sys.exit(main())
