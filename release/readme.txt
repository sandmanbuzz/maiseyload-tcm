Trotting Cat Manor presents
@NAME@
World record KERNAL fastloader
@BUILD@

@RATIO@ times the KERNAL's own LOAD.
@LOAD@ bytes a second in. @SAVE@ out.
Measured with JiffyDOS ROMs; needs
none. No cart, no cable, no ROM, no
special files. One PRG.

Faster than every cartridge we could
find. The one thing that loads faster
(Transwarp) needs its own file format
and has no SAVE.
We break both records: LOAD by a mile
and SAVE by a hair.

---------------------------------------
How to use it

LOAD"*",8,1 and RUN. That's all.


Every LOAD and SAVE on device 8 goes
through at full speed from now on,
from BASIC or from any program that
calls the KERNAL. Files are just files:
nothing to convert.

LOAD"*",8,1 will always mean the first
file on the disk, just like you expect.

"$" delivers your directory with no
funny business. It won't try to go
fast. It'll go safe.

RUN/STOP-RESTORE turns it off. LOAD it
and RUN it again to put it back.

@ONFILE@:
It's the same loader with the screen
left on while it works. It's slower:
badlines and sprites cost cycles. It
still blanks while saving.



What it needs, what it doesn't do

- A 1541 as device 8, as the only drive
  A 1571 or 1581 as device 8, a second
  drive or a printer on the bus goes at
  normal speed. Other devices are
  untested but likely to do the same.
- The screen blanks during a LOAD
  (not with @ONFILE@)
  and whenever you SAVE. IRQs and music
  pause until it is done.
- A SAVE is not read back. VERIFY it if
  it matters.
- RUN/STOP during a SAVE leaves an
  unclosed file. Validate your disk:
  OPEN15,8,15,"V":CLOSE15 to close it
  cleanly.
- It lives in the RAM under I/O and
  KERNAL ROM ($D000-$FFFF), at $02A7-
  $02FF and $0334-$033B. After any
  program that uses that RAM, hit
  RUN/STOP-RESTORE (or reset) and then
  re-run the loader.

Credits

Code, disk, text: Trotting Cat Manor
Our work is dedicated to the public
domain.

The drive's read loop uses the cycle
timing of Krill's loader (v194), with
our own decode tables and output. We
studied his loader to make ours.
The half-step between tracks is
Shrydar's idea (Shrydar stepping, by
way of Krill). The boot stage's two-bit
wire is Michael Steil's fastboot1541.

Read loop derived from study and
consultation of Loader by
Krill which is copyright 2022 Gunnar
Ruthenberg, under the licence below.
@KRILL@

Note: that license doesn't apply to
@NAME@ itself, only
the material we learned kung fu from.
Greets to: Krill, Shrydar,
Obliterator918, FLT, Triad, ESI, TCC,
Elk, everyone who made the C64 scene


...and to everyone who ever waited for
a 1541.

---------------------------------------

* On a Drean (PAL-N) C64 the loader
  steps aside: LOAD and SAVE are the
  KERNAL's own.










Afterword
---------------------------------------
This loader is in memory of:
Mouse, the cat that raised a child from
the moment of her birth.
Pending, his brother, who carried on
without him and defined what it means
to trot.
Kitten, the sweet one, taken before her
time.

and to Maisey: the very last to go.



@NAME@ was created by a
rigorous software engineering practice
involving large language model use.
It's not slop. It's weeks of effort by
a human with decades of experience.
It's proof that programming and
engineering aren't always the same
thing, even though they often are.

I hope you enjoy it for years to come.