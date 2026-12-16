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
| `MAISEYLOAD/TCM` | PRG | the hook (RES, BST). First, so `LOAD"*",8,1` and `RUN` installs it. |
| `MANXLOAD/TCM` | PRG | the screen-on build (`ldtool.py --hook --screen-on`) |
| `MANX: SCREEN ON` | DEL< | what the line above is, for a reader of the directory alone |
| `BUILD ...` | DEL< | the build line: version and short hash |
| `README` | PRG | our typer (`release/typer.s`) |
| `README TEXT` | SEQ | the story (`release/readme.txt`) |
| art lines | DEL< | the directory art, one entry a line, `{xx}` for graphics bytes |

The name is the owner's, committed 2026-12-15: `MAISEYLOAD/TCM`. The -ON file is `MANXLOAD/TCM` (owner, 2026-12-16:
Maisey is a tuxedo Manx, no tail). The name alone does not say it is the screen-on build, so a DEL line
under it does (`--on-note`; its wording is a working choice). Names are at most 16 PETSCII
bytes; `reldisk.pet` refuses lower case and the ASCII characters PETSCII draws as other glyphs.

```sh
python3 tools/reldisk.py --out build/release.d64 --name MAISEYLOAD --file MAISEYLOAD/TCM \
    --prg <tagged hook PRG> --on-file MANXLOAD/TCM --on-prg <tagged -ON PRG> --on-note "MANX: SCREEN ON" \
    --build "BUILD <hash>" --typer --story --ratio <x> --load <B/s> --save <B/s> --art art.txt
```

Give `--prg` and `--on-prg` for the shipped disk: without them reldisk builds both from the working tree,
which need not be the tag the claim was measured on.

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
  of Krill's loader) are the outside work in the hook PRG; `fastboot1541` is in the standalone LD only.
  The memory line lists what the hook holds: $D000-$FFFF under I/O and the KERNAL, $02A7-$02FF, $0334-$033B.
- **Krill's notice.** The hook's drive code carries Krill's read loop (`krloop.inc`, BSD-3). Condition 2
  asks for the notice in the binary's documentation, so `reldisk.story` writes the whole notice from
  `krloop.inc` into the README, after the owner's lead-in (2026-12-16): "READ LOOP DERIVED FROM LOADER BY /
  KRILL WHICH IS COPYRIGHT 2022 GUNNAR / RUTHENBERG, ...", the break after BY deliberate (the notice, without
  "Loader by Krill" reading as the whole loader's name). The public-domain line covers our own work only.
- The typer is ours (P2): KERNAL calls only, so it works with or without the hook; 23 lines a page, a key
  turns the page, SHIFT types at full speed, RUN/STOP leaves.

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
