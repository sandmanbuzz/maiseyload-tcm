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
- **Flex, never challenge** (owner, 2026-12-16). No "prove us wrong" framing anywhere: not on the disk, not
  in the README, the release note or the submission. We state our numbers; how others test them is their
  house and their rules, not ours to set or invite.
  Clarified (owner, 2026-12-16): the onus is on someone else to disprove us, but we don't center that we
  care. "We set a record, guy, go break it on your own time."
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
| art lines | DEL< | the owner's directory art (`release/dirart.txt`, 16 entries of 16 bytes, `{xx}` for graphics bytes); its first line says the -ON build is the screen-on one |
| `README` | PRG | our typer (`release/typer.s`) |
| `README TEXT` | SEQ | the story (`release/readme.txt`); the build id is on its first page |

21 entries: with the header and BLOCKS FREE, 23 lines and the cursor, so the header stays on the screen.
There is no build line in the listing (owner, 2026-12-17: "It whispers. No sticker from it"): `--art`
drops it, and `--build` only fills `@BUILD@` in the story. The art rows are locked DEL (`DEL<`, owner
2026-12-17): chained to 18/1 so VALIDATE passes, locked so `S0:*` cannot free the directory's block.

The name is the owner's, committed 2026-12-15: `MAISEYLOAD/TCM`; the stage takes it and the hook PRG is
`MAISEYLOAD/HOOK` (owner, 2026-12-16). The -ON file is `MANXLOAD/TCM` (owner, 2026-12-16:
Maisey is a tuxedo Manx, no tail). The name alone does not say it is the screen-on build, so a DEL line
under it said so (`--on-note`); the shipped disk says it in the art's first line instead, so `--on-note`
is not used with `--art`. Names are at most 16 PETSCII
bytes; `reldisk.pet` refuses lower case and the ASCII characters PETSCII draws as other glyphs.

```sh
python3 tools/reldisk.py --out build/release.d64 --name MAISEYLOAD --file MAISEYLOAD/TCM \
    --prg <tagged hook PRG> --hook-file MAISEYLOAD/HOOK --on-file MANXLOAD/TCM --on-prg <tagged -ON PRG> \
    --build "BUILD <hash>" --typer --story --ratio <x> --load <B/s> --save <B/s> --art release/dirart.txt
```

Give `--prg` and `--on-prg` for the shipped disk: without them reldisk builds both from the working tree,
which need not be the tag the claim was measured on. The stage is built with the disk (it holds the hook's
track and sector, block count and XOR), from `release/stage.s` in the tree; `--hook-file` is the default,
`--no-stage` puts the hook first as before.

`--ratio`, `--load` and `--save` have no default, so a disk cannot be built with stale figures.

## The screen-on build

Design A of `fast2.md`, "A screen-on build": the non-RES hook (the ATN-paced send, which bad lines only
slow) with the screen left on during a LOAD (`SCRON`); sprites go off for the setup and come back for the
transfer (`hb4`, backlog item 7). In VICE the file phase is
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

**What it is.** `release/stage.s`, 658 bytes (3 blocks; two would need 508, so not chased): lane D's stage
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
2 ILOAD hooked (the hook resident, a cartridge): that `LOAD` at once. The fallback `LOAD`s from the current device (`$BA`),
secondary address 1. A failed fallback: NEW, BASIC's error in direct mode (`?FILE NOT FOUND  ERROR`, no `IN 10`)
and READY, `$2B-$32` a bare program's (`HkBootLost`).

**Measured** (VICE in the container, warp, screen on, emulated seconds from the first `LOAD` to READY after
the install, less VICE's typing of `RUN`; `experiments/gcr/test_hkboot.py`, tip 283ab7b, release/pkg merged; the staged column
varies about 0.2 s run to run with the rotational phase: stock PAL 9.83 to 10.06 on one tip).
Plain: `LOAD"MAISEYLOAD/HOOK",8,1` and `RUN` on the release disk.

| ROMs | today (hook first) | staged | plain hook |
|---|---|---|---|
| stock, PAL | 29.25 | 10.04 (2.91x) | 29.09 |
| stock, NTSC | 29.03 | 10.05 (2.89x) | 29.08 |
| JiffyDOS KERNAL, stock drive, PAL | 29.04 | 10.04 (2.89x) | 29.10 |
| stock KERNAL, JiffyDOS drive, PAL | 23.33 | 8.68 (2.69x) | 23.80 |
| stock KERNAL, JiffyDOS drive, NTSC | 22.75 | 8.68 (2.62x) | 23.79 |
| JiffyDOS both, PAL | 5.51 | 7.46 | 6.91 |
| JiffyDOS both, NTSC | 5.50 | 7.46 | 6.91 |
| stock, PAL-N (Drean) | | 9.85 | |
| stock, old NTSC VIC (6567R56A) | | 9.84 | |

Stock PAL: the stage's KERNAL `LOAD` 3.40 s, checks and `M-W` 0.36 s, the transfer 6.05 s (138 ms a block),
the install 0.23 s.

**Checked** (every row): the install (`$02A7-$02FF`, `$0330-$033B`, `$D000-$FFFF` under ROM, the PRG at
the installer's entry, `$2B-$32`) is byte-identical to today's, but `frm` (the installer's frame measure);
the plain row's too; a `LOAD` of the hook afterwards goes through the hook (reason 0, 44 blocks, exact),
except on PAL-N, where since fix/drean (fa87b2e) the installer declines and ILOAD/ISAVE stay the ROM's
(`HkBootDrean`; the stage's own load is still fast there).

**Fallbacks** (stock PAL, VICE): a wrong ROM signature (before any `M-W`) 31.41 s; a wrong XOR (after the
whole transfer) 37.80 s; the hook rewritten in place (`HkBootMoved`: `MANXLOAD/TCM` on the hook's old chain,
the hook after it; the walk ends on a wrong chain or XOR, then the KERNAL loads the right file by name)
38.14 s; RUN 5.3 s after the `LOAD` with the motor stopped 16.55 s (the wire, after the wait). The reinstall
with the hook resident (`LOAD"MAISEYLOAD/TCM",8,1` and `RUN` again; flag 2): 3.17 s against today's 2.23
(JiffyDOS both 4.10 against 2.96; JiffyDOS KERNAL 4.30 against 3.14, on 04de3f4). After RUN/STOP-RESTORE (flag 0):
10.59 s against 29.76. Each leaves the install as today's; the reinstall's comparison skips the hook's LOAD
scratch (`REC` to `BUFP`'s page, `hookcfg.inc`: what the last LOAD read; JiffyDOS both differs at `$FEE1`).

**What it overwrites and needs.** `$C000-$C0F1` (the receiver: `LOAD"*",8,1` and `RUN` now changes it, today's
disk did not), `$07FF` (sprite 7's pointer), `$02`, `$FB-$FE`, `$03FF`, `$0800`, up to 253 bytes past the
hook's end, CIA 2's timer A latch (`$DD0E` left `$08`); in the drive, buffers 0 and 2 (`$0300`, `$0500`),
`$06/$07`, `$F9`. The wire's contracts: device 8 alone on the bus, no sprites, YSCROLL 3, no NMI (RESTORE)
during the transfer, interrupts off for about 6 s (the jiffy clock stops).

**Risks left.**
- The XOR is 8 bits: a disk rewritten with other data on the same chain and length passes it about once in
  256 and installs garbage. A copy that moves the files (any file copier) fails on the chain first.
- JiffyDOS both: the stage is about 1.95 s slower than today's disk, and the plain hook only 0.55 s faster
  than the stage (interleave 13 is not JiffyDOS's), not the 2 s the owner's decision assumed. A second hook
  copy at interleave 7 would give JiffyDOS both 4.7 s (IL probe, 6c170ab). **Owner, 2026-12-16: ship as is.**
  No second hook: JiffyDOS users get the lesser benefit from their own setup this one last time; it keeps a
  special case off the disk that the stock user, who needs the loader, does not care about, and the user who
  only wants it waits about two seconds more.
- The hook (not the stage): with the JiffyDOS KERNAL, a `LOAD"MAISEYLOAD/TCM",8` through the hook right after
  the hook's own `LOAD` of `MAISEYLOAD/HOOK` declines (reason 10, the disk ID) to the ROM's LOAD, bytes exact;
  5 runs of 5, `tests.test_release_vice` with `BREADBIN_CI_JIFFY_PARTS=both` or `kernel`. The same `LOAD` as the
  first one through the hook is fast, and another file (`MANXLOAD/TCM`) after it is fast. For the hook's owner.
- Any hooked ILOAD (a cartridge, a wedge) is handed over as faster, not measured.
- The README memory line may need `$C000-$C0F1`. The release owner's text.

**A stronger check than the XOR (design note, 2026-12-18; not built).** The stage's XOR over the hook's 10,922
bytes is blind to more than one disk in 256. It passes any damage that flips each bit position an even number
of times (the same bit wrong in every byte of an even-length stream, always), and any bytes or blocks in the
wrong order. A pair of running sums fits where the XOR is:
- *The loop:* `clc`, `adc ck`, `adc #0`, `sta ck`, `adc ck2`, `adc #0`, `sta ck2` in place of `eor ck`, `sta ck`:
  Fletcher's two sums with the carry brought back round (mod 255, so no bit is weaker than another; a plain
  mod-256 pair is half blind to bit 7 as the XOR is). 13 bytes for 4, 18 cycles for 6.
- *The end:* `lda ck`, `and ck2`, `eor #$ff`, `ora fl`. `reldisk.py` sets two bytes of the hook's last block
  past its end (113 are free; the stage reads all 254) so that both sums come to `$FF`: with the carry brought
  round a sum never returns to 0, and `$FF` is reachable from every state (300 of 300 random files). `CK`
  leaves `stagecfg.inc`. A compare against two constants instead is 4 bytes more and does not fit.
- *Cost:* 13 bytes, the receiver 242 to 255, which is all its copy loop carries; the stage stays 3 blocks (104
  bytes free in the last). One more zero page byte (`$FA`, with `$FB-$FE` and `$02`). 12 cycles a byte,
  0.13 s in the transfer's 6 s. The bytes are handshaken one by one and `rb`'s timed part is not touched, so
  PAL and NTSC are as they are.
- *Gain:* other data on the same chain passes once in 65,025, not once in 256. On 20,000 damaged 64-byte
  streams (the same bit in an even number of bytes, two bytes swapped, a bit pair stuck, random data) the XOR
  missed 11,210 and the sums 65, all of them swaps (a swap passes when the distance times the difference is a
  multiple of 255). A `$00` for a `$FF` is the sums' own blind spot.
- *Not chosen:* an add and an XOR together cost more (the byte is needed twice: 11 bytes, 18 cycles) and both
  ignore order. A rotated XOR (3 bytes) sees order but is still 8 bits. A CRC-16 needs a table or 160 cycles a
  byte.
- *Why it is a note:* it changes the boot stage and the disk's bytes, so it needs the stage's hardware gate
  (PAL and NTSC, both drives) and a new tag. The hook's own per-block XOR (`ckw`, one byte a block from the
  drive) is another matter: that byte is srv5's, and widening it changes the drive side and the wire.

**Hostile review** (2026-12-16, on 04de3f4; fixed in the commit after it):

1. Blocker: the wire is unproven on hardware, and an 8-bit XOR is its only guard against a systematic timing
   slip (NTSC margin 0.1-0.3 us, VICE-fitted). **Left: hardware gate.** The bench worker runs PAL and NTSC on
   the physical 1541 and the Ultimate's drive A before the tag; a wrong-byte class shows as flag 1 every time.
2. Major: the release VICE test is red with the JiffyDOS KERNAL. **Left, with evidence:** the decline is the
   hook's (reason 10, after its own `LOAD` of `MAISEYLOAD/HOOK`), bytes exact; the stage is not running then
   (5 of 5 runs; the same `LOAD` first through the hook is fast; `MANXLOAD/TCM` after the hook is fast). No
   `--no-stage` control of that exact sequence exists (that disk has no 3-block file). For the hook's owner.
3. Major: only the first file copied: a silent failure, `$2D-$32` left at END. **Fixed:** a failed fallback
   now NEWs and prints BASIC's error in direct mode (`HkBootLost`). Its time (a foreign chain, up to 8.8 s,
   then the KERNAL's search) stays.
4. Major: Steil's wire ships without a credit on the disk. **Rebutted:** `release/readme.txt` credits it
   ("THE BOOT STAGE'S TWO-BIT WIRE IS MICHAEL STEIL'S FASTBOOT1541.", 483eea2); `release/stage.s` too.
5. Minor: `cmd`'s error path left its return address on the stack, so a fallback that then succeeded would
   RTS into the hook's bytes. **Fixed** (`cf`). Not exercised by a test (needs a drive that fails LISTEN and
   then answers the `LOAD`).
6. Minor: the signature covers `$D586` only, not `$E9AE`. **Left as a risk:** no ROM known to differ there
   (the JiffyDOS 1541 ROM passes and runs the wire); a second M-R costs ~20 bytes.
7. Minor: a ~0.2 ms race after an 8.8 s read can leave the drive part on the bus. **Left as a risk.**
8. Minor: "device 8 alone" is a contract, not a check. **Left as a risk;** other devices do not drive the
   lines without ATN; the XOR stays the guard.
9. Minor: `$C000` is overwritten before the ILOAD test. **Rebutted:** the flag-2 hand-over runs `tl`, which
   lives in the receiver; listed under "What it overwrites".
10. Minor: some fallbacks are untested (`$BA` not 8, OPEN/CHKIN/CHKOUT errors, the jumper and 8.8 s
   timeouts, a long chain, faults under NTSC or JiffyDOS). **Left;** tested: signature, XOR, a moved hook,
   idle motor, reinstall, RESTORE, a lost hook.
11. Minor: the install comparison leaves out zero page, `$0200-$02A6`, `$C000`, CIA/VIC state; the RESTORE
   test pokes `$0330-$0333` only; `HkBootMoved` covers a short chain only. **Left as test gaps.**
12. Minor: docs drift. **Fixed** (stage.s's overwrite list; the fallback's device).

**Seen on the merged tip, not the stage's:** `HkBootDrean` failed once in 4 runs on 283ab7b (27 VICE
containers at once): the stage's install was exact (flag 0), then the hook's own `LOAD` of `MAISEYLOAD/HOOK`
reported reason 0 and 44 blocks with wrong bytes, a silent misload. Passed on 04de3f4 and 3 reruns on
283ab7b. The hook's bytes changed in the merge (`bus.inc`, d3e9cc9). For the hook's owner.
**Resolved:** not `bus.inc`. The cause was the hook's NTSC read timing drifting on PAL-N's faster clock, two
bytes wrong by one mask so the block XOR cancels; the owner ruled PAL-N unsupported for this release and the
installer now declines there (fix/drean, fa87b2e; `docs/design/fast2.md`, "PAL-N: a silent misload, declined").

**Not built: the LOAD autostart.** A `,8,1` file loaded at `$0302` can take IMAIN/IGONE and start itself at
the end of the `LOAD`, without `RUN`. It saves about 0.05 s, overwrites live vectors during the `LOAD`
(cartridges, any vector a user set), puts the file's tail on the screen, and stops a program that LOADs it.
Left as an owner option.

**Not run:** hardware (the bench worker's).

**The directory art** (owner, 2026-12-17, the art thread's spec): `release/dirart.txt`, on the disk since
b09ace1 ("The disk", above).

**The banner** (owner, 2026-12-16, final): `hookins.s` prints it once the hook is installed, both builds,
not when the installer declines (PAL-N) and not in the TEST build. Two lines, as written:

    IN MEMORY OF: MOUSE, PENDING, KITTEN
    MAISEYLOAD / TCM

## Not done

- The claim run on the tagged PRG (the owner's 1541 bench), and the disk built from the tag.
- A hardware run of the -ON build and of the disk itself.
- **The README afterword: blocks ship** (owner, 2026-12-16: the owner's ship sign-off is no good until it is
  proofed and written to disk). The owner writes it; nothing is drafted for it. It goes in
  `release/readme.txt`, which is not in the hook PRG, so it need not land before the tag.
- Typer music: **none in this release** (owner, 2026-12-17: out of timebox). Backlog #1 after the release
  party: "polish we deserve but just can't block on unbounded". The typer is silent. A tune donation is
  asked of LukHash (owner, informal, non-blocking); if one comes, it lands and the loader is tagged again
  (`docs/backlog.md`).
- The README's glyph set: **Hoshi** (owner, 2026-12-16), from the CC0 Grafx2 8-bit font collection
  (https://opengameart.org/content/the-collection-of-8-bit-fonts-for-grafx2-r2). `release/hoshi.png` is the
  font as published; `release/hoshi.chr` is the C64 lower/upper set `tools/sfont.py` makes of it, which the
  typer includes (`tools/test_reldisk.py` checks the two agree). Black border and background, colour 15
  text. Done in code; the owner is trying it in VICE. Leaving the typer gives the ROM's lower/upper set back
  (the font lives at $3000, in BASIC memory).

## The release note and the submission

The user-facing texts are their own files, derived from this record: `release/note.md` (the release note;
the owner revises it interactively). The leaderboard submission is a personal communication and is kept
out of the repository. The texts carry no internal notation, run sheets, process notes or owner-call
reasons (owner, 2026-12-17: the tracking record and the changelog are separate artifacts, one derived
from the other). What they rest on stays here.

Owner's edits of 2026-12-16 are in: the Krill line, MANXLOAD "a little slower", a world-record subhead
(signed off by the owner, 2026-12-16). The @-fields fill from the claim run on the tag.
What the subhead rests on: obliterator918's table as read 2026-12-12 (plan-0.2 8.8 in the breadbox repo)
and our cartridge DTBs of the same day (hardware-notes cacec09). Its limits are in the thread's report.

Owner, 2026-12-16: the README's "ONE PRG" and "NO SPECIAL FILES" stand. The boot stage is a convenience
PRG, the hook is the directly loadable affordance, MANXLOAD is the owner's call; nothing on the disk is
specially encoded. The pitch: put the disk in, load, take it out, and you have the fastest "cart" and the
fastest softloader in one shot.
