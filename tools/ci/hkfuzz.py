#!/usr/bin/env python3
"""Run experiments/gcr/test_hkfuzz.py over many seeds, --jobs containers at once (each takes one VICE slot).

    tools/ci/hkfuzz.py --first 1 --count 56 --jobs 24 --reloads 12 --out DIR [--jiffy ~/.cache/breadbin-ci/jiffy]

Each seed's ROM mix (stock, JiffyDOS both, JiffyDOS KERNAL only, JiffyDOS drive only) is drawn from the seed
when --jiffy is given, else stock. One log per seed in DIR (seed_N.log); prints one JSON line: seeds run,
passed, failed seeds with their mix and the hammer's verdict line, and the wall time."""
import argparse
import concurrent.futures as cf
import json
import os
import random
import re
import subprocess
import time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
MIXES = ("stock", "both", "kernel", "drive")


def one(seed, a):
    mix = random.Random(seed ^ 0x5eed).choice(MIXES) if a.jiffy else "stock"
    env = dict(os.environ, BREADBIN_FUZZ_SEED="%d:%d" % (seed, a.reloads) + (":ff:on" if a.on else ""))
    env.pop("BREADBIN_CI_JIFFY", None)
    if mix != "stock":
        env.update(BREADBIN_CI_JIFFY=a.jiffy, BREADBIN_CI_JIFFY_PARTS=mix)
    log = os.path.join(a.out, "seed_%d.log" % seed)
    t0 = time.time()
    with open(log, "w") as f:
        f.write("mix %s\n" % mix)
        f.flush()
        rc = subprocess.call([os.path.join(ROOT, "tools", "ci", "run.sh"), "test-only",
                              "T=experiments.gcr.test_hkfuzz.Fuzz"], cwd=ROOT, env=env, stdout=f, stderr=subprocess.STDOUT)
    text = open(log, errors="replace").read()
    ok = rc == 0 and re.search(r"^OK", text, re.M) is not None
    verdict = re.findall(r"^hkhammer Fuzz: .*$|^hkfuzz seed \d+: .*$|^(?:AssertionError|TimeoutError).*$", text, re.M)
    return {"seed": seed, "mix": mix, "ok": ok, "rc": rc, "secs": round(time.time() - t0), "lines": verdict[-3:]}


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--first", type=int, default=1)
    ap.add_argument("--count", type=int, default=24)
    ap.add_argument("--jobs", type=int, default=6)
    ap.add_argument("--reloads", type=int, default=12)
    ap.add_argument("--jiffy", default="")
    ap.add_argument("--on", action="store_true", help="fuzz the screen-on hook build")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    a.jiffy = os.path.expanduser(a.jiffy)
    os.makedirs(a.out, exist_ok=True)
    t0 = time.time()
    with cf.ThreadPoolExecutor(a.jobs) as ex:
        res = list(ex.map(lambda s: one(s, a), range(a.first, a.first + a.count)))
    with open(os.path.join(a.out, "results.jsonl"), "w") as f:
        for r in res:
            f.write(json.dumps(r) + "\n")
    bad = [r for r in res if not r["ok"]]
    print(json.dumps({"seeds": len(res), "passed": len(res) - len(bad), "failed": bad[:20],
                      "mixes": {m: sum(1 for r in res if r["mix"] == m) for m in MIXES},
                      "wall_s": round(time.time() - t0)}))
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
