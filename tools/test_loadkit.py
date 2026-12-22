"""tools/hw/loadkit.py against the fake Ultimate (no emulator, no hardware). The C64 program itself runs in
experiments/gcr/test_hwkit.py (VICE)."""
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "hw"))
sys.path.insert(0, HERE)

import bench  # noqa: E402
import loadkit  # noqa: E402
import ultimate  # noqa: E402

KIT = {"prg": bytes([1, 8, 0]), "soak": 2, "nblk": 177, "runid": 4660}


def bench_env(test):
    """A lock dir with a live-looking ultimate hold and a bench file of its own, for this test only."""
    d = tempfile.mkdtemp()
    test.addCleanup(shutil.rmtree, d)
    with open(os.path.join(d, "ultimate.holder"), "w") as f:
        f.write("tester pid 1 mode x\n")
    lk = open(os.path.join(d, "ultimate.lock"), "w")     # the hold itself: with-lock's flock
    import fcntl
    fcntl.flock(lk, fcntl.LOCK_EX)
    test.addCleanup(lk.close)
    test.lockfile = lk
    env = {"BREADBIN_LOCKDIR": d, "BREADBIN_BENCH": os.path.join(d, "bench.json"), "BREADBIN_LOCK_HELD": " ultimate=x"}
    old = {k: os.environ.get(k) for k in env}
    os.environ.update(env)
    test.addCleanup(lambda: [os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)
                             for k, v in old.items()])


class Harness(unittest.TestCase):
    def setUp(self):
        bench_env(self)

    def go(self, failed=(), tamper=None, writer=None, soak=2, declare=True):
        kit = dict(KIT, soak=soak)
        fake = loadkit.fake_server(kit, failed)
        self.addCleanup(fake.stop)
        self.fake = fake
        if tamper:
            tamper(fake)
        if declare:
            bench.record(ultimate.Ultimate(fake.host, port=fake.port))
        self.log, self.slept = [], []

        def sleep(s):
            self.slept.append((s, len(fake.requests)))
        u = ultimate.Ultimate(fake.host, port=fake.port)
        code, res = loadkit.run(u, kit, 600, self.log.append, writer, sleep=sleep)
        return fake, code, res

    def test_pass_and_restore(self):
        fake, code, res = self.go()
        self.assertEqual((code, res["passed"], len(res["steps"])), (0, True, 10), self.log)
        self.assertEqual(fake.configs[loadkit.SOFTIEC], "UCI Only", "put back")
        paths = [r[1] for r in fake.requests]
        self.assertTrue(any("drives/a:off" in p for p in paths))
        self.assertTrue(any("drives/a:on" in p for p in paths))
        self.assertFalse(any("flash" in p for p in paths))

    def test_no_contact_during_the_run(self):
        """Nothing between run_prg and the end of the fixed wait; then one read of the results."""
        fake, _, _ = self.go()
        at = [n for s, n in self.slept if s == 600][0]
        self.assertIn("runners:run_prg", fake.requests[at - 1][1])
        self.assertIn("readmem", fake.requests[at][1])
        self.assertIn("reboot", " ".join(r[1] for r in fake.requests[:at]), "the software IEC takes a reboot")
        self.assertEqual(sum("readmem" in r[1] for r in fake.requests), 2, "results and screen, once")

    def test_fail(self):
        _, code, res = self.go(failed=(2,))
        self.assertEqual((code, res["passed"]), (1, False), self.log)
        self.assertTrue(any("disk ID" in line and "FAIL" in line for line in self.log), self.log)

    def test_incomplete_and_garbage(self):
        def hung(f):
            def on(a, n):
                if a == loadkit.RES:
                    b = bytearray(loadkit.fake_block(2, runid=KIT["runid"]))
                    b[4] = 0
                    f.poke(loadkit.RES, bytes(b))
            f.on_readmem = on
        _, code, res = self.go(tamper=hung)
        self.assertEqual((code, res["passed"]), (2, False), self.log)

        def nothing(f):
            f.on_readmem = None
        fake, code, res = self.go(tamper=nothing)
        self.assertEqual((code, res["passed"]), (2, False), self.log)
        self.assertEqual(fake.configs[loadkit.SOFTIEC], "UCI Only")

    def test_a_missing_step_is_not_a_pass(self):
        """The C64 says P, but the soak asked for is not all there."""
        self.assertTrue(loadkit.parse(loadkit.fake_block(2), 2, 0)["passed"])
        b = bytearray(loadkit.fake_block(2))
        b[5] -= 1
        self.assertFalse(loadkit.parse(bytes(b), 2, 0)["passed"])

    def test_a_repeat_load_that_uploaded_again_is_not_a_pass(self):
        """The C64 says P, but a step that follows a quiet LOAD did not find the drive side resident."""
        self.assertEqual(loadkit.resident_steps(4), [2, 10, 12])
        b = bytearray(loadkit.fake_block(2))
        b[32 + 32 * 1 + 30] = 0
        self.assertFalse(loadkit.parse(bytes(b), 2, 0)["passed"])

    def test_an_older_runs_results_are_no_result(self):
        """run_prg can answer ok and load nothing; RAM keeps the last run's PASS."""
        for old in (loadkit.fake_block(0, runid=KIT["runid"]), loadkit.fake_block(2, runid=1)):
            def stale(f, old=old):
                f.on_readmem = lambda a, n: f.poke(loadkit.RES, old) if a == loadkit.RES else None
            _, code, res = self.go(tamper=stale)
            self.assertEqual((code, res["passed"]), (2, False), self.log)
            self.assertIn("older run", res["error"])

    def test_refusals(self):
        """Before anything is written or run, and with nothing changed."""
        for item, value in ((loadkit.KERNALROM, "stock.bin"), (loadkit.CPUSPEED, "48"), (loadkit.SOFTIEC, None)):
            def tamper(f, item=item, value=value):
                if value is None:
                    del f.configs[item]
                else:
                    f.configs[item] = value
            with self.assertRaises(loadkit.Refused):
                self.go(tamper=tamper, writer=lambda k, lg: self.fail("wrote the disk"))
            self.assertEqual((self.fake.runs, self.fake.config_puts), ([], []))

        def printer(f):
            f.drive_enabled["printer"] = True
        with self.assertRaises(loadkit.Refused):
            self.go(tamper=printer)
        self.assertFalse(self.fake.runs)

    def test_the_writer_leaves_the_stock_kernal(self):
        def writer(kit, log):
            self.fake.configs[loadkit.KERNALROM] = ""
        with self.assertRaises(loadkit.Refused):
            self.go(writer=writer)
        self.assertFalse(self.fake.runs)
        self.assertEqual(self.fake.configs[loadkit.KERNALROM], "JiffyDOS-C64.bin")

    def test_restore_only_what_changed(self):
        def off(f):
            f.drive_enabled["a"] = False
            f.configs[loadkit.SOFTIEC] = "Disabled"
        fake, code, _ = self.go(tamper=off)
        self.assertEqual(code, 0, self.log)
        self.assertEqual(fake.config_puts, [])
        self.assertFalse(any(r[1].endswith((":on", ":off", ":reboot")) for r in fake.requests), fake.requests)

    def test_an_interrupt_waits_for_the_disk_write(self):
        """A SIGTERM to the harness during the write: the script and its EXIT trap still finish."""
        with tempfile.TemporaryDirectory() as tmp:
            script, done = os.path.join(tmp, "w.sh"), os.path.join(tmp, "restored")
            with open(script, "w") as f:
                f.write("#!/bin/sh\ntrap 'echo x > %s' EXIT\nkill -TERM %d\nsleep 1\n" % (done, os.getpid()))
            os.chmod(script, 0o755)
            before = signal.getsignal(signal.SIGTERM)
            with self.assertRaises(SystemExit):
                loadkit.write_disk({"sha256": "0", "paths": {"d64": "x"}}, lambda m: None, script)
            self.assertTrue(os.path.exists(done))
            self.assertEqual(signal.getsignal(signal.SIGTERM), before)
            with open(script, "w") as f:
                f.write("#!/bin/sh\nexit 2\n")
            with self.assertRaises(loadkit.Refused):
                loadkit.write_disk({"sha256": "0", "paths": {"d64": "x"}}, lambda m: None, script)

    def test_failed_disk_write_restores(self):
        """write-physical.sh leaves the drives and the software IEC otherwise; a failure still puts them back."""
        def writer(kit, log):
            self.fake.configs[loadkit.SOFTIEC] = "Enabled"
            raise OSError("no nibbler")
        with self.assertRaises(OSError):
            self.go(writer=writer)
        self.assertEqual(self.fake.configs[loadkit.SOFTIEC], "UCI Only", self.log)
        self.assertFalse(self.fake.runs, "no run after a failed write")

    @unittest.skipUnless(shutil.which("ca65"), "no ca65")
    def test_cli_dry_run_never_uses_the_environment(self):
        with tempfile.TemporaryDirectory() as tmp:
            old = os.environ.get("BREADBIN_ULTIMATE")
            os.environ["BREADBIN_ULTIMATE"] = "192.0.2.1:9"   # TEST-NET: a use of it would fail
            try:
                self.assertEqual(loadkit.main(["run", "--dry-run", "--soak", "1", "--out", tmp]), 0)
            finally:
                if old is None:
                    del os.environ["BREADBIN_ULTIMATE"]
                else:
                    os.environ["BREADBIN_ULTIMATE"] = old

    def test_pattern(self):
        """No two 254-byte blocks alike, so swapped blocks cannot pass."""
        p = loadkit.pattern(loadkit.FLEN)
        blocks = [p[i:i + 254] for i in range(0, len(p), 254)]
        self.assertEqual(len(set(blocks)), 177)


class Bench(unittest.TestCase):
    """T1: a harness refuses to start on a bench that is not the declared one."""
    def setUp(self):
        bench_env(self)
        self.fake = loadkit.fake_server(KIT)
        self.addCleanup(self.fake.stop)
        self.u = ultimate.Ultimate(self.fake.host, port=self.fake.port)

    def test_the_declared_bench_passes(self):
        bench.record(self.u, {"8": {"label": "TEST", "sha256": "ab"}})
        bench.check(self.u, {"8": "ab"})

    def test_no_file_refuses(self):
        with self.assertRaisesRegex(loadkit.Refused, "no bench-state file"):
            bench.check(self.u)

    def test_a_changed_config_refuses_and_nothing_runs(self):
        bench.record(self.u)
        self.fake.configs[loadkit.BUSID] = "10"
        with self.assertRaisesRegex(loadkit.Refused, "Drive Bus ID is '10', declared '9'"):
            loadkit.check_machine(self.u)
        with self.assertRaises(loadkit.Refused):
            loadkit.run(self.u, KIT, 600, lambda m: None, sleep=lambda s: None)
        self.assertFalse(self.fake.runs)

    def test_a_drive_switched_on_refuses(self):
        bench.record(self.u)
        self.fake.drive_enabled["b"] = not self.fake.drive_enabled.get("b")
        with self.assertRaisesRegex(loadkit.Refused, "drive b is"):
            bench.check(self.u)

    def test_the_wrong_or_an_unknown_disk_refuses(self):
        bench.record(self.u, {"8": {"label": "OLD", "sha256": "aa"}})
        with self.assertRaisesRegex(loadkit.Refused, "physical drive 8 holds aa, the run needs bb"):
            bench.check(self.u, {"8": "bb"})
        with self.assertRaisesRegex(loadkit.Refused, "physical drive 9 holds an unknown disk"):
            bench.check(self.u, {"9": "bb"})

    def test_no_live_hold_refuses(self):
        bench.record(self.u)
        os.unlink(os.path.join(os.environ["BREADBIN_LOCKDIR"], "ultimate.holder"))
        with self.assertRaisesRegex(loadkit.Refused, "no live ultimate hold"):
            bench.check(self.u)

    def test_a_stale_holder_file_is_not_a_hold(self):
        bench.record(self.u)
        self.lockfile.close()                         # with-lock killed: holder file left, lock free
        with self.assertRaisesRegex(loadkit.Refused, "no live ultimate hold"):
            bench.check(self.u)

    def test_valid_json_that_is_not_an_object_is_unreadable(self):
        with open(bench.path(), "w") as f:
            f.write("null")
        with self.assertRaisesRegex(loadkit.Refused, "unreadable"):
            bench.check(self.u)
        bench.record(self.u)
        with open(bench.owners_path(), "w") as f:
            f.write("[]")
        with self.assertRaisesRegex(loadkit.Refused, "roster unreadable"):
            bench.owners()
        with self.assertRaisesRegex(loadkit.Refused, "pid or a container"):
            bench.disown(container="")

    def test_record_keeps_the_physical_disks(self):
        bench.record(self.u, {"8": {"label": "A", "sha256": "aa"}})
        st = bench.record(self.u)
        self.assertEqual(st["physical"]["8"]["sha256"], "aa")
        self.assertEqual(st["lock"], "tester pid 1 mode x")

    def test_record_needs_a_live_hold(self):
        os.environ["BREADBIN_LOCK_HELD"] = ""
        with self.assertRaisesRegex(loadkit.Refused, "no live ultimate hold"):
            bench.record(self.u)
        self.assertFalse(os.path.exists(bench.path()))

    def test_a_corrupt_file_refuses_check_and_record_rewrites_it(self):
        with open(bench.path(), "w") as f:
            f.write("{half")
        with self.assertRaisesRegex(loadkit.Refused, "unreadable.*bench.py record"):
            bench.check(self.u)
        bench.record(self.u)
        bench.check(self.u)
        self.assertEqual([x for x in os.listdir(os.path.dirname(bench.path())) if "bench.json." in x
                          and not x.endswith(".lock")], [])

    def test_a_mismatch_says_how_to_redeclare(self):
        bench.record(self.u)
        self.fake.configs[loadkit.BUSID] = "10"
        with self.assertRaisesRegex(loadkit.Refused, "owner runs tools/hw/bench.py record"):
            bench.check(self.u)


class Roster(unittest.TestCase):
    """T1: an owner for each long-lived process and container; census flags what nobody owns."""
    def setUp(self):
        bench_env(self)
        self.p = subprocess.Popen(["sleep", "60"])
        self.addCleanup(lambda: (self.p.kill(), self.p.wait()))

    def test_unowned_then_owned_then_gone(self):
        c = bench.census(0, kinds=("sleep",), running={})
        self.assertIn(self.p.pid, [u.get("pid") for u in c["unowned"]])
        bench.own("release desk", "a test sleeper", pid=self.p.pid)
        c = bench.census(0, kinds=("sleep",), running={})
        self.assertNotIn(self.p.pid, [u.get("pid") for u in c["unowned"]])
        self.assertEqual([o["owner"] for o in c["owned"]], ["release desk"])
        self.p.kill(); self.p.wait()
        c = bench.census(0, kinds=("sleep",), running={})
        self.assertEqual(len(c["gone"]), 1)
        self.assertEqual(bench.disown(pid=self.p.pid), [c["gone"][0]["id"]])
        self.assertEqual(bench.owners(), {})

    def test_a_reused_pid_is_not_the_owned_process(self):
        k = bench.own("someone", pid=self.p.pid)
        ro = bench.owners(); ro[k.rsplit(":", 1)[0] + ":1"] = ro.pop(k)   # same pid, another start time
        bench.write_json(bench.owners_path(), ro)
        c = bench.census(0, kinds=("sleep",), running={})
        self.assertIn(self.p.pid, [u.get("pid") for u in c["unowned"]])
        self.assertEqual(len(c["gone"]), 1)

    def test_containers_and_the_age_floor(self):
        now = time.time()
        run = {"aaa111": ("old", now - 7200), "bbb222": ("new", now - 60)}
        c = bench.census(1, kinds=(), running=run)
        self.assertEqual([u["name"] for u in c["unowned"]], ["old"])
        bench.own("vice pool", container="aaa", running=run)
        self.assertEqual(bench.census(1, kinds=(), running=run)["unowned"], [])
        with self.assertRaises(loadkit.Refused):
            bench.key(container="zzz", running=run)

    def test_a_corrupt_roster_refuses_and_says_how_to_recover(self):
        with open(bench.owners_path(), "w") as f:
            f.write("[")
        for call in (lambda: bench.own("x", pid=self.p.pid), lambda: bench.disown(pid=self.p.pid),
                     lambda: bench.census(0, kinds=(), running={})):
            with self.assertRaisesRegex(loadkit.Refused, "roster unreadable.*own each helper again"):
                call()

    def test_concurrent_owns_all_land(self):
        ps = [subprocess.Popen(["sleep", "60"]) for _ in range(6)]
        self.addCleanup(lambda: [(q.kill(), q.wait()) for q in ps])
        env = dict(os.environ, PYTHONPATH=os.path.join(HERE, "hw"))
        own = [subprocess.Popen([sys.executable, os.path.join(HERE, "hw", "bench.py"), "own", "--pid", str(q.pid),
                                 "--owner", "t%d" % i], env=env, stdout=subprocess.DEVNULL) for i, q in enumerate(ps)]
        self.assertEqual([o.wait() for o in own], [0] * 6)
        self.assertEqual(len(bench.owners()), 6)

    def test_a_podman_failure_is_a_harness_failure(self):
        d = tempfile.mkdtemp(); self.addCleanup(shutil.rmtree, d)
        with open(os.path.join(d, "podman"), "w") as f:
            f.write("#!/bin/sh\necho boom >&2\nexit 125\n")
        os.chmod(os.path.join(d, "podman"), 0o755)
        path = os.environ["PATH"]; self.addCleanup(os.environ.__setitem__, "PATH", path)
        os.environ["PATH"] = d + os.pathsep + path
        with self.assertRaisesRegex(RuntimeError, "podman ps exited 125: boom"):
            bench.podman_running()
        self.assertEqual(bench.main(["census"]), 2)

    def test_record_leaves_the_roster_alone(self):
        fake = loadkit.fake_server(KIT); self.addCleanup(fake.stop)
        bench.own("x", pid=self.p.pid)
        bench.record(ultimate.Ultimate(fake.host, port=fake.port))
        self.assertEqual(len(bench.owners()), 1)


if __name__ == "__main__":
    unittest.main()
