#!/usr/bin/env python3
"""The loader's test gate: every unittest class in the repo's tracked test_*.py, one container each.

    tools/ci/gate.py --out DIR [--jobs 20] [--timeout 2400] [--only RE] [--skip RE] [--list]

Each class runs as `tools/ci/run.sh test-only T=module.Class`; run.sh takes its own VICE slot, so
--jobs only bounds how many wait at once. Logs go to DIR/<module.Class>.log, one row per class to
DIR/gate.tsv (status, seconds, tests run, class), and the answer is one JSON line on stdout:
counts, wall time, and the classes that failed or timed out. Exit 0 when every class passed.
Discovery is textual (`class Name(` at column 0 in a tracked test_*.py), so a branch's new test
files join the gate without a list to keep; --skip takes out what a reason says should not run.
Example: tools/ci/gate.py --out /tmp/gate-c845095 --skip 'Lab|Stress'"""
import argparse, json, os, re, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def classes():
    files = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.split()
    out = []
    for f in sorted(files):
        if not re.search(r"(^|/)test_[^/]*\.py$", f):
            continue
        mod = f[:-3].replace("/", ".")
        with open(os.path.join(ROOT, f)) as fh:
            out += ["%s.%s" % (mod, m.group(1)) for m in re.finditer(r"^class (\w+)\(", fh.read(), re.M)]
    return out


def one(spec, out, timeout):
    log = os.path.join(out, spec + ".log")
    t0 = time.time()
    with open(log, "w") as fh:
        try:
            rc = subprocess.run(["tools/ci/run.sh", "test-only", "T=" + spec], cwd=ROOT, stdout=fh,
                                stderr=subprocess.STDOUT, timeout=timeout).returncode
            status = "pass" if rc == 0 else "fail"
        except subprocess.TimeoutExpired:
            status = "timeout"                       # run.sh's container is --rm --init: it goes with it
    secs = time.time() - t0
    text = open(log, errors="replace").read()
    m = re.findall(r"^Ran (\d+) tests?", text, re.M)
    if status == "pass" and m and m[-1] == "0":
        status = "empty"                             # a class with no test methods (a base or helper)
    return spec, status, round(secs), m[-1] if m else "?"


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", required=True)
    ap.add_argument("--jobs", type=int, default=20)
    ap.add_argument("--timeout", type=int, default=2400, help="seconds per class, slot wait included")
    ap.add_argument("--only", default="", help="regex: run only matching classes")
    ap.add_argument("--skip", default="", help="regex: leave out matching classes")
    ap.add_argument("--list", action="store_true", help="print the classes and stop")
    a = ap.parse_args()
    specs = [s for s in classes() if (not a.only or re.search(a.only, s)) and not (a.skip and re.search(a.skip, s))]
    if a.list:
        print(json.dumps({"classes": len(specs), "specs": specs}))
        return 0
    os.makedirs(a.out, exist_ok=True)
    tip = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    t0 = time.time()
    with ThreadPoolExecutor(a.jobs) as ex, open(os.path.join(a.out, "gate.tsv"), "w") as tsv:
        tsv.write("# tip %s, %d classes, skip %r only %r\n" % (tip, len(specs), a.skip, a.only))
        rows = []
        for row in ex.map(lambda s: one(s, a.out, a.timeout), specs):
            rows.append(row)
            tsv.write("%s\t%d\t%s\t%s\n" % (row[1], row[2], row[3], row[0]))
            tsv.flush()
    bad = [r for r in rows if r[1] not in ("pass", "empty")]
    count = lambda st: sum(1 for r in rows if r[1] == st)
    print(json.dumps({"tip": tip, "classes": len(rows), "pass": count("pass"), "empty": count("empty"),
                      "fail": count("fail"), "timeout": count("timeout"), "wall_s": round(time.time() - t0),
                      "slowest": sorted(rows, key=lambda r: -r[2])[0][:3] if rows else None,
                      "bad": [r[0] + ":" + r[1] for r in bad][:40]}))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
