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
