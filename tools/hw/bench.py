#!/usr/bin/env python3
"""The bench-state file: what the bench is declared to be, so a harness refuses to run on a bench that is not.

    python3 tools/hw/bench.py record [--disk 8=LABEL:SHA256]   # under the ultimate lock: take the declaration
    python3 tools/hw/bench.py check  [--disk 8=SHA256]         # what every harness does at start (check_machine)
    python3 tools/hw/bench.py show
    python3 tools/hw/bench.py own (--pid N | --container ID) --owner WHO [--note TEXT]   # a long-lived helper
    python3 tools/hw/bench.py disown (--pid N | --container ID)
    python3 tools/hw/bench.py census [--min_h 1]               # long-lived VICE, Xvfb, containers: whose, alive

One JSON file per machine: $BREADBIN_BENCH, default ~/.cache/breadbin/ultimate.bench.json (not in git: it is
the bench's, and both repositories' harnesses read it; not in the lock dir, which is tmpfs and would lose the
physical disks' declarations at a reboot). It holds the Ultimate's config items
below, each emulated drive (on, bus ID, type, mounted image), the physical disk in each physical drive (a label
and the sha256 of the image last written and pre-flighted onto it), and the lock holder that recorded it.
check compares the config and drives with the machine (REST) and refuses on any difference, a missing or
unreadable file, or no live ultimate hold (record needs one too: it is the owner's step, under the lock).
Every harness that drives the Ultimate checks at start: those through loadkit.check_machine, and clockhw,
stockload and preflight directly (bench_basic is stockload's helper). check_machine passes no --disk today: the physical disk is not checked by the harnesses, and a declaration's
age is not judged (record time and holder are in the file for a reader). The physical disk cannot be seen over REST: it is what the last
verified write declared (preflight.py is the live check), and --disk refuses when it is unknown or another.
The roster beside it (bench.owners.json) names an owner for each long-lived process and container on the bench
box: own/disown edit it (no lock needed), census joins it with what runs. A process is keyed by pid and start time,
so a reused pid is not mistaken for the owned one. census reports every x64sc, Xvfb and xvfb-run process and
every running container older than --min_h, as owned (alive), unowned, or owned but gone, and is refused (exit 1)
when anything is unowned or gone: the 2026-12-19 orphans (14 emulators, 43 h) would have shown on the first run.
Prints one JSON object; exit 0 ok, 1 refused, 2 harness failure."""
import argparse
import contextlib
import fcntl
import json
import os
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import loadkit  # noqa: E402

ITEMS = (loadkit.KERNALROM, loadkit.SOFTIEC, loadkit.BUSID, loadkit.SYSMODE, loadkit.CPUSPEED)
DRIVE_KEYS = ("enabled", "bus_id", "type", "image_file")


def lockdir():
    return os.environ.get("BREADBIN_LOCKDIR", "/tmp/breadbin-locks")


def path():
    return os.environ.get("BREADBIN_BENCH") or os.path.expanduser("~/.cache/breadbin/ultimate.bench.json")


def owners_path():
    return os.path.join(os.path.dirname(path()), "bench.owners.json")


def write_json(fn, obj):
    d = os.path.dirname(fn) or "."
    os.makedirs(d, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=d, prefix=os.path.basename(fn) + ".")
    try:
        with os.fdopen(fd, "w") as f:
            json.dump(obj, f, indent=1, sort_keys=True)
        os.chmod(tmp, 0o644)
        os.replace(tmp, fn)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(tmp)
        raise


@contextlib.contextmanager
def flocked(fn):
    """Serialise read-modify-write of fn (a .lock file beside it)."""
    os.makedirs(os.path.dirname(fn) or ".", exist_ok=True)
    with open(fn + ".lock", "a") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        yield


def held():
    """A live ultimate hold: this process runs under with-lock (BREADBIN_LOCK_HELD), the holder file is there,
    and the lock file is really locked (a holder file left by a killed with-lock is not a hold)."""
    no = loadkit.Refused("no live ultimate hold: run under tools/with-lock -r ultimate")
    if holder() is None or " ultimate=" not in " " + os.environ.get("BREADBIN_LOCK_HELD", ""):
        raise no
    try:
        with open(os.path.join(lockdir(), "ultimate.lock")) as f:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)      # taken: nobody holds it (closing releases it)
    except BlockingIOError:
        return
    except OSError:
        pass
    raise no


def holder():
    try:
        with open(os.path.join(lockdir(), "ultimate.holder")) as f:
            return f.read().strip() or None
    except OSError:
        return None


def observe(u):
    """What REST shows: {"config": {"category/item": value}, "drives": {name: {key: value}}}."""
    return {"config": {"/".join(i): loadkit.cfg_get(u, i) for i in ITEMS},
            "drives": {n: {k: d.get(k) for k in DRIVE_KEYS} for n, d in loadkit.drives(u).items()}}


def load():
    try:
        with open(path()) as f:
            st = json.load(f)
        if not isinstance(st, dict):
            raise ValueError("not a JSON object")
        return st
    except FileNotFoundError:
        raise loadkit.Refused("no bench-state file (%s): run tools/hw/bench.py record under the lock" % path())
    except (OSError, ValueError) as e:
        raise loadkit.Refused("bench-state file unreadable (%s): %s; the owner runs tools/hw/bench.py record "
                              "under the lock to rewrite it (physical disks are then re-declared with --disk)"
                              % (path(), e))


def record(u, disks=None):
    """Take the declaration. A corrupt old file is overwritten: its physical disks are lost (say them again)."""
    held()
    try:
        old = load() if os.path.exists(path()) else {}
    except loadkit.Refused:
        old = {}
    state = dict(observe(u), physical=dict(old.get("physical", {}), **(disks or {})), lock=holder(),
                 recorded=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
    write_json(path(), state)
    return state


# The roster: who owns each long-lived process and container.
TICK = os.sysconf("SC_CLK_TCK")
KINDS = ("x64sc", "Xvfb", "xvfb-run")


def proc(pid):
    """(comm, start ticks since boot) of a live pid, else None."""
    try:
        st = open("/proc/%d/stat" % int(pid)).read()
    except OSError:
        return None
    rest = st.rsplit(")", 1)[1].split()
    return st[st.index("(") + 1:st.rindex(")")], int(rest[19])


def in_container(pid):
    try:
        return "libpod" in open("/proc/%s/cgroup" % pid).read()
    except OSError:
        return False


def uptime():
    return float(open("/proc/uptime").read().split()[0])


def podman_running():
    """{full id: (name, started unix time)} of running containers; {} without podman."""
    try:
        r = subprocess.run(["podman", "ps", "--format", "json"], capture_output=True, text=True, timeout=30)
    except FileNotFoundError:
        return {}
    except (OSError, subprocess.TimeoutExpired) as e:
        raise RuntimeError("podman ps failed: %s" % e)
    if r.returncode:
        raise RuntimeError("podman ps exited %d: %s" % (r.returncode, r.stderr.strip()[:200]))
    out = r.stdout
    return {c["Id"]: ((c.get("Names") or ["?"])[0], int(c.get("StartedAt") or 0)) for c in json.loads(out or "[]")}


def owners():
    try:
        with open(owners_path()) as f:
            ro = json.load(f)
        if not isinstance(ro, dict):
            raise ValueError("not a JSON object")
        return ro
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as e:
        raise loadkit.Refused("roster unreadable (%s): %s; fix or delete it, then own each helper again"
                              % (owners_path(), e))


def key(pid=None, container=None, running=None):
    if pid is not None:
        p = proc(pid)
        if p is None:
            raise loadkit.Refused("no process %s" % pid)
        return "pid:%d:%d" % (int(pid), p[1])
    ids = [i for i in (running if running is not None else podman_running()) if i.startswith(container)]
    if len(ids) != 1:
        raise loadkit.Refused("container %s matches %d running containers" % (container, len(ids)))
    return "ctr:" + ids[0]


def own(owner, what="", **k):
    kk = key(**k)
    with flocked(owners_path()):
        ro = owners()
        ro[kk] = {"owner": owner, "what": what, "since": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
        write_json(owners_path(), ro)
    return kk


def disown(**k):
    if k.get("pid") is None and not k.get("container"):
        raise loadkit.Refused("disown takes a pid or a container id")
    with flocked(owners_path()):
        ro = owners()
        if k.get("pid") is not None:     # the process may be gone already: drop every entry for that pid
            gone = [x for x in ro if x.startswith("pid:%d:" % int(k["pid"]))]
        else:
            gone = [x for x in ro if x.startswith("ctr:" + k["container"])]
        for x in gone:
            del ro[x]
        write_json(owners_path(), ro)
    return gone


def census(min_h=1.0, kinds=KINDS, running=None):
    """{"owned": [...], "unowned": [...], "gone": [...]}: long-lived helpers joined with the roster."""
    ro, up, now = owners(), uptime(), time.time()
    running = podman_running() if running is None else running
    seen, unowned = set(), []
    for d in os.listdir("/proc"):
        p = d.isdigit() and proc(d)
        if not p or p[0] not in kinds:
            continue
        if in_container(d):          # its container is counted (and owned or not) below
            continue
        k, age = "pid:%s:%d" % (d, p[1]), (up - p[1] / TICK) / 3600
        if k in ro:
            seen.add(k)
        elif age >= min_h:
            unowned.append({"pid": int(d), "comm": p[0], "age_h": round(age, 1)})
    for cid, (name, t0) in running.items():
        age = (now - t0) / 3600
        if "ctr:" + cid in ro:
            seen.add("ctr:" + cid)
        elif age >= min_h:
            unowned.append({"container": cid[:12], "name": name, "age_h": round(age, 1)})
    for k in ro:                     # an owned pid of another kind (a watcher) is alive if its start time matches
        if k.startswith("pid:"):
            _, pid, t = k.split(":")
            if (proc(pid) or (0, -1))[1] == int(t):
                seen.add(k)
    owned = [dict(ro[k], id=k) for k in sorted(seen)]
    gone = [dict(ro[k], id=k) for k in sorted(set(ro) - seen)]
    return {"owned": owned, "unowned": unowned, "gone": gone}


def check(u, need=None):
    """Refuse (loadkit.Refused) unless the machine is the declared bench. need: {"8": sha256} of the disk the
    run needs in that physical drive."""
    held()
    want, now, why = load(), observe(u), []
    for item, v in want.get("config", {}).items():
        if now["config"].get(item) != v:
            why.append("%s is %r, declared %r" % (item, now["config"].get(item), v))
    for n in sorted(set(want.get("drives", {})) | set(now["drives"])):
        w, g = want.get("drives", {}).get(n), now["drives"].get(n)
        if w != g:
            why.append("drive %s is %s, declared %s" % (n, g, w))
    for dev, sha in (need or {}).items():
        got = want.get("physical", {}).get(dev, {}).get("sha256")
        if got != sha:
            why.append("physical drive %s holds %s, the run needs %s" % (dev, got or "an unknown disk", sha))
    if why:
        raise loadkit.Refused("bench is not as declared in %s: %s (put it back; if the change is intended, the "
                              "owner runs tools/hw/bench.py record under the lock)" % (path(), "; ".join(why)))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("what", choices=("record", "check", "show", "own", "disown", "census"))
    ap.add_argument("--disk", action="append", default=[], help="record: DEV=LABEL:SHA256; check: DEV=SHA256")
    ap.add_argument("--pid", type=int)
    ap.add_argument("--container")
    ap.add_argument("--owner")
    ap.add_argument("--note", dest="note", default="", help="own: what it is")
    ap.add_argument("--min_h", type=float, default=1.0)
    a = ap.parse_args(argv)
    try:
        if a.what == "show":
            print(json.dumps(load()))
            return 0
        if a.what in ("own", "disown"):
            if (a.pid is None) == (a.container is None) or (a.what == "own" and not a.owner):
                print(json.dumps({"ok": False, "error": "%s takes one of --pid, --container%s" % (
                    a.what, " and --owner" if a.what == "own" else "")}))
                return 2
            k = {"pid": a.pid} if a.pid is not None else {"container": a.container}
            r = own(a.owner, a.note, **k) if a.what == "own" else disown(**k)
            print(json.dumps({"ok": True, a.what: r, "file": owners_path()}))
            return 0
        if a.what == "census":
            c = census(a.min_h)
            ok = not c["unowned"] and not c["gone"]
            print(json.dumps(dict(c, ok=ok, owned=len(c["owned"]))))
            return 0 if ok else 1
        import ultimate
        u = ultimate.Ultimate.from_env()
        if a.what == "record":
            disks = {}
            for d in a.disk:
                dev, _, v = d.partition("=")
                label, _, sha = v.rpartition(":")
                disks[dev] = {"label": label, "sha256": sha}
            record(u, disks)
        else:
            check(u, dict(d.partition("=")[::2] for d in a.disk))
        print(json.dumps({"ok": True, "file": path()}))
        return 0
    except loadkit.Refused as e:
        print(json.dumps({"ok": False, "refused": str(e)}))
        return 1
    except Exception as e:             # noqa: BLE001 - a harness failure is never a pass
        print(json.dumps({"ok": False, "error": "%s: %s" % (type(e).__name__, e)}))
        return 2


if __name__ == "__main__":
    sys.exit(main())
