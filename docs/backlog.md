# Loader backlog (after the release)

Front of the queue, in order. The owner set the order on 2026-12-17.

1. **Typer music.** The typer is silent in this release (owner, 2026-12-17: out of timebox). This is backlog
   #1 after the release party: "polish we deserve but just can't block on unbounded". The owner has
   informally asked LukHash for a tune donation; it does not block anything. If a tune arrives, it lands
   and the loader is tagged again. Its credit names the tune, its author and its licence or terms
   explicitly, as every credit line does.
2. **Wrong block count costs about 30 s.** When a directory entry's block count is wrong, the hook's LOAD
   takes about 30 s longer. Owner: fix after the release. Fable raised it in the post-attack review (Q2).
   Fixed in `ld.s` under VICE (`docs/design/fast2.md`, "The directory's count is a bound"): the count bounds
   the prediction and the chain's end is the file's. Open: a hardware pass (both builds; the screen-on build
   keeps the count once it has rescued a block). Known limits, not fixed:
   - a count past what fits below `$D000` (203 or more from `$0801`, every count of 256 or more) still goes
     to the ROM (rst 7);
   - a count too long still writes predicted blocks between the file's true end and the count's extent, as
     v1.0 did; the difference is that the LOAD now ends fast and reports success;
   - the screen-on build keeps the strict rule (the count must hold) once it has rescued a block, so on
     hardware a wrong count there will often still be the ROM's;
   - a count too short loads in chain order (about 0.1 s a block at interleave 10);
   - a looped chain that does not come back to the file's first track runs to the memory limit (about 200
     commands) before it fails.
3. **The 18/0 drop: hardware proof.** `idck` takes the disk ID from the first directory block and no longer
   reads 18/0 (74b1d30). Owner: keep it, and prove it in the post-Fable hardware pass (Q1).
4. **42-block golf.** Not now (owner, Q3). It is listed here so it is not lost.
5. **The stock TKSA race on a missing name.** The stock KERNAL's TKSA (`$EDD6`) waits for the drive's
   CLK with no timeout. When the drive has no channel to talk on (after `62, FILE NOT FOUND`), the stock
   1541 DOS pulls CLK and releases it about 56 µs later (`$E8F4`, then `$E909` returns, then `$EA4E`). A badline
   or sprite DMA during the C64's poll can miss that pulse, and the LOAD then never returns. This is stock
   behavior: under VICE, a ROM-only `LOAD"NOPE"` with the hook never on the bus hung in 4 of 8 seeds (40
   rounds each). The hook reaches it only by handing a missing name to the ROM (rst 6). A possible
   mitigation is for the hook to answer FILE NOT FOUND itself when its directory read is conclusive. The
   cost is contract drift: the drive's error channel would show 00 rather than 62, and the hook's name
   matching would have to equal the DOS's exactly. Not for the release.
6. **dtbhw reads the hook's `rst` from ROM.** `rst` sits in the RAM under the KERNAL ($EE9C at v1.0).
   `tools/hw/dtbhw.py` pauses, writes $35 to $0001 and reads it by REST, but $00/$01 are the 6510's own port: a
   DMA write to $0001 lands in the RAM behind the port and never changes the banking, so the read returns the
   KERNAL's byte ($8D = 141 on the stock ROM, every run; the v1.0 claim run's "rst 141"). `rst_cram` ($DBE7) is
   only the colour RAM's default. Fix: a copy of `rst` below $D000 in the hook, or a tiny stub run on the CPU with
   $01=$35 that copies it down. Check every harness readmem that relies on writing $01. Found 2026-12-18.
7. **Sprites during LOAD (lab/hk-sprites, 411a06c).** A fuzz under VICE (2026-12-18, `tools/ci/hkfuzz.py`)
   found that every hook failure needs sprites on during the LOAD. Sprite DMA garbles the hook's bus
   probes on a JiffyDOS KERNAL plus JiffyDOS drive. The hook then declines, and the ROM LOAD it hands to
   corrupts bytes or hangs. A ROM LOAD with no hook fails more often. The stage contract excludes sprites,
   so this goes beyond the v1.0 claim. The fix turns sprites off from the first probe and puts them back
   on every way out: +6 B release, +15 B screen-on. Evidence: every Hook class, stock and JiffyDOS, OK;
   fuzz 69/69 on the seeds that failed before, and 53/53 valid fresh seeds. Known limits, owner's call
   whether to close them:
   - Screen-on build (b4b046d, 2026-12-19): a LOAD now keeps sprites off until srv5 is in a session
     (`hb4`), so they blink off through the setup (probes, I0, M-W/M-E, the boot stream): about 1 s
     (HookOn's I0-to-session times under VICE: median 1.02 s stock, 0.93 s JiffyDOS, worst 2.5 s). Before that, sprites came back for the setup, and `hkfuzz --on`
     with random sprites failed 23 of 24 JiffyDOS seeds with rst 2 (no "up" from the boot stream; a
     mask-00 control on the same seed passed). With the change: 24/24, HookOn and HookSaveOn* OK stock
     and JiffyDOS, test_hkboot OK. Sprites are back on for the transfer itself (24/24 says the ATN-paced
     receive tolerates them). The H81 build never reaches `hb4`: its sprites stay off to `hout`, untested.
   - The fuzz checks `$D015` and `$D011` after each reload (9886718; it kills a mutant without the
     `hout` restore). It only exercises successful LOADs: in the screen-on build `hb4` hides a lost
     `hout` restore. `HookOn.test_sprites` covers that: every sprite on through the fast path, a rescue
     after `hb4` (BADID, reason 10) and one before it (`nostart`: the stream's JSR fs5 left out, reason 3,
     the LOAD ends in an error as `Ld.test_no_session`'s may). OK stock and JiffyDOS; a mutant without
     `hout`'s restore fails there alone. The SAVE classes check the screen and sprites after a SAVE.
   - A decline after "ours", and the rst 12 decline, hand the ROM LOAD the caller's sprites, and that
     LOAD fails on its own with sprites on. Keeping them off across the ROM LOAD would need a restore in
     the stub.
   - A caller IRQ that rewrites `$D015` (a multiplexer) turns sprites back on during the probes. The
     restore also puts back the value saved at entry over whatever that IRQ set; `hout` did this before.
     The fuzz only poked `$D015` from the monitor.
   The old VICE models run since 01bc90d (KERNAL r3 pinned): 12/12. Not run: hardware.
8. **The no-disk hang (1.1, owner 2026-12-22: "The fix can hold for 1.1").** HookOn.test_nodisk hangs
   5/139 with 1.0.1's `ld.s`, 0/138 with v1.0's, in VICE; at the stock TKSA turnaround in the directory
   phase (`docs/design/release-1.0.1.md`, Known limits). Find the cause; try it on hardware.
9. **The hardware format waits a fixed stock-DOS time** (owner, 2026-12-22). A JiffyDOS 1541 formats in
   about 45 s; `dtbhw` waits 150 s. Key the wait to the drive ROM, or detect the end without a DMA read
   during IEC traffic.
