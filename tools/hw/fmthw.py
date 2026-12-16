#!/usr/bin/env python3
"""The fast formatter (build/fmtprg.prg, experiments/fmt) on the physical 1541 at device 8 (--dev 10: the 1581), N times.

    python3 tools/hw/fmthw.py [--runs 3] [--readall] [--std ntsc|pal]

Per run: reset, the PRG goes into memory by DMA, RUN and the prompts go through the key buffer, a Y, then NO
contact for --wait seconds (a DMA halts the CPU and breaks an IEC byte; the formatter's drive jobs run inside the
drive's IRQ). Then the screen must say DONE, and BASIC asks the drive to VALIDATE and lists the directory. With
--readall the last run is followed by a U1 read of all 683 sectors (the DOS's own read, error channel checked).
The disk in the physical drive is OVERWRITTEN every run (owner: all hardware-side media is ours).
Takes the ultimate lock, quiets the bus, restores the configuration. Exit: 0 all runs good; 1 a run failed; 2 refused."""
import argparse
import re
import json
import os
import signal
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import loadkit  # noqa: E402
import dtbhw  # noqa: E402
import ultimate  # noqa: E402

PRG = os.path.join(loadkit.ROOT, "build", "fmtprg.prg")
READALL = [
    '10 open15,%d,15:open2,%d,2,"#":b=0',
    "20 fort=1to35:n=17:ift<31thenn=18",
    "30 ift<25thenn=19",
    "40 ift<18thenn=21",
    '50 fors=0ton-1:print#15,"u1:2 0";t;s:input#15,e:ife>0thenb=b+1:print"err";e;t;s',
    '60 next:next:print"bad";b:close2:close15',
]
READALL81 = [
    '10 open15,%d,15:open2,%d,2,"#":b=0',
    "20 fort=1to80:fors=0to39",
    '50 print#15,"u1:2 0";t;s:input#15,e:ife>0thenb=b+1:print"err";e;t;s',
    '60 next:next:print"bad";b:close2:close15',
]


def lines(text):
    return [x for x in text.split("\n") if x.strip()]


def one(u, n, a, log, sleep):
    prg = open(PRG, "rb").read()
    load_at = prg[0] | prg[1] << 8
    u.reset()
    sleep(6)
    u.writemem(load_at, prg[2:])
    end = load_at + len(prg) - 2
    u.writemem(0x2D, bytes([end & 255, end >> 8] * 3))
    dtbhw.line(u, "run", sleep)
    sleep(3)
    name, ident = "HW%d" % n, "H%d" % (n % 10)
    if getattr(a, "disk_name", None):                   # NAME,ID: the brand in the header tells disks apart run to run
        name, ident = a.disk_name.upper().split(",")
    for answer in ("" if a.dev == 8 else str(a.dev), name, ident):
        dtbhw.line(u, answer, sleep)
    dtbhw.keys(u, b"Y", sleep)
    t0 = time.time()
    log("run %d: %s,%s started; no contact for %d s" % (n, name, ident, a.wait))
    sleep(a.wait)
    text = ""
    for _ in range(6):
        text = dtbhw.screen(u)
        if "done" in text.lower() or "error" in text.lower() or "stopped" in text.lower():
            break
        log("run %d: not finished yet, another 20 s" % n)
        sleep(20)
    log("run %d screen:\n%s" % (n, "\n".join(lines(text))))
    r = {"run": n, "done": "done" in text.lower(), "error": "error" in text.lower(), "secs": round(time.time() - t0)}
    if not r["done"]:
        return r
    dtbhw.line(u, "new", sleep)
    dtbhw.line(u, '10 open15,%d,15,"v0":input#15,e,m$,t,s:print"val";e;m$:close15' % a.dev, sleep)
    dtbhw.line(u, "run", sleep)
    sleep(25)
    dtbhw.line(u, 'load"$",%d' % a.dev, sleep)
    sleep(8)
    dtbhw.line(u, "list", sleep)
    sleep(2)
    text = dtbhw.screen(u).lower()
    log("run %d after validate and directory:\n%s" % (n, "\n".join(lines(text))))
    r["valid"] = "val 0" in text.replace("  ", " ") or "val 0" in text
    r["name"] = name.lower() in text
    r["free"] = ("3160" if a.dev >= 10 else "664") + " blocks free" in text
    return r


def readall(u, a, log, sleep):
    dtbhw.line(u, "new", sleep)
    for x in (READALL81 if a.dev >= 10 else READALL):
        dtbhw.line(u, x.replace("%d", str(a.dev)) if "%d" in x else x, sleep)
    dtbhw.line(u, "run", sleep)
    log("readall: 683 U1 reads, no contact for %d s" % a.readall_wait)
    sleep(a.readall_wait)
    text = ""
    for _ in range(10):
        text = dtbhw.screen(u).lower()
        if re.search(r"^bad\s*\d", text, re.M):
            break
        sleep(30)
    log("readall screen:\n%s" % "\n".join(lines(text)))
    return {"finished": bool(re.search(r"^bad\s*\d", text, re.M)), "bad0": bool(re.search(r"^bad\s*0\s*$", text, re.M))}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--runs", type=int, default=1)
    ap.add_argument("--std", choices=sorted(dtbhw.MODES), default="ntsc")
    ap.add_argument("--dev", type=int, default=8, help="the drive: 8 is the 1541; 10 and up is taken for the 1581 (FNX)")
    ap.add_argument("--wait", type=int, default=75)
    ap.add_argument("--readall", action="store_true")
    ap.add_argument("--keep-going", action="store_true", help="a failed run does not end the series (a soak counts failures)")
    ap.add_argument("--readall-wait", type=int, default=200)
    ap.add_argument("--out", default=os.path.join(loadkit.ROOT, "build", "fmthw"))
    a = ap.parse_args(argv)
    if not os.environ.get("BREADBIN_ULTIMATE"):
        print(json.dumps({"error": "set BREADBIN_ULTIMATE"}))
        return 2
    if not os.path.exists(PRG):
        print(json.dumps({"error": "build %s first (make -f experiments/fmt/Makefile.fmt ../../build/fmtprg.prg)" % PRG}))
        return 2
    if " ultimate=" not in " " + os.environ.get("BREADBIN_LOCK_HELD", ""):
        lock = os.path.join(loadkit.ROOT, "tools", "with-lock")
        os.execv(lock, [lock, "-r", "ultimate", "--", sys.executable, os.path.abspath(__file__)]
                 + (argv if argv is not None else sys.argv[1:]))
    os.makedirs(a.out, exist_ok=True)
    path = os.path.join(a.out, "%s-%s.log" % (a.std, time.strftime("%Y%m%d-%H%M%S")))
    code, results, extra = 2, [], None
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
                code = 0
                for n in range(1, a.runs + 1):
                    r = one(u, n, a, log, sleep)
                    results.append(r)
                    log(json.dumps(r))
                    if not (r["done"] and r.get("valid") and r.get("name") and r.get("free")):
                        code = 1
                        if not a.keep_going:
                            break
                if a.readall and (code == 0 or a.keep_going):
                    extra = readall(u, a, log, sleep)
                    log(json.dumps(extra))
                    if not extra["bad0"]:
                        code = 1
            finally:
                if not loadkit.restore(u, saved, log, sleep):
                    code = 2
        except loadkit.Refused as e:
            log("REFUSED: %s" % e)
        except (ultimate.UltimateError, OSError) as e:
            log("HARNESS FAILED: %s" % e)
    print(json.dumps({"exit": code, "runs": results, "readall": extra, "log": os.path.relpath(path, loadkit.ROOT)}))
    return code


if __name__ == "__main__":
    sys.exit(main())
