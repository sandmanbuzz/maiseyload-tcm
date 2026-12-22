# The loader repo's make targets: what tools/ci/run.sh calls inside the container.
#   make test-host                       host-only tests (no emulator)
#   tools/ci/run.sh dtb DTB_LOADER=.dtb/x.prg DTB_ARGS="--std ntsc"   DTB 1.1 in VICE (docs: tools/dtb.py)
#   tools/ci/run.sh test-only T="experiments.gcr.test_gcr_write.Hook"   VICE classes
HOST_TESTS = tools.test_gcr tools.test_gcr_drive tools.test_dtb tools.test_iecvice tools.test_loadkit tools.test_reldisk tools.test_preflight tools.test_with_lock tools.test_restsoak

all:
	@mkdir -p build

print-buildrev:
	@git rev-parse --short=7 HEAD 2>/dev/null || echo unknown

test-host:
	python3 -m unittest $(HOST_TESTS) -v

dtb: all
	python3 tools/dtb.py run $(if $(DTB_LOADER),--loader $(DTB_LOADER)) $(DTB_ARGS)

test-only: all
	python3 tools/ci/timed_unittest.py $(T) -v

clean:
	rm -rf build

.PHONY: all print-buildrev test-host test-only dtb clean
