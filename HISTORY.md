# A note on this history

On 2026-12-17, before the first push, we rewrote this repository's history from 2026-12-15 onward. A draft
document in those commits contained a personal communication, and we keep personal communications out of the
public repository.

What changed: the communication's text is gone from every commit that carried it. Where it was quoted in a
document, a one-line note says it was kept out. A paragraph and one commit message that named its file were
reworded. Commit hashes cited in messages and documents were updated to the rewritten commits. Every
rewritten commit is signed again with the same key, and every commit whose content or message changed says
so in its message, pointing here.

What did not change: everything else in every commit, including all code. We made the rewrite after a
validation run had already passed on the original commits. The release disk built from the original and the
rewritten trees is byte-for-byte identical.

Gating runs made on the original commits. Each holds for the rewritten commits, whose code is unchanged:

- The release gates on the hook commit (originally 116b958), now 281cf2a: the VICE test classes (stock and
  JiffyDOS cells) and the review that closed its last blocker, to qualify the hook for release.
- The post-Fable hardware media series on that commit (DTB LOAD and SAVE on the Sony and Memorex disks,
  traced), checked against the pre-Fable baseline d0207ff (before the rewrite, unchanged) to close the Fable
  regression question: no slowdown, 0 bad bytes, 0 lost.
- Pair-control runs of LOAD followed by a directory listing on that commit, on VICE, to separate the hook's
  handover from ROM and drive behaviour.
- The hardware directory soak on the test-kit commit (originally 4c7c13d), now 26aec80, to check the
  handover on a real JiffyDOS 1541 before release. That commit changes only the test kit
  (experiments/gcr/hwkit.s, its test and tools/hw/loadkit.py) plus the docs above: the hook it builds is the
  hook commit's. That commit is a local test-tools commit and is not in the published history. Result,
  added after the tag: 108 of 108 steps passed on a JiffyDOS KERNAL with a JiffyDOS 1541 (Memorex disk),
  including 50 of 50 directory LOADs straight after a LOAD through the hook, each ending in drive status 00.
- The docs-only commits on top (originally ce25d12 and 6323a36), now 8ea4d9e and 6bc15d4, were accepted on
  the hook commit's gates, since they change no build input.

After the tag, the v1.0 release disk itself was copied to a physical JiffyDOS 1541 and verified sector by
sector, then checked with the JiffyDOS KERNAL and with the stock KERNAL: the directory, LOAD"*",8,1 and RUN
(the banner, with the hook installed) and the README reader. Every row passed. The logs of both runs are in
the v1.0 release's evidence archive.
