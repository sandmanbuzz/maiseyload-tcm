"""Probe a drive from BASIC: UI answer on `dev`, then soft-renumber it with U0> to `new` and UI again on the new number.

    BREADBIN_ULTIMATE=host tools/with-lock -r ultimate -- python3 tools/hw/probe81.py [dev [new]]

Prints the screen. The renumber is soft (lost at drive reset); restore() leaves the machine as found.
"""
import sys
import time

from bench_basic import feed, screen, u
import loadkit

dev = int(sys.argv[1]) if len(sys.argv) > 1 else 10
new = int(sys.argv[2]) if len(sys.argv) > 2 else 9
saved = loadkit.snapshot(u)
try:
    loadkit.quiet_bus(u, print, time.sleep)
    u.reset()
    time.sleep(6)
    # BASIC input lines are 80 characters at most: keep each short
    feed(f'1open15,{dev},15,"ui":input#15,a,b$,c,d:printa;b$;c;d\n')
    feed(f'2print#15,"u0>"chr$({new}):close15:print"u0 sent"\n')
    feed(f'3open15,{dev},15:input#15,a,b$:print"old:";a;b$:close15\n')
    feed(f'4open15,{new},15,"ui":input#15,a,b$,c,d:printa;b$;c;d\n')
    feed('5close15:print"done"\nrun\n')
    time.sleep(70)
    print(screen())
finally:
    loadkit.restore(u, saved, print, time.sleep)
