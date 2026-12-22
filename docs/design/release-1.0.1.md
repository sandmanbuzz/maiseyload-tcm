# MAISEYLOAD 1.0.1: the record

The tracking record for the point release. The release note derives from it; it is not the note.
Owner's call, 2026-12-22: "quick mini-scope on it, knock it out, prove the patch, push"; after the demo,
"Ship it", with the no-disk hang below as a known limit ("The fix can hold for 1.1").

## Scope

1. `ld.s` (backlog 2): the directory's block count bounds the prediction; the chain's end is the file's.
   A grown chain that comes back to the file's first track is a loop (c6bb4a1, bfde40c).
2. `hookres.s` (backlog 7): sprites off (`$D015` saved, zeroed) from the first bus probe (`hm6`);
   restored at a decline (`hm9n`), at `hout`, and for screen-on LOADs at `hb4` (411a06c, b4b046d).

Unchanged from v1.0 (61c6396): `srv5.s`, the silencers, the boot stage. Not in scope: cartridge,
multi-drive, UX (1.1; multi-drive is the owner's committed 1.1 item).

## Evidence (receipts in the loader evidence set, `rel101/`)

- **Hardware DTB 1.1, owner-witnessed** (2026-12-22, 23:01Z run, the owner read the screen): physical
  1541, real media (Media II, formatted by the run), JiffyDOS KERNAL and JiffyDOS drive ROM, NTSC-50,
  1 MHz, release hook build (product files identical to 1e8cdb6). **LOAD 5.3 s, 8,482 B/s, 21x
  (21.21); SAVE 13.7 s, 3,281 B/s, 9x (8.89); 0 bad bytes, hook still installed.** `demo/demo-dtb.log`.
  An earlier run on 1e8cdb6 the same day gave the same figures to the byte (`hw/dtb.log`).
- **VICE gates.** Stock ROMs on c5950e6 (1e8cdb6 adds only the kit driver): 113 pass; reds F4, Srv4,
  Srv4Odd (known since v1.0) and HookOn.test_nodisk (below). JiffyDOS both sides on 1e8cdb6: 113 pass;
  same known reds; Release.test_autostart_list_and_reload timed out on a `LOAD"$"` after a hook LOAD
  (the stall below, which predates 1.0.1). `gate-stock2.*`, `gate-jiffy2.*`.
- **Mutants.** Removing `hm9n`'s `$D015` restore is killed by Hook.test_drive9_sprites. Removing `hb4`'s
  restore survives (cosmetic: sprites stay off until `hout`). `mut/`.
- **Hater round** (2026-12-22): no `ld.s` logic defect, no disk-write risk, every sprite exit traced as
  restoring. It blocked on the no-disk hang rate; the owner shipped with it as a known limit.

## Known limits

- **No-disk hang, in VICE.** HookOn.test_nodisk (LOAD with no disk in the drive) hangs at a low rate
  with the new `ld.s`: 5/139 pooled (rel 4/103, hook without the new hookres 1/36) against 0/138 with
  v1.0's `ld.s` (one-sided p about 0.03; `nodisk/`). The hang is in the directory phase (rst 10, no ID),
  before the changed `ld.s` code runs, at the stock KERNAL's TKSA turnaround, where no-hook stock
  controls also stall. Cause not found. Hardware not tested. Deferred to 1.1 (owner).
- **`LOAD"$"` after a hook LOAD can stall in VICE** at about 1-2% per delay step, with or without the
  hook, stock or JiffyDOS; v1.0 and main do it too (`sweep/`). Not seen on hardware.
- **Wrong block counts** (backlog 2): a count past what fits below `$D000` still goes to the ROM; a count
  too long writes predicted blocks past the file's true end (v1.0 did too) and now reports success; a
  count of 0 or too short loads slowly; a loop back to the file's first track ends rst 8, other loops
  rst 4/7 and the ROM then loops.
- **Sprites**: a caller's multiplexer gets a stale `$D015` back at restore, now also on the non-1541
  decline.

## Not covered

- Hardware: only the blanked release build, JiffyDOS both sides, NTSC-50, correct block counts. No
  hardware run of the screen-on build, the stock KERNAL or stock drive ROM, PAL, a bad count or a no-disk
  LOAD. The hardware directory soak was skipped (the kit has no disk-write path; approved since the diff
  does not touch IEC).
- The claim figure is JiffyDOS-everywhere, not the stock pair `docs/design/release.md` names for the
  claim run; the README's wording is the Release Desk's call.
- The SCRON build carries 2 bytes of padding before `qstub` (the release build 36).
