"""Read a drive's memory with M-R from BASIC (JiffyDOS or stock host) into a file: for a SCRATCH disassembly or a
diff against a ROM image; never commit a dump of a proprietary ROM.

    BREADBIN_ULTIMATE=host tools/with-lock -r ultimate -- python3 tools/hw/romdump.py --out FILE [--dev 10] [--start 0x8000] [--len 0x8000]

The bytes are POKEd into C64 RAM at $4000.. (at most $8000 of them), then read by DMA once the program has set the done
flag at $033C: no DMA while the bus is in use, so the wait is a fixed time first (about 3.2 ms a byte).
"""
import argparse
import time

from bench_basic import feed, screen, u
import loadkit

ap = argparse.ArgumentParser()
ap.add_argument("--out", required=True)
ap.add_argument("--dev", type=int, default=10)
ap.add_argument("--start", type=lambda s: int(s, 0), default=0x8000)
ap.add_argument("--len", type=lambda s: int(s, 0), default=0x8000)
a = ap.parse_args()
nch = a.len // 128
saved = loadkit.snapshot(u)
try:
    loadkit.quiet_bus(u, print, time.sleep)
    u.reset()
    time.sleep(6)
    feed("1poke55,0:poke56,64:clr:poke828,0:open15,%d,15\n" % a.dev)
    feed("2forn=0to%d:ifnand127goto4\n" % (nch * 128 - 1))
    feed("3d=%d+n:h=int(d/256):print#15,\"m-r\"chr$(d-h*256)chr$(h)chr$(128)\n" % a.start)
    feed("4get#15,a$:poke16384+n,asc(a$+chr$(0)):next\n")
    feed("5poke828,1:close15\nrun\n")
    t0 = time.time()
    time.sleep(a.len * 0.02 + 20)
    for _ in range(60):
        if u.readmem(0x033C, 1)[0] == 1:
            break
        time.sleep(10)
    else:
        print("TIMEOUT", screen())
        raise SystemExit(1)
    data = u.readmem(0x4000, a.len)
    open(a.out, "wb").write(data)
    print('{"bytes": %d, "secs": %d}' % (len(data), time.time() - t0))
finally:
    loadkit.restore(u, saved, print, time.sleep)
