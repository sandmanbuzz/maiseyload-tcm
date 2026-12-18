#!/usr/bin/env python3
"""Idle REST soak (timeout ledger gap 4): does the Ultimate drop REST calls with nothing else going on?

One GET /v1/version every --every seconds for --hours. Each probe takes the ultimate lock for itself
(tools/with-lock -r ultimate -t 5 -R 30) and is skipped when someone else holds it, so the machine is
idle whenever a probe runs and nobody's run waits more than one probe. No DMA, no C64 or drive contact.

    tools/hw/restsoak.py soak DIR/calls.jsonl --hours 4 --every 30
    tools/hw/restsoak.py summary DIR/calls.jsonl
    tools/hw/restsoak.py loaded DIR/loaded.jsonl --every 2 --rounds 3 -- CMD...

`loaded` holds the ultimate lock for the whole run, runs CMD --rounds times (the load: a read-only
hardware job such as `preflight.py check`, which takes no lock of its own under ours) and probes
/v1/version every --every seconds alongside it from a thread. The call log gets CMD's own REST calls
too; each round's exit code is a {"round": ...} line. Still no DMA from the probes.

Each probe is one line of the call log (BREADBIN_ULTIMATE_CALLLOG, see tools/ultimate.py): time, ms,
status, or the error and what a follow-up /v1/version said. `soak` ends with the summary, one JSON line:
probes, answered, failed, skipped (lock busy), ms p50/p99/max, and every failure.
"""
import argparse
import json
import os
import subprocess
import sys
import time

HW = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HW))
sys.path.insert(0, os.path.join(ROOT, "tools"))


def probe():
    import ultimate
    try:
        ultimate.Ultimate.from_env().version()
        return 0
    except ultimate.UltimateError:
        return 1                    # the call log has the details


def summary(path):
    recs = []
    if os.path.exists(path):
        with open(path) as f:
            recs = [json.loads(l) for l in f if l.strip()]
    probes = [r for r in recs if r.get("path") == "/v1/version"]
    ok = sorted(r["ms"] for r in probes if r.get("status") == 200)
    bad = [r for r in probes if r.get("status") != 200]
    skipped = sum(1 for r in recs if r.get("skipped"))
    other = [r for r in recs if "path" in r and r["path"] != "/v1/version"]
    rounds = [r["rc"] for r in recs if "round" in r]
    q = lambda p: ok[min(len(ok) - 1, int(p * len(ok)))] if ok else None
    return {"probes": len(probes), "answered": len(ok), "failed": len(bad), "skipped": skipped,
            "ms_p50": q(0.5), "ms_p99": q(0.99), "ms_max": ok[-1] if ok else None,
            "slow_over_1s": sum(1 for m in ok if m > 1000), "failures": bad[:20],
            "other_calls": len(other), "other_failed": [r for r in other if r.get("status") != 200][:20],
            "rounds_rc": rounds,
            "first": recs[0]["t"] if recs else None, "last": recs[-1]["t"] if recs else None}


def soak(a):
    env = dict(os.environ, BREADBIN_ULTIMATE_CALLLOG=os.path.abspath(a.log))
    lock = os.path.join(ROOT, "tools", "with-lock")
    end = time.time() + a.hours * 3600
    while True:
        t0 = time.time()
        rc = subprocess.call([lock, "-r", "ultimate", "-t", "5", "-R", "30", "--",
                              sys.executable, os.path.abspath(__file__), "probe"],
                             env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        if rc == 75:                # lock busy: someone is using the machine; not idle, so no probe
            with open(a.log, "a") as f:
                f.write(json.dumps({"t": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "skipped": True}) + "\n")
        if time.time() + a.every > end:
            break
        time.sleep(max(0.0, a.every - (time.time() - t0)))
    print(json.dumps(summary(a.log)))
    return 0


def loaded(a, cmd):
    import threading
    if " ultimate=" not in " " + os.environ.get("BREADBIN_LOCK_HELD", ""):
        lock = os.path.join(ROOT, "tools", "with-lock")
        os.execv(lock, [lock, "-r", "ultimate", "--", sys.executable, os.path.abspath(__file__)] + sys.argv[1:])
    os.environ["BREADBIN_ULTIMATE_CALLLOG"] = os.path.abspath(a.log)
    stop = threading.Event()

    def probes():
        while not stop.wait(a.every):
            probe()
    th = threading.Thread(target=probes, daemon=True)
    th.start()
    stamp = lambda: time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    try:
        for r in range(a.rounds):
            rc = subprocess.call(cmd)
            with open(a.log, "a") as f:
                f.write(json.dumps({"t": stamp(), "round": r, "rc": rc}) + "\n")
    finally:
        stop.set()
        th.join(10)
    print(json.dumps(summary(a.log)))
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    argv = sys.argv[1:] if argv is None else argv
    cmd = argv[argv.index("--") + 1:] if "--" in argv else []
    argv = argv[:argv.index("--")] if "--" in argv else argv
    ap.add_argument("what", choices=("soak", "summary", "probe", "loaded"))
    ap.add_argument("log", nargs="?")
    ap.add_argument("--hours", type=float, default=4)
    ap.add_argument("--every", type=float, default=30)
    ap.add_argument("--rounds", type=int, default=1)
    a = ap.parse_intermixed_args(argv)
    if a.what == "probe":
        return probe()
    if not a.log:
        ap.error("a log path is needed")
    if a.what == "summary":
        print(json.dumps(summary(a.log)))
        return 0
    if a.what == "loaded":
        if not cmd:
            ap.error("loaded needs -- CMD")
        return loaded(a, cmd)
    return soak(a)


if __name__ == "__main__":
    sys.exit(main())
