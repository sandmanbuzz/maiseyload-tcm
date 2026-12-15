# Hardware notes (loader)

Findings from the real machine: a C64 Ultimate (firmware 1.1.0 and later), a physical 1541 (JiffyDOS or stock DOS ROM) and an FNX-1591 (a 1581 clone with a JiffyDOS ROM). Copied from breadbox's `docs/hardware-notes.md` at the split (2026-12-15), the loader's sections, oldest first; breadbox keeps the general hardware facts. Commit ids are breadbox's.

### 2026-11-28, debug stream: lossless; the "every 55th packet" loss was our receiver (fast2 session)

Fw 1.2.1, FPGA 126, core 1.50; `.blocks/hw-stream-probe.py` (`--gaplog`, `--cadence fffe`).

- **What we saw first:** one sequence number missing after every 54 packets, and IRQ intervals ($FFFE reads, 16,420 to 16,425 words) 216 short across each gap. That was read as the emitter dropping the end of each frame, and recorded so here earlier the same day. **Wrong.**
- **The cause:** packets are not all 1,444 bytes. In the 6510 modes the last packet of each PAL frame carries 216 words (an 868-byte datagram; 54 x 360 + 216 = 19,656 = 312 x 63), and `6510 & 1541` sends 353- and 354-word packets too. Our receivers (`tools/debugstream.py`, the probe) dropped every datagram shorter than 1,444 bytes. The "missing" sequence number was the frame's short packet, discarded by us.
- **Fixed and measured:** taking each datagram as (length - 4) / 4 words, 60 s of `6510 w/IEC` at READY gave 165,529 packets, 0 gaps, 985,950 words a second (the PAL cycle rate), and all 3,602 IRQ intervals clean (16,420 to 16,424). 10 s each of `6510 & 1541` (55,188 packets) and `1541 Only` (27,786) also gave 0 gaps.
- **A wrong inference to note:** the receiving NIC's `multicast` counter read below the number of datagrams the socket received, so it is not a datagram count; it cannot place a loss.
- **Consistent with** the 2026-11-24 session's 0 gaps over about 9 M words, whose receiver did not filter on length.
- **The rule:** a receiver takes every datagram, whatever its length; any sequence gap is lost data. `tools/debugstream.py` restarts its quiet window on any gap (`GAP_OK = 0`).

### 2026-11-28, physical 1541: the bump stop is two tracks below the DOS's track 1 (fast2 session)

Physical JiffyDOS 1541 as device 8 (stock bus, 1581 muted), `srv4` under `experiments/gcr/hw4.py`; drive A and VICE for comparison.

- **What failed:** after `srv4`'s recalibration (82 half-steps out against the stop, then the phase of track 1 forced), track 1 read blocks of all zeros with a good checksum, and track 19 found no header of its own. Before the recalibration the same track 1 read the pattern.
- **Where the head was:** `hw4 --raw --seq T@H` seeks the drive's count T and reports the headers it finds. After the recalibration, `3@1` read the patterned track 1 with 0 bad blocks, `21@19` read track 19 clean and `19@17` found track 17's headers: the head sat 4 half-steps (2 tracks) below where the DOS's track 1 is. At the drive's believed tracks 1 and 2 the media carries old headers that say track 1 and 2, with all-zero data: formatting below the DOS's track 1 that the DOS never visits.
- **The drive and the disk are fine.** The DOS slow path (`hw4 --dosread`: `U1` of sectors 0 and n-1 on every track 1 to 35, then the 1/0 block against the pattern) read 71 blocks, all error `00`, 1/0 equal to the pattern, in 29.8 s. No reformat needed.
- **Drive A and VICE** stop exactly at track 1: the same recalibration lands right there.
- **The rule for any code that steps the head:** the mechanical stop is not track 1 on every 1541. Only a header read away from the stop says where the head is. `srv4` now reports the last header's track in its `$FF` record, and the host aims a recalibration at track 9 or higher and learns its offset from a header there (`docs/design/fast2.md`, path step 4, "The stop is not track 1"). With that: physical `--seq 2,19,1r,1,2,19,25,31,1r,19` and `2,17,19,1r,2,17,1,35,1r,2,18`, 0 failures, every recalibration learns an offset of -2; drive A, offset 0, 0 failures.
- **How far it can be (owner, 2026-11-30):** a physical stop can sit as far back as track -2, three tracks below track 1. Aiming at track 9 keeps every such drive in zone 1 (the head lands on 6 at worst), which is why `srv5`'s QUIT parks there: the DOS's reset sets zone 1's density and learns its track from the first header it reads.

### 2026-11-30, physical 1541: the GCR byte latch must be read in the sync, and no byte skipped between reads (fast2 session)

A raw track map (`experiments/gcr/probe5.s`, `hw4.py --probe`) read correctly under VICE but wrong on the physical JiffyDOS 1541.

- **The first byte after a sync.** Without a read of `$1C01` while still in the sync, before `clv`, o0 came back one byte late.
- **Skipped bytes.** With o1 left unread between the reads of o0 and o2, o2 was stale.

With both fixed, 19 of 19 sectors on track 19 mapped with their headers' sector numbers, and every zone mapped. Drive A and VICE showed neither effect. Code that only counts byte-readies (`srv5`'s header-gap count) is not affected. Results: `docs/design/fast2.md`, "R4 measured".

### 2026-12-02, FNX-1591 (JiffyDOS 6.0 1581 ROM, bus 10): Krill's 1581 entry points are stock (fast2 session)

ROM `$8000-$FFFF` read over IEC by `M-R` (`hw4.py --mr 8000-FFFF`, 8 x 128 bytes a script; about 30 s; the dump stays local, never in the repo) and compared with the stock 1581 ROM (318045-02). 1,183 bytes differ, in 12 regions: `$9244` (4), `$A6D1` (20, the ID string: "(C) 1989 JIFFYDOS 6.0 1581"), `$ABC8` (60), `$AC75` (3), `$AC88` (14), `$AF8C` (1), `$C160` (3), `$C5AF` (4), `$D580` (9), `$E000` (1,094), `$FEFF` (1), `$FF97` (4). Every address Krill's loader 1.94 relies on is unchanged: the job vectors at `$FF00`, `STROBE_CONTROLLER` `$FF54`, `RESET_TIMERB` `$CB9F`, the '8' at `$A6E9` that `install.s` detects a 1581 by, and the CMD probes at `$FEA4`/`$FEF0`, so detection takes the 1581 path. Krill's `drivecode1581.s` should run on this drive unchanged; not yet run.

### 2026-12-02, srv81 on the FNX-1591 and on drive B as a 1581 (fast2 session)

`hw4 --srv 81 --put-only`, System Mode NTSC-50: 0 failures and 20.4 ms a block on the FNX-1591 (bus 10, external bus, the physical 1541 attached but powered off: no effect on the bus) and on the Ultimate's drive B as a 1581 (stock ROM, internal bus, a blank D81 and a random one). Tracks 1, 39, 40, 41 and 80, both sides; the DOS answers afterwards. Details in `docs/design/fast2.md`, "srv81 measured".

### 2026-12-02, firmware 1.1.0: request bodies dropped after a System Mode toggle (fast2 session)

After a System Mode change the Ultimate kept answering, but bulk transfers into it failed until a power cycle: every POST upload answered "Cannot open file" (drive A d64s included), and an FTP `STOR` reset the connection and left an empty file. PUTs and FTP deletes still worked. After a `STOR` the FTP server's replies drift by one: use one connection per operation. The `/Temp` RAM disk was full ("DISK IS FULL" on a create). Workaround in `hw4`: `--b-blank` makes the D81 on the firmware's side (`PUT /v1/files/<path>:create_d81`), mounts it by path and deletes it after; it refuses a name that exists. A power cycle cleared the fault.

### 2026-12-02, the FNX-1591's disk and drive B's DOS write (fast2 session)

The disk in the FNX-1591 ("VOL", ID `BB`, format `3D`) lists an empty directory and 0 blocks free: its BAM entries are all zero, so the DOS refuses a write with 67 (`hw4 --jload --jtest`, which scratched nothing it had not written). It was most likely so before these runs: srv81 never writes, and no DOS write reached the disk before the first listing. Not validated or formatted: that is the owner's call. On drive B as a 1581 (a blank D81 the firmware made, after a power cycle, bus Internal), the DOS's write of a 79-block test file (`--jtest 78`, KERNAL `CHROUT` through the rig's script) did not finish in 600 s; the open, a directory `LOAD` and 40 `U1` reads before it were fine. Cause not found.

### 2026-12-02, a 1581 loses what is in its track cache at a reset (fast2 session)

The owner gave us every medium on the hardware side. `N0:FAST2,BB` on the FNX-1591 (bus 10) answered 00 after 96.8 s, yet the next run (each `hw4` run starts with a reset: the DOS's 73) read track 40 all zero: `LOAD "$"` failed (KERNAL code 14; the error channel 74), `V0` answered 73 (DOS MISMATCH). The 1581 keeps the header and BAM it writes in its track cache, marked dirty (`$87` bit 7), and writes them back only when the head leaves the track; a reset drops them. The same `N0` followed by `U1` reads of tracks 1 and 2 (`op_flush` in `hw4`, now after every DOS write it makes) left a readable disk. The disk's earlier all-zero BAM (entry above) is most likely the same loss. Anything that writes a 1581 through its DOS and may reset it (QUIT, a C64 reset, the kernel module) must make the drive leave the track first or run its `TRKWRT` job; srv81 does the latter at session start (fast2.md).

JiffyDOS on the FNX, KERNAL `LOAD` of a 79-block file (timed by CIA2's timers counting cycles; JiffyDOS holds IRQs off, so the jiffy clock stops): 38.8 to 42.8 ms a block, 5.8 to 6.4 KB/s, open and directory search included (fast2.md, srv81).

### 2026-12-08, the resident LOAD hook on the physical 1541: gate passed (hardware session)

C64 Ultimate (firmware 1.2.1), JiffyDOS KERNAL and drive ROM, 1 MHz, PAL timing as the kit read it, drive 8 alone on the bus (`tools/hw/busscan.py`), `tools/hw/loadkit.py run --soak 20`, a 177-block file, screen blanked by the hook.

- `loader/int` 1051c8a: 28 of 28 steps. About 5,220 to 5,350 B/s. Every LOAD uploaded the drive code again, because the kit read the error channel after each one.
- `loader/int` ece0a64 (the same disk image; the kit now skips that read before half the LOADs): 28 of 28, 11 of them on the resident drive side. Fresh 8.60 s (5,225 B/s), repeat 8.25 s (5,450 B/s). The ROM's LOAD of the same file: 18.8 s.
- VICE with the JiffyDOS ROMs runs the same kit about 10 % faster (7.85 s fresh, 7.50 s repeat). Cause not investigated.
- With a second drive answering on the bus, 28 of 28 loads were correct through the KERNAL fallback (about 2,400 B/s).

### 2026-12-08, DTB 1.1 on the physical 1541 with the LOAD hook (hardware session)

Same machine and drive as the entry above (JiffyDOS KERNAL and drive ROM, drive 8 alone). `tools/hw/dtbhw.py` (`loader/int` f0c7292): DTB 1.1 unmodified at its defaults, hook and DTB placed by DMA, the disk formatted by the C64 first, one F3 SAVE and one F5 LOAD per session. SAVE is the ROM's in every run.

| System Mode | LOAD | SAVE (ROM) |
|---|---|---|
| NTSC-50, hook (two sessions) | 8.5 s, 5,289 B/s, 13x | 48.5 s, 927 B/s |
| PAL, hook | 8.5 s, 5,289 B/s, 13x | 48.5 s, 927 B/s |
| NTSC-50, no hook (JiffyDOS) | 11.9 s, 3,778 B/s, 9x | 48.5 s, 927 B/s |

After each LOAD the bytes at `$2000-$9FFF` and `$C000-$CF9B` matched DTB's fill, which had been wiped first (`$A000-$BFFF` is not readable by DMA with BASIC in). The data file was laid out by the JiffyDOS drive's SAVE, so these are not yet comparable with a stock-ROM drive's score.

### 2026-12-09, stock DOS ROM in the physical 1541 (stock and JiffyDOS C64 KERNAL)

The drive's JiffyDOS DOS ROM was swapped back to the stock one (`73 cbm dos v2.6 1541`).

- DTB 1.1, stock KERNAL and stock drive (`tools/hw/dtbhw.py --kernal stock`): hook LOAD 9.0 s, 4,995 B/s (12x), NTSC and PAL, bytes correct; no hook 112.5 s, 400 B/s (DTB's 1x, so the harness agrees with DTB); ROM SAVE about 371 B/s.
- DTB 1.1, JiffyDOS KERNAL and stock drive, freshly formatted disk: hook LOAD 9.1 s, 4,940 B/s; SAVE 340 B/s.
- Load kit, JiffyDOS KERNAL and stock drive (`loadkit.py run --soak 20`, 28 steps): PASS, 0 failed steps. Fast LOAD 8.2-8.8 s (5,100-5,450 B/s) cold, warm and after a ROM LOAD (113 s, 397 B/s); the missing-file step falls back cleanly (reason 6, error 62).
- One unexplained hang: the first run of that kit on this drive hung on step 1 (cold hook LOAD never finished in 1,395 s), and a later attempt failed to install (the ROM's own LOAD of H gave file not found). The disk had been written with the Keymaster nibbler and track 19 repaired with `mcdup.sh`; it had not been read back with the ROM LOAD before the run. After rewriting the same image the same way and checking both files with `stockload.py` (H, and X which takes about 112 s), the short run (8 of 8) and the full run (28 of 28) passed. The emulator run of the same ROM mix passed throughout. Treat it as a bad copy until it repeats; if it does, the thing to learn is why the hook did not fall back.
- `stockload.py` now takes a first-read wait (for stock-speed loads of big files) and no longer compares `$A000-$BFFF`, which reads back as ROM.

### 2026-12-12, renumbering the 1581 clone in software (fast2 session; `tools/hw/renum81.py`)

The 1581 clone (device 10, `73,(C) 1989 JIFFYDOS 6.0 1581`) and the 1541 (8) both on the bus. `OPEN15,10,15` then `PRINT#15,"U0>"+CHR$(12)` moves the 1581: 10 stops answering and 12 answers. The 1541 goes to 9 by the `M-W` of `$0077/$0078` (`$29/$49`) from 2026-11-02. Both swaps worked in one run (8 and 9 answering). The numbers do **not** survive the Ultimate's machine reset or reboot (the restore at the end of a run): the next scan found 8 and 10 again. So a run renumbers after its last reset, from BASIC through the key buffer, not before the hook is loaded by `run_prg`. Do not send `UI` on a renumbered drive: the program hung there (a `UI` resets a 1581 and probably renumbers it back).

### 2026-12-11, where a hooked LOAD's setup goes (fast2 session)

`tools/hw/loadtime.py` (JiffyDOS KERNAL, stock drive, loader/int at 30ae4ef, debug stream, lock held, 0 lost packets). From the keys to the first data block is about 970 ms, the same for any file, and it is the whole of setup: SRCHNG, then `kboot` (M-R, four 32-byte M-Ws of boot.s's 126 bytes, M-E, by the KERNAL's serial calls: 291 ms, 4,381 edges, 23 ATN edges); `pboot`, the stage-one stream by CLK/DATA with no ATN (132 ms, about 320 bytes at 52 us a bit); `hfst`, srv5's fast stage in seven ATN-clocked chunks (about 275 ms with the gaps); the session check `pss` (about 70 ms); then 146 ms to the first block (the drive's seek to 18 and the directory read), and a second directory-track read 210 ms later (block 0 alone). The two long bursts in a DTB timeline (1,700 ms for 291 ms, 2,000 ms for 132 ms) are `kboot` and `pboot`; the bursts after them are the upload, not DTB. Raw: `build/lt_setup_e67b266.json`.

### 2026-12-11, the burst LOAD on the physical 1541 (fast2 session)

Stock DOS ROM, JiffyDOS KERNAL, NTSC-50, drive 8 alone, drive A off. DTB 1.1 (`tools/hw/dtbhw.py`, seven runs): LOAD 8,028 to 8,174 B/s (5.5 to 5.6 s), SAVE 3,079 B/s, 0 bad bytes; the build before it 6,158 B/s. `tools/hw/saverep.py --seed 2` (d7d67d2's loader): four files of 149 blocks saved over the whole disk and loaded back in 5,023, 5,135, 5,332 and 5,766 ms (7,534 to 6,564 B/s, outer tracks to inner), no byte wrong. At b2a20f5, DTB once each: 8,174 B/s (JiffyDOS KERNAL, NTSC-50), 8,028 (PAL), 8,325 (stock KERNAL, NTSC-50). One earlier run stopped after two files on a REST timeout, not the loader. The design: "The burst" in `docs/design/fast2.md`.

### 2026-12-10, the hook's fast SAVE on the physical 1541 (save session)

Same machine and stock DOS ROM, drive 8 alone, drive A off. DTB 1.1 (`tools/hw/dtbhw.py`, six runs, the disk formatted before each, LOAD's bytes compared after): SAVE 3,038 to 3,122 B/s (14.4 to 14.8 s; the ROM's on this drive: 340 B/s with the JiffyDOS KERNAL), LOAD of the same file 5,167 to 5,289 B/s. `tools/hw/saverep.py` twice: four files of 149 blocks each, saved over the whole disk and loaded back, no byte wrong. From the debug stream (`tools/hw/savetime.py`): 56.5 ms a block, 111 to 115 ms where the track changes, OPEN about 1.55 s and CLOSE 1.76 s (the DOS's). The branch and the figures' history: `docs/design/fast2-save-plan.md`. One "66, illegal track or sector" on the first run, after a format; not seen since `dtbhw` checks the format.

