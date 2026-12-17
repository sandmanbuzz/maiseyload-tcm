**MAISEYLOAD/TCM @BUILD@**

### World record: the fastest LOAD and SAVE on a stock C64 and 1541

No KERNAL loader and no cartridge on the public comparison table, or on our own cartridge bench, loads
or saves faster on a stock C64 and 1541. Only a specialized system beats it: Transwarp loads faster, but
needs its own encoded files and cannot save. Nobody in the general-purpose KERNAL loader department does.

A KERNAL LOAD and SAVE replacement: @RATIO@x the KERNAL's LOAD, @LOAD@ bytes a second in, @SAVE@ out
(DTB 1.1, 177 blocks). No cartridge, cable or ROM; files stay ordinary CBM DOS files.

**On the disk.** MAISEYLOAD/TCM is a small boot stage that fast-loads and installs the loader: about
10 s from LOAD to READY on a stock machine, against about 29 s for a plain KERNAL load.
MAISEYLOAD/HOOK is the same loader as one plain PRG, quicker on a JiffyDOS C64 and drive.
MANXLOAD/TCM keeps the screen on while it loads, and is a little slower. README reads README TEXT.

**Use.** LOAD"*",8,1, then RUN. Every LOAD and SAVE on device 8 goes through it after that.
RUN/STOP-RESTORE takes it out.

**Limits.** The 1541 must be device 8 and alone on the bus; anything else gets the KERNAL's own LOAD.
The screen blanks during transfers (except MANXLOAD on a LOAD). A SAVE is not read back. It lives in
RAM at $D000-$FFFF, $02A7-$02FF and $0334-$033B.

**Credits.** The read loop is derived from study and consultation of Loader by Krill, Copyright 2022
Gunnar Ruthenberg (BSD-3; the notice is in the README and the source). Shrydar stepping is Shrydar's
idea, by way of Krill. The boot stage's wire is Michael Steil's fastboot1541. Hoshi font: CC0. Our own
work: public domain; the test driver tools/vicetest.py: MIT (Konstantinos Patronas).

**Tested.** VICE (PAL, NTSC, stock and JiffyDOS ROMs) and a C64 Ultimate with a physical 1541. A 1571
or a 1581 gets the KERNAL's LOAD.

\* On a Drean (PAL-N) C64 the loader steps aside; LOAD and SAVE are the KERNAL's own.
