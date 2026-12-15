# breadbox loader

A fast loader and KERNAL LOAD/SAVE hook for the Commodore 64 and the 1541, split out of
[breadbox](https://github.com/sandmanbuzz/breadbin) (a Unix-like OS for the C64) with its history.
The name is a working one.

## What is here

- `experiments/gcr/`: the drive code (`srv5.s`), the standalone loader (`ld.s`, first stage `ldb.s`),
  the resident KERNAL LOAD/SAVE hook (`hook*.s`), the bus probe and the silencers, and the host tools
  that build them (`ldtool.py`, `ldboot.py`, `d64lay.py`). It is still laid out as the lab it grew in.
- `docs/design/fast2*.md`: the design notes and the measurements, oldest first in each section.
- `tools/`: the GCR model and its tests, the DTB harness (`docs/dtb.md`), the hardware scripts
  (`tools/hw/`), and the VICE and Ultimate test harness copied from breadbox.

## State

- 1541 (stock or JiffyDOS ROM): the product. LOAD and SAVE through the hook.
- 1581: guarded off. The hook declines it (status 12) and the KERNAL's own LOAD runs. The 1581 burst
  code builds only as an experiment; on a hardware clone every block still fails its checksum.
- Other drives on the bus: the bus probe declines when anything else answers, unless a silencer covers it.

## Build and test

Needs cc65 (ca65, ld65) and Python 3. The VICE tests run in the container from breadbox's CI
(`tools/ci/`, podman) and need the C64 and 1541 ROMs, which are not in the repo
(`tools/setup-vice-roms.sh`).

```sh
make test-host
python3 experiments/gcr/ldtool.py --blocks 20 --hook --out build/hook.d64
tools/ci/run.sh test-only T="experiments.gcr.test_gcr_write.Hook"
```

The lab classes that boot breadbox itself (`Lab`, `Srv5` and the like) need a breadbox image at
`build/breadbin.d64`; the loader and hook classes (`Ld*`, `Hook*`) do not.

## History

The first commit is a snapshot of breadbox's tree as of the commit before the loader's first, filtered
to the paths kept here, so the tools the loader was tested with are present from the start. Every later
commit is the loader's own, rewritten from breadbox's history; commit ids quoted in the notes are
breadbox's.

## Licence

MIT, as breadbox (`LICENSE`). Credits for borrowed ideas are in the file headers and in `docs/design/`.
