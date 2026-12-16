# fast2 format utility (design, 2026-12-11)

Status: the 1541 path is built, runs in VICE and on the physical JiffyDOS 1541 (lab results and hardware results below); the 1581 path is built and runs in VICE and on the FNX-1591 (section "1581 results"). Lane "fast format utility" of the KERNAL-PRG push (owner, 2026-12-11): a compact separate PRG bundled with the fast2 PRG, formatting 1541 and 1581 disks, "typical fast format" as the only speed bar, UX minimal but clear. Correctness on real hardware outranks bytes.

## What it is

`FORMAT` is a stock-KERNAL PRG (`LOAD"FORMAT",8,1`, `RUN`). It needs none of fast2's wire: the data it puts on the disk is generated in the drive, so the only host-to-drive traffic is a few hundred bytes of code and parameters. It uses the KERNAL's own `OPEN 15` / `M-W` / `M-R` and the DOS's job queue, so it runs the same with or without fast2 resident, on stock and JiffyDOS ROMs, and does not need the ATN link, silencers or a quiet bus. What it shares with fast2 is the drive-type test (below) and the habit of owning the GCR (our encoder tables, `enc2.s`).

## UX flow

```
FAST2 FORMAT
DEVICE 8? _                  Return = 8; 8 to 11
1541 FOUND                   or 1581; anything else: "NOT A 1541 OR 1581", exit
NAME? ________________       1 to 16 characters
ID? __                       2 characters. Return alone = quick: new name, empty
                             directory, no reformat (the DOS's `N0:name`); needs a
                             formatted disk and is not fast2's business, but costs one line
ERASE DEVICE 8? Y/N          only Y goes on
TRACK 12/35                  one line, rewritten in place
DONE: 664 BLOCKS FREE        or  ERROR 26 WRITE PROTECT ON  /  ERROR 21 NO SYNC, TRACK 7
```

RUN/STOP at any prompt exits. RUN/STOP during the format stops between two tracks, says `ABORTED: DISK NOT USABLE`, and leaves it so (a half-formatted disk is the honest state). The only error text is the DOS's own number and message for the codes a job can return (write protect 26, no sync 21, read/verify error 22/23, ID mismatch 29, no drive 74).

Decisions taken (owner may overturn): 35 tracks on the 1541 (a 40-track option is a later flag, not UX now); device default 8, never the boot device implied silently; no volume-ID randomising; one confirmation, typed, never defaulted.

## Drive-type handling

The same signatures fast2 uses (`fast2.md`, "Krill's shape", measured in `busscan.s`): `M-R $E5C6` reads `'4'` on the 1541 family, `M-R $A6E9` reads `'8'` on a 1581 (stock 1541, 1541-II, JiffyDOS 1541-II ROM and the FNX-1591 all tell apart on hardware). Nothing else is formatted. This is the only thing shared with the triage lane's 1581 work, so it should stay one routine: I will post on the swarm bus before writing it and reuse theirs if it exists.

## 1541 path

The DOS does everything except the track. For each track 1..35 the host M-Ws a job into buffer 0's queue slot: code `$E0` (execute: the DOS starts the motor, seeks the head to the job's track, then calls the buffer), so head stepping, spin-up and `$22` stay the DOS's, and nothing is taken over (no reset to leave). The job code, M-W'd once to `$0300-$06FF` (buffers 0 to 3; no file open, only the command channel):

1. write protect (`$1C00` bit 4) refuses with `$08`;
2. builds the track's 10-byte GCR headers for its zone's sector count (21/19/18/17) from a 16-byte nybble table;
3. writes one pass from the current angle: a sacrificial gap (it takes the overlap where the end of the write meets the start, so no header is cut), then per sector 5 sync, 10 header, 9 gap, 5 sync, the one 325-byte empty data image (`$07`, `$4B`, 255 x `$01`, checksum; generated once, as the DOS leaves a formatted sector), a tail gap sized per zone, the whole write at least one revolution at the slowest speed so no old sync or header survives;
4. verifies in the next revolution: every header's sync and 8 decoded bytes against what was built, every data block's 325 raw bytes against the image (a `BVC`/`LDA $1C01`/`CMP` loop: it fits the 26-cycle byte of the fastest zone), the count of sectors found must equal the zone's;
5. returns `$01` or the DOS code in the job status; the host `M-R`s it, prints the track, goes on.

Timing target: 35 x (2 revolutions + about 80 ms of job and bus) about 17 s, against the DOS's `N0:` (to be measured here: VICE and the physical 1541; the FNX-1591's 1581 `N0:` took 96.8 s on 2026-12-02). The DOS's own gap values and the tail margin (a formatted disk's margin follows the speed of the drive that formatted it) are in `fast2.md`, "R4 measured" and `hardware-notes.md`; I take the DOS's numbers rather than tune.

After the 35 tracks the **DOS writes the BAM and the directory sector** through `U2`, with the new ID `M-W`'d to `$12/$13` first (else the job loop reports 29), then `I0`. That keeps the layout the DOS's, and the same code serves the 1581.

## 1581 path (second phase, riskier)

The 1581 is a WD1770 and MFM: 80 cylinders x 2 sides, 10 x 512-byte sectors, headers by `Write Track`. Same shape: one job per physical track writes the track with the controller's `Write Track` command (no data crosses the wire), verifies with `Read Address` per sector and a `Read Sector` CRC check, returns a status. 160 revolutions at 200 ms is 32 s as a floor, so the target is about 40 s against 96.8 s measured for the DOS. Unknowns, none yet looked at, in order: the 1581 DOS's job codes and where it keeps them, its track layout (interleave, skew, gap values: from a ROM disassembly or from the D81 that the DOS formatted in VICE), and the track cache: **a 1581 keeps its header and BAM dirty in the cache and drops them at a reset** (`hardware-notes.md`, 2026-12-02), so the utility must leave the track (a `U1` of another track after the last write) before it says DONE. 1581 header, BAM and directory (track 40, sectors 0 to 3) again by `U2`. I will first measure `N0:` under VICE's 1581 and on the FNX-1591 baseline before building, and say plainly if the gap to a faster path is small.

## Size

Drive code about 450 bytes (1541), about 350 (1581, a guess); host about 900 (UI, BAM and directory image, drive probe, `M-W` loop, error text); the PRG about 1.5 to 2 KB, 8 blocks at most. The host side is plain code, not golfed; the drive side is tight because it is cycle-locked.

## Test plan

1. **Host, no emulator** (`make test-host` style): the Python reference of the GCR and the track image (`gcr.py` and `d64lay.py` already exist) against the drive code's tables under py65; the BAM and directory image against `tools/mkimage.py`'s.
2. **VICE, the container** (`tools/ci/run.sh`, a few slots): a G64 and a D64 image each, filled with the stale pattern, formatted by the PRG; then (a) the DOS `LOAD"$"` and `V0` clean with 664 blocks free, (b) every one of the 683 sectors reads (`U1`), (c) fill the disk with files and read them back byte for byte, (d) the raw G64 tracks decoded in Python: sector count per zone, header checksums, gap lengths inside the DOS's range, no stale sync anywhere, (e) positive controls: a corrupted header the verify must catch, a write-protected image, an absent drive, RUN/STOP mid-format. Emulated time per format against the DOS's `N0:` in the same run. Then the 1581 analogues on a D81.
3. **Hardware, last, under the `ultimate` lock and scheduled around the LOAD-perf push, which has priority:** physical JiffyDOS 1541 (the nibbler lesson, `hardware-notes.md`: verify by reading, do not trust a copy), drive A, the FNX-1591 for the 1581; format, `V0`, fill-and-read-back, a second format on the same disk (stale-sync test). The medium is ours to overwrite (owner, 2026-12-02).

Not covered by any of it: a real 3.5-inch disk with marginal media, drives out of speed tolerance, ROMs other than stock and JiffyDOS.

## Order of work

1. Experiment: job `$E0` on buffer 0 under VICE (head position, return status, what the DOS does after), and the DOS's `N0:` time in VICE. 2. The 1541 drive code, tested on G64. 3. Host PRG and the BAM/directory step. 4. Hardware, one run. 5. The 1581 path, from its own measurements. Files: `experiments/fmt/` (lab, no contention with `experiments/gcr` or `loader/int`), a `make` or python build in the style of `ldtool.py`.

## Lab results (1541 path, 2026-12-11; code in `experiments/fmt/`)

What was built and what the emulator showed (stock 1541 ROM under VICE true-drive; nothing yet on hardware, nothing yet with JiffyDOS ROMs):

- **Job `$E0`** on buffer 0 works as designed, with one correction: the DOS needs a bump job (`$C0`, which sets `$22` = 1) first, and our code must leave through `JMP $F969` with A = status (`$01` ok). The track formatter `fmt1541.s` is 633 B; the host PRG `fmtprg.s` is 1957 B with it embedded.
- **Track layout** is not the sacrificial-gap design: one write session of E bytes of `$55` (6570/7000/7500/8080 for zones 0..3), then n sectors with per-zone tails; the rest of the ring stays `$55`. Then one read pass compares each 10-byte header and 325-byte data block raw against the expected bytes (status 3 on sync timeout, 6 on a mismatch, 8 write protected).
- **Quick `N0:name` needs a BAM stub.** The DOS answers error 73 (DOS version mismatch) when track 18 sector 0 is not a version-`A` BAM, and takes the disk ID from the BAM. After the 35 track jobs the PRG pokes the ID into `$12/$13`, writes a stub (`$12 $01 $41`, the ID at offset `$A2`) into buffer 0, writes it to 18/0 with job `$90`, and then `N0:name` produces a normal BAM and directory.
- **Drive detection** is the `UI` answer ("CBM DOS V2.6 1541"; matching "154" and then "8" for the 1581 string is a placeholder, the 1581 path is not built).
- **Evidence:** E2 (8 tracks, all four zones), E4 (the PRG end to end on a stock KERNAL: all 35 tracks decode clean, c1541 lists `0 "hello" xy 2a`, 664 blocks free; 6 consecutive green runs), E8 (write-protected disk: refuses on track 1, image byte-identical). E5 at real speed: **49.1 s** wall from Y to DONE (tracks 44.2 s, BAM and directory 4.9 s) against **89.2 s** for the DOS's own `N0:name,id` (E6), so 1.8x faster, not the 24 s hoped for. The drive-only job takes 0.6-0.9 s per track (E7); the other ~0.5 s per track is the host's three serial commands and the DOS answering them.
- **Not done:** forced verify failure, no drive, RUN/STOP, JiffyDOS ROMs, hardware, 1581. The scanner `g64.py` had to learn two things on the way (a sync straddling the stored seam, and the DOS write-off cutting the last off-byte of blocks it writes), neither a format fault.
- **Hazard to watch on hardware:** the job runs inside the DOS IRQ for about 0.7 s. The host's poll (`M-R`) goes out while it runs and relies on the drive's ATN hold-off; a halt inside an IEC byte is the known failure shape (see the IO attack log), so the first hardware runs must be many-times repeats, under the `ultimate` lock.

## Hardware results (1541 path, physical JiffyDOS 1541 at device 8, 2026-12-12; `tools/hw/fmthw.py`)

Setup: C64 Ultimate, JiffyDOS KERNAL, NTSC-50, 1 MHz, the Ultimate's own drives off, only the physical 1541 on the bus, under the `ultimate` lock, configuration restored by the harness each time. The PRG goes in by DMA, the prompts through the key buffer, then no contact for 75 s (the drive jobs run inside the drive IRQ; a DMA halt mid-byte is the known failure shape).

- **26 formats, 25 good** (about 910 track jobs). Each good run: DONE on screen, `V0` answers `00 OK`, the directory header shows the new name and ID, 664 blocks free. A `U1` read of all 683 sectors after a series: 0 bad.
- **The 1 failure:** error 6 (verify mismatch) on track 35, in the first series after a single good run, before the failure diagnostics existed (the error line now carries sectors left, header pointer, byte, y and header-or-data). It did not recur in 25 later runs. Unexplained; the margin on zone 0 is about 96 bytes of a revolution, which is thin for a drive off-speed. The PRG now retries a track once on any failure (the verify is what makes a retry safe); the retry has not been seen to fire on hardware.
- **Wall time** from Y to DONE on hardware was not isolated (the harness waits a fixed 75 s); VICE real-speed figure is 49.1 s against 89.2 s for the DOS.
- **Not run:** the 1581, the no-disk case, RUN/STOP.

## 1581 results (VICE 1581 and the FNX-1591 at device 10, 2026-12-11; `experiments/fmt/fmt1581.s`, `fmtprg.s`)

- **Shape.** One exec job (`$E0`) in slot 8 (`$0B00`, 234 bytes) formats all 80 cylinders: its own step command, then per side the DOS's own `SIDESEL`, `RESETPTR`, `WRTRK` (`$C3D6`) with the DOS's parameters, then a verify. Same ROM addresses on the FNX as stock (a ROM dump over `M-R` matches at every address used). No data crosses the wire.
- **Progress without bus traffic.** The drive pulses DATA once per cylinder, CLK when done, CLK+DATA on error; the host samples `$DD00` with interrupts off and never touches the bus while the job runs (a DMA or an IEC byte mid-job is how the 1541 harness once hung). After the pulse the host reads the job status by `M-R`.
- **Header, BAM, ID.** The DOS's quick `N0:name` takes the ID from the first BAM sector (T40/1, bytes 4 and 5), not from the header, and needs the header block `28 03 44 00`: the host writes a header, name and ID, and a stub BAM sector with the ID, by write jobs `$90` (status 0 means ok on the 1581), then runs the quick `N0`. A format with a blank ID is exactly that quick `N0`.
- **Verify** (`VERIFY` segment at `$0A00`, buffer 7, 70 bytes, uploaded separately because the main code fills its page): after each side's write, sectors 1 to 10 are read back with `$80`, the data register drained at one byte per 32 us (250 kbit/s MFM; the poll loop has about 3x margin), any non-zero byte or a status bit in `$1C` (RNF, CRC, lost data) gives error 6. Negative control F9: drive code writing `$11` instead of 0 gives "error 6 on track 0" and no "done".
- **Time.** VICE has no timing evidence. FNX: 63 s without verify, 79 s with (two revolutions per side-track plus about 2.5 for the verify), against 96.8 s for the DOS `N0:`. The floor of 32 s in the plan above was optimistic: the write job itself takes two revolutions per side.
- **Hardware.** 8 runs on the FNX (2 and 1 without verify, 5 with: all 79 s with verify), every one done, `validate` ok, name and 3160 blocks free right; after the last, `U1` of all 3200 sectors: "bad 0". (The harness's first readall said finished on the word "bad" in the program listing; fixed to match the printed result line.) `U0>` must not be sent to the FNX (it stops answering).
- **Not run:** write protect, no disk, stale-cache test, RUN/STOP on the 1581.

Hater review of the 1581 work (2026-12-11), open items, none fixed yet: (1) no-disk or no-index: the drive code waits on the 1770 with interrupts off and no timeout, the host gives up after about 7 s and then talks to a drive that may still be wedged (untested; needs a disk-present and write-protect pre-check, and a bounded wait); (2) the seek is open loop (no TR00 or seek-error check), the verify reads the same physical track it wrote, so a mis-seek would pass the verify (the U1 readall after a format would catch it, and passed); (3) the drive is identified by the `UI` text only, not by the ROM bytes at the called addresses (an M-R signature check before upload is cheap); (4) failure leaves a half-formatted disk without saying so. Not yet run: write protect, no disk, stale cache, RUN/STOP.

Second pass (same day): all four review items got a first answer. The host now checks 8 ROM bytes at each of WRTRK, CMD and DONE before it uploads (F-tests and the FNX pass; other routines the code calls are not covered), asks `I0` and refuses only on 74 (a blank or foreign disk answers 21 to 23 or 71 and is formatted: F13 on an all-zero image), and the drive code checks TR00 after the restore. VICE: F10 write protect (message, image unchanged), F11 no disk (message before any drive code), F12 stale track cache (U1 of a cached sector reads 90 before and 0 after), F13 blank disk. Still open, by design or cost: a disk with no index pulses wedges the drive code (the host times out after about 10 s and reports an error; power cycle), the seek is not checked per step (only TR00 after the restore; U1 readall of 3200 sectors passed), RUN/STOP does nothing during the job (the host is under `sei`), the elapsed seconds are NTSC (20% more on PAL), and the write-protect message has only been seen in VICE.

## Open: inner-track faults and skew (2026-12-16, input to the formatter rework)

Observation (owner, one drive, few samples): format and verify faults cluster past track 26. Every rejected disk of the media series failed above track 26. The bad BONUS disk was also visibly degraded in that region, but the other rejected disks were not. The Memorex verify failure of 2026-12-15 (error 6, track 35, first pass; the second format was clean) and the one unexplained 2026-12-12 failure (error 6, track 35) fit the same pattern.

Theory, not proven: the 1541 writes at one bit rate per zone, so the innermost tracks of a zone carry the highest linear density. Tracks 31 to 35 are the densest on the disk and 25 to 30 come next. Weak oxide, a worn or dirty head and alignment show there first. Our own part in it is the zone 0 tail margin, about 96 bytes of a revolution (see the hardware results above), which is the thinnest of the four zones. A drive running slightly fast, or a write that starts late, eats that margin first. The data is insufficient: one drive, a handful of brands, no stock-DOS format of the same disks for comparison.

What the rework does about it:
- Every format and verify fault is recorded with its track, error line and disk brand. The evidence series records the formatter that built each disk.
- A disk that faults past track 26 is also formatted with the stock DOS `N0:` (and once with JiffyDOS), to tell the media from our margins.
- The zone 0 and zone 1 tail margins are reviewed against the measured drive speed before any change to them. Today the gap values are the DOS's, not tuned.
- The skew change (Option A, accepted 2026-12-16: format track 18 first, then 1 up to 17, then 19 up to 35; tracks 17 and 19 put sector 0 PHD ms after 18/1's end, and track 18 is interleaved 2 so 18/1 sits two slots after 18/0 and the loader's one-pass 18/0 + 18/1 read no longer loses a turn) does not change the bytes written per track. It must not reduce these margins.

### Option A on hardware (2026-12-16)

Physical JiffyDOS 1541 with stock ROMs in the C64 and the drive, NTSC-50, one 3M 745 disk fast-formatted before each run, DTB 44,956-byte load through the hook, window measured from the IEC trace:

| Formatter | Runs (ms) | Mean |
|---|---|---|
| before Option A (243ad8b) | 5,554.1, 5,551.3, 5,549.3 | 5,551 |
| Option A, PHD 110, track 18 interleave 2 (9836a19) | 5,160.5, 5,279.0, 5,293.7 | 5,244 |
| Option A, PHD 150 | 5,299.7 | |
| DOS `N0:` | 5,557.0, 5,496.5, 5,484.2, 5,490.6 | 5,507 |

0 lost packets in every run. With Option A the step from track 18 to 17 is caught in every run (a gap of about 110 ms, then 57 ms; before Option A and on the DOS format, about 200 and 220 ms). PHD 150 costs its extra 40 ms and catches nothing more, so PHD stays 110 on this drive. The two misses left (about 165 ms and 855 ms into the load) come before the first data sector and show on every format, so they are not the formatter's. The spread between runs is mostly one gap of about 130 ms near the end of the load.
