# The loader release

How the first release disk is built, what it holds, and what is left before it ships. This is breadbox's
`docs/design/plan-0.2.md` section 9 brought into the loader repo, with what was done since.

## Who does what

The triage thread runs the ship gates up to a signed tag: the 1581 cut, a hater review of the hook diff,
the full sharded suite, the tag. The release thread owns everything after the tag: this disk, the README
and its typer, the directory art, branding, and the leaderboard submission (owner and coordinator,
2026-12-15).

## What ships

- **1541 only.** The hook declines a 1581 (status 12) and the KERNAL's own LOAD runs.
- **Device 8 alone on the bus.** Silencers are not in the hook; on a mixed bus the probe declines and the
  ROM path runs. The README says so beside the number.
- **The claim figure is screen off, REU off.** The hook blanks the screen during a transfer (the allowed
  exception for the stock-KERNAL loader). The claim run is DTB 1.1 on the tagged PRG, 0 bad bytes, with the
  **stock KERNAL and the stock 1541 DOS ROM** (the bench's usual JiffyDOS ROMs swapped out, as the README
  says "stock C64, stock 1541" and the public table is stock); its figures replace 8,174 and 3,079 (measured
  on `ef4b1fd`) everywhere. If the run cannot be stock, the README's line changes instead.
- **The figures** (owner, 2026-12-15). The headline is DTB's: it has not dropped below 8,000 B/s in our
  samples (DTB times in tenths of a second, about 1.8% a tick at 5.6 s), so "8K" stands. The multiple over
  the KERNAL's LOAD ("a 20x is a 20x") is the headline's headline. A higher-precision end-to-end hardware
  measurement goes in the repo as evidence (the loader thread's); if user-facing end-to-end runs do not hold,
  the README rests on the DTB figures alone. Marginal 40-year-old media may come in under; that is not ours.
- **"Stock", not "vintage"** (owner, 2026-12-15). The README keeps "STOCK C64, STOCK 1541" with figures
  from a C64 Ultimate: it is a stock C64 configuration Commodore sells now, and the 1541 is stock for its
  period. Nothing on the disk claims a vintage C64; add no claim beyond "stock".
- **Pushed unsquashed** (owner, 2026-12-16), to the mirror `github.com/sandmanbuzz/maiseyload-tcm`. When the
  loader goes out it goes with its full history, every
  step visible as evidence for the record claim: no squash, no rewrite. The owner decides when. One local
  squash came before this decision (3499450, the hater fixes); its three original commits are kept on the
  branch `release/pkg-presquash` so they can go out too.
- **The standalone LD/LD2** and the installer and crunching of `loader-packaging.md` are not in this release.

## The disk

`tools/reldisk.py` writes it; `tools/test_reldisk.py` checks the bytes and `tests/test_release_vice.py`
runs it in VICE. In directory order:

| entry | type | what |
|---|---|---|
| `MAISEYLOAD/TCM` | PRG | the boot stage (`release/stage.s`, 3 blocks). First, so `LOAD"*",8,1` and `RUN` fast-loads the hook and installs it ("The boot stage"). |
| `MAISEYLOAD/HOOK` | PRG | the hook (RES, BST), at interleave 13; also loadable with the KERNAL: `LOAD"MAISEYLOAD/HOOK",8,1` and `RUN` |
| `MANXLOAD/TCM` | PRG | the screen-on build (`ldtool.py --hook --screen-on`), loaded by the KERNAL |
| `MANX: SCREEN ON` | DEL< | what the line above is, for a reader of the directory alone |
| `BUILD ...` | DEL< | the build line: version and short hash |
| `README` | PRG | our typer (`release/typer.s`) |
| `README TEXT` | SEQ | the story (`release/readme.txt`) |
| art lines | DEL< | the directory art, one entry a line, `{xx}` for graphics bytes |

The name is the owner's, committed 2026-12-15: `MAISEYLOAD/TCM`; the stage takes it and the hook PRG is
`MAISEYLOAD/HOOK` (owner, 2026-12-16). The -ON file is `MANXLOAD/TCM` (owner, 2026-12-16:
Maisey is a tuxedo Manx, no tail). The name alone does not say it is the screen-on build, so a DEL line
under it does (`--on-note`; its wording is a working choice). Names are at most 16 PETSCII
bytes; `reldisk.pet` refuses lower case and the ASCII characters PETSCII draws as other glyphs.

```sh
python3 tools/reldisk.py --out build/release.d64 --name MAISEYLOAD --file MAISEYLOAD/TCM \
    --prg <tagged hook PRG> --hook-file MAISEYLOAD/HOOK --on-file MANXLOAD/TCM --on-prg <tagged -ON PRG> --on-note "MANX: SCREEN ON" \
    --build "BUILD <hash>" --typer --story --ratio <x> --load <B/s> --save <B/s> --art art.txt
```

Give `--prg` and `--on-prg` for the shipped disk: without them reldisk builds both from the working tree,
which need not be the tag the claim was measured on. The stage is built with the disk (it holds the hook's
track and sector, block count and XOR), from `release/stage.s` in the tree; `--hook-file` is the default,
`--no-stage` puts the hook first as before.

`--ratio`, `--load` and `--save` have no default, so a disk cannot be built with stale figures.

## The screen-on build

Design A of `fast2.md`, "A screen-on build": the non-RES hook (the ATN-paced send, which bad lines only
slow) with the screen and sprites left as they are during a LOAD (`SCRON`). In VICE the file phase is
7.38 s (about 6,090 B/s) against 6.55 s blanked (`HookOn`). Those figures are from a TEST+BENCH build
(BENCH drops the SAVE code, so the layout differs). The product -ON PRG itself is checked for the fast path
in `tests/test_release_vice.py` (`rst` 0 and every block taken on a reload), not timed. Not run: the -ON
build under NTSC (only `HookNtsc`, the blanked build, is), and the -ON build on hardware.

A SAVE still blanks. With the screen on, the SAVE fell back to the ROM's at the first byte, since `sv.s`'s
send lost its raster guard in `5b17dd3` (`HookSaveOn`). Blanking during SAVE is inside the owner's
exception, so the -ON build blanks for SAVE only. A screen-on SAVE is design B's work, not this release's.
The RES hook and the plain `--no-res` hook are byte-identical to the tree before `SCRON`.

## README and typer

- The story is a SEQ file (P1), upper case, at most 39 columns a line (a 40th wraps the cursor and the CR
  after it leaves a blank line). `@KEY@` fields come from the build's parameters.
- **Credits.** Krill (the read loop and the send's shape) and Shrydar (the half-step between tracks, by way
  of Krill's loader) are the outside work in the hook PRG; Michael Steil's `fastboot1541` wire is in the
  boot stage, the disk's first file (credited in `release/stage.s`; the README's credits do not say so yet:
  the release owner's).
  The memory line lists what the hook holds: $D000-$FFFF under I/O and the KERNAL, $02A7-$02FF, $0334-$033B.
- **Krill's notice.** The hook's drive code carries Krill's read loop (`krloop.inc`, BSD-3). Condition 2
  asks for the notice in the binary's documentation, so `reldisk.story` writes the whole notice from
  `krloop.inc` into the README, after the owner's lead-in (2026-12-16): "READ LOOP DERIVED FROM LOADER BY /
  KRILL WHICH IS COPYRIGHT 2022 GUNNAR / RUTHENBERG, ...", the break after BY deliberate (the notice, without
  "Loader by Krill" reading as the whole loader's name). The public-domain line covers our own work only.
- The typer is ours (P2): KERNAL calls only, so it works with or without the hook; 23 lines a page, a key
  turns the page, SHIFT types at full speed, RUN/STOP leaves.

## The boot stage

In the release (owner, 2026-12-16): the disk's first file, `MAISEYLOAD/TCM`, is a stage the KERNAL loads,
which pulls the 44-block hook PRG (`MAISEYLOAD/HOOK`, interleave 13, behind it) over `fastboot1541`'s two-bit
wire and starts its installer. The -ON build stays the plain hook, KERNAL-loaded.

**What it is.** `release/stage.s`, 651 bytes (3 blocks; two would need 508, so not chased): lane D's stage
(`experiments/gcr/ldb.s`, fast2.md "First stage (lane D)") cut down for this one payload, in production
form. The timed code (the C64's `r1`, `r2` to `rts`; the whole 149-byte drive part) is byte-identical to the
spike's, but one byte: the NTSC patch site `rbd` is `BIT $EA` (was `BIT $00`; the same 3 cycles, and NTSC
still patches it to `NOP NOP`). `reldisk.stage_prg` assembles it with the disk, from the hook's chain: its
first track and sector, block count, the data's XOR, the end (BASIC's `$2D-$32` as a `LOAD` of the hook leaves
them) and the fallback's file name. The hook's BASIC stub is `10 SYS2061`, so the stage's `JMP 2061` runs
the installer, whose RTS returns through the stage's SYS to READY. `ldb.s` and `ldboot.py` are back to
7471faf: lane D's standalone d64 (`ldboot.py --blocks 120`) is byte-identical (sha256 e9283ee8...6eb5291
before and after).

**`FLAG` (`$03FF`) at the installer's entry:** 0 the wire; 1 the fallback (the KERNAL's `LOAD"MAISEYLOAD/HOOK",8,1`);
2 ILOAD hooked (the hook resident, a cartridge): that `LOAD` at once. A failed fallback: NEW and READY.

**Measured** (VICE in the container, warp, screen on, emulated seconds from the first `LOAD` to READY after
the install, less VICE's typing of `RUN`; `experiments/gcr/test_hkboot.py`, stage as committed, tip 0567be6).
Plain: `LOAD"MAISEYLOAD/HOOK",8,1` and `RUN` on the release disk.

| ROMs | today (hook first) | staged | plain hook |
|---|---|---|---|
| stock, PAL | 29.25 | 9.83 (2.98x) | 29.06 |
| stock, NTSC | 29.01 | 9.83 (2.95x) | 29.08 |
| JiffyDOS KERNAL, stock drive, PAL | 29.11 | 10.04 (2.90x) | 29.09 |
| stock KERNAL, JiffyDOS drive, PAL | 22.98 | 8.67 (2.65x) | 23.81 |
| stock KERNAL, JiffyDOS drive, NTSC | 22.95 | 8.67 (2.65x) | 23.81 |
| JiffyDOS both, PAL | 5.51 | 7.46 | 6.92 |
| JiffyDOS both, NTSC | 5.51 | 7.47 | 6.90 |
| stock, PAL-N (Drean) | | 9.84 | |
| stock, old NTSC VIC (6567R56A) | | 9.85 | |

Stock PAL: the stage's KERNAL `LOAD` 3.38 s, checks and `M-W` 0.36 s, the transfer 5.87 s (133 ms a block),
the install 0.22 s.

**Checked** (every row): the install (`$02A7-$02FF`, `$0330-$033B`, `$D000-$FFFF` under ROM, the PRG at
the installer's entry, `$2B-$32`) is byte-identical to today's, but `frm` (the installer's frame measure);
the plain row's too; a `LOAD` of the hook afterwards goes through the hook (reason 0, 44 blocks, exact).

**Fallbacks** (stock PAL, VICE): a wrong ROM signature (before any `M-W`) 31.41 s; a wrong XOR (after the
whole transfer) 37.62 s; the hook rewritten in place (`HkBootMoved`: `MANXLOAD/TCM` on the hook's old chain,
the hook after it; the walk ends on a wrong chain or XOR, then the KERNAL loads the right file by name)
38.13 s; RUN 5.3 s after the `LOAD` with the motor stopped 16.53 s (the wire, after the wait). The reinstall
with the hook resident (`LOAD"MAISEYLOAD/TCM",8,1` and `RUN` again; flag 2): 3.17 s against today's 2.23
(JiffyDOS both 4.12 against 2.96; JiffyDOS KERNAL 4.30 against 3.14). After RUN/STOP-RESTORE (flag 0):
10.59 s against 29.74. Each leaves the install as today's; the reinstall's comparison skips the hook's LOAD
scratch (`REC` to `BUFP`'s page, `hookcfg.inc`: what the last LOAD read; JiffyDOS both differs at `$FEE1`).

**What it overwrites and needs.** `$C000-$C0EE` (the receiver: `LOAD"*",8,1` and `RUN` now changes it, today's
disk did not), `$07FF` (sprite 7's pointer), `$02`, `$FB-$FE`, `$03FF`, `$0800`, up to 253 bytes past the
hook's end, CIA 2's timer A latch (`$DD0E` left `$08`); in the drive, buffers 0 and 2 (`$0300`, `$0500`),
`$06/$07`, `$F9`. The wire's contracts: device 8 alone on the bus, no sprites, YSCROLL 3, no NMI (RESTORE)
during the transfer, interrupts off for about 6 s (the jiffy clock stops).

**Risks left.**
- The XOR is 8 bits: a disk rewritten with other data on the same chain and length passes it about once in
  256 and installs garbage. A copy that moves the files (any file copier) fails on the chain first.
- JiffyDOS both: the stage is about 1.95 s slower than today's disk, and the plain hook only 0.55 s faster
  than the stage (interleave 13 is not JiffyDOS's), not the 2 s the owner's decision assumed. Not changed:
  the owner's call.
- The hook (not the stage): with the JiffyDOS KERNAL, a `LOAD"MAISEYLOAD/TCM",8` through the hook right after
  the hook's own `LOAD` of `MAISEYLOAD/HOOK` declines (reason 10, the disk ID) to the ROM's LOAD, bytes exact;
  4 runs of 4, `tests.test_release_vice` with `BREADBIN_CI_JIFFY_PARTS=both` or `kernel`. The same `LOAD` as the
  first one through the hook is fast, and another file (`MANXLOAD/TCM`) after it is fast. For the hook's owner.
- Any hooked ILOAD (a cartridge, a wedge) is handed over as faster, not measured.
- The README's credits say `fastboot1541` is in the standalone LD only; it is now in the release disk's first
  file (Michael Steil, credited in `release/stage.s`). The README memory line may need `$C000-$C0EE`. The
  release owner's text.

**Not built: the LOAD autostart.** A `,8,1` file loaded at `$0302` can take IMAIN/IGONE and start itself at
the end of the `LOAD`, without `RUN`. It saves about 0.05 s, overwrites live vectors during the `LOAD`
(cartridges, any vector a user set), puts the file's tail on the screen, and stops a program that LOADs it.
Left as an owner option.

**Not run:** hardware (the bench worker's).

## Not done

- The claim run on the tagged PRG (the owner's 1541 bench), and the disk built from the tag.
- A banner. The installer prints nothing today. Any banner is a code change in `hookins.s`, so it has to
  land before the tag or it means a new tag.
- The directory art (the owner's sketch: the name, the memory-of lines).
- A hardware run of the -ON build and of the disk itself.
- **The README afterword: blocks ship** (owner, 2026-12-16: the owner's ship sign-off is no good until it is
  proofed and written to disk). The owner writes it; nothing is drafted for it. It goes in
  `release/readme.txt`, which is not in the hook PRG, so it need not land before the tag.
- Typer music: the owner is looking for a tune that fits and can be redistributed; none is an option. The
  typer is silent today.
- The README's glyph set: **Hoshi** (owner, 2026-12-16), from the CC0 Grafx2 8-bit font collection
  (https://opengameart.org/content/the-collection-of-8-bit-fonts-for-grafx2-r2). `release/hoshi.png` is the
  font as published; `release/hoshi.chr` is the C64 lower/upper set `tools/sfont.py` makes of it, which the
  typer includes (`tools/test_reldisk.py` checks the two agree). Black border and background, colour 15
  text. Done in code; the owner is trying it in VICE. Leaving the typer gives the ROM's lower/upper set back
  (the font lives at $3000, in BASIC memory).

## The submission note (draft; the owner sends it)

Kept out of this repository: it is a personal communication.
