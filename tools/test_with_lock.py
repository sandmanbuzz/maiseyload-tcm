"""Tests for tools/with-lock under the system /bin/sh (dash on Debian: no file descriptors
above 9, which the first exclusive mode needed). Sleeps are short; -t takes whole seconds; skipped without flock(1)."""
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest

# A suite started in the background (land.sh under nohup or '&') inherits SIGINT ignored, and a signal ignored
# on entry stays ignored in every child sh: the Ctrl-C tests would then time out. A handler here is reset to
# the default across exec, so the children see SIGINT as a terminal would deliver it.
signal.signal(signal.SIGINT, signal.default_int_handler)

LOCK = os.path.join(os.path.dirname(os.path.abspath(__file__)), "with-lock")


@unittest.skipUnless(shutil.which("flock"), "needs flock(1)")
class WithLock(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.env = dict(os.environ, BREADBIN_LOCKDIR=self.dir.name, BREADBIN_VICE_SLOTS="3")
        self.env.pop("BREADBIN_LOCK_HELD", None)

    def run_lock(self, *args, env=None, **kw):
        return subprocess.run([LOCK, *args], env=env or self.env, capture_output=True, text=True, **kw)

    def start(self, *args, env=None):
        return subprocess.Popen([LOCK, *args], env=env or self.env, stderr=subprocess.DEVNULL)

    def test_exit_status_passes_through(self):
        self.assertEqual(self.run_lock("--", "sh", "-c", "exit 5").returncode, 5)
        self.assertEqual(self.run_lock("-x", "--emergency", "--", "sh", "-c", "exit 7").returncode, 7)

    def test_exclusive_works_with_many_slots(self):
        env = dict(self.env, BREADBIN_VICE_SLOTS="12")       # slots past fd 9
        self.assertEqual(self.run_lock("-x", "--emergency", "--", "true", env=env).returncode, 0)

    def test_plain_runs_share_up_to_the_cap(self):
        held = [self.start("--", "sleep", "2.5") for _ in range(3)]
        time.sleep(0.4)
        self.assertEqual(self.run_lock("-t", "1", "--", "true").returncode, 75)
        for p in held:
            p.wait()
        self.assertEqual(self.run_lock("-t", "5", "--", "true").returncode, 0)

    def test_exclusive_waits_for_runners_and_is_not_overtaken(self):
        log = os.path.join(self.dir.name, "order")
        sh = lambda tag, nap: ["--", "sh", "-c", f"echo {tag}-start >>{log}; sleep {nap}; echo {tag}-end >>{log}"]
        a = self.start(*sh("A", 1.2)); time.sleep(0.4)
        x = self.start("-x", "--emergency", *sh("X", 0.5)); time.sleep(0.4)
        b = self.start(*sh("B", 0))
        for p in (a, x, b):
            p.wait()
        self.assertEqual(open(log).read().split(), ["A-start", "A-end", "X-start", "X-end", "B-start", "B-end"])

    def test_exclusive_times_out_while_a_plain_run_holds_a_slot(self):
        held = self.start("--", "sleep", "2.5"); time.sleep(0.4)
        self.assertEqual(self.run_lock("-x", "--emergency", "-t", "1", "--", "true").returncode, 75)
        held.wait()

    def test_exclusive_needs_emergency_to_confirm(self):
        marker = os.path.join(self.dir.name, "ran")
        r = self.run_lock("-x", "--", "touch", marker)
        self.assertEqual(r.returncode, 2)
        self.assertIn("--emergency", r.stderr)
        self.assertFalse(os.path.exists(marker))            # refused before anything ran

    def test_emergency_alone_is_refused(self):
        r = self.run_lock("--emergency", "--", "true")
        self.assertEqual(r.returncode, 2)
        self.assertIn("goes with -x", r.stderr)

    def test_notice_says_how_impolite_the_slot_count_is(self):
        def notice(slots):
            env = dict(self.env, BREADBIN_VICE_SLOTS=str(slots))
            return self.run_lock("-x", "--emergency", "--", "true", env=env).stderr
        self.assertNotIn("guideline", notice(6))
        self.assertIn("six-slot guideline", notice(8))
        self.assertIn("impolite", notice(12) + notice(13))
        self.assertIn("DANGEROUS", notice(33) + notice(40))

    def test_over_the_ceiling_is_refused_before_anything_runs(self):
        for i in range(1, 70):                              # slot files vice.1.lock .. vice.69.lock
            open(os.path.join(self.dir.name, f"vice.{i}.lock"), "w").close()
        marker = os.path.join(self.dir.name, "ran")
        r = self.run_lock("-x", "--emergency", "--", "touch", marker)
        self.assertEqual(r.returncode, 2)
        self.assertIn("hard ceiling of 64", r.stderr)
        self.assertFalse(os.path.exists(marker))

    def test_forty_slots_run_as_a_nested_chain(self):
        for i in range(1, 40):                              # 40 slots: past fd 9, past the DANGEROUS line
            open(os.path.join(self.dir.name, f"vice.{i}.lock"), "w").close()
        r = self.run_lock("-x", "--emergency", "--", "true")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("DANGEROUS", r.stderr)

    def test_nesting(self):
        self.assertEqual(self.run_lock("--", LOCK, "--", "true").returncode, 0)
        self.assertEqual(self.run_lock("-x", "--emergency", "--", LOCK, "--", LOCK, "-x", "--emergency", "--", "true").returncode, 0)
        r = self.run_lock("--", LOCK, "-x", "--emergency", "--", "true")
        self.assertEqual(r.returncode, 2)
        self.assertIn("cannot take it exclusively", r.stderr)

    def test_ultimate_is_a_single_holder_and_no_holder_files_are_left(self):
        held = self.start("-r", "ultimate", "--", "sleep", "2.5"); time.sleep(0.4)
        self.assertEqual(self.run_lock("-r", "ultimate", "-t", "1", "--", "true").returncode, 75)
        held.wait()
        self.assertEqual([f for f in os.listdir(self.dir.name) if f.endswith(".holder")], [])

    def test_lock_dir_with_spaces_and_a_neighbouring_file_survive(self):
        # the holder list used to be split on spaces: "<dir>/my locks" made -x write over
        # and then delete an unrelated file named "<dir>/my"
        base = tempfile.mkdtemp(dir=self.dir.name)
        neighbour = os.path.join(base, "my")
        open(neighbour, "w").write("keep")
        env = dict(self.env, BREADBIN_LOCKDIR=os.path.join(base, "my locks"))
        self.assertEqual(self.run_lock("-x", "--emergency", "--", "true", env=env).returncode, 0)
        self.assertEqual(open(neighbour).read(), "keep")

    def test_exclusive_wait_is_bounded_by_t(self):
        held = [self.start("--", "sleep", "4") for _ in range(2)]
        time.sleep(0.5)
        t0 = time.time()
        self.assertEqual(self.run_lock("-x", "--emergency", "-t", "2", "--", "true").returncode, 75)
        self.assertLess(time.time() - t0, 3.5)
        for p in held:
            p.wait()

    def test_plain_wait_is_bounded_by_t(self):
        held = [self.start("--", "sleep", "4") for _ in range(3)]
        time.sleep(0.5)
        t0 = time.time()
        self.assertEqual(self.run_lock("-t", "1", "--", "true").returncode, 75)
        self.assertLess(time.time() - t0, 2.5)
        for p in held:
            p.wait()

    def test_exclusive_covers_slot_files_beyond_its_own_cap(self):
        # a session whose environment says 3 slots must still exclude a holder of slot 5
        lf = os.path.join(self.dir.name, "vice.5.lock")
        holder = subprocess.Popen(["flock", lf, "sleep", "3"])
        time.sleep(0.5)
        self.assertEqual(self.run_lock("-x", "--emergency", "-t", "1", "--", "true").returncode, 75)
        holder.wait()

    def test_stale_holder_file_is_not_reported_as_busy(self):
        open(os.path.join(self.dir.name, "vice.holder"), "w").write("someone dead\n")
        r = self.run_lock("-x", "--emergency", "--", "true")
        self.assertEqual(r.returncode, 0)
        self.assertNotIn("busy", r.stderr)

    def test_internal_variables_do_not_leak_into_the_command(self):
        r = self.run_lock("-x", "--emergency", "--", "sh", "-c", "env | grep -c '^WITH_LOCK_' || true")
        self.assertEqual(r.stdout.strip(), "0")

    def test_non_integer_timeout_is_refused(self):
        r = self.run_lock("-t", "0.5", "--", "true")
        self.assertEqual(r.returncode, 2)
        self.assertIn("whole seconds", r.stderr)


    # -R, the run limit: the command and everything it started stay in one process group,
    # which goes when the limit passes, when with-lock is signalled, or when the command returns.
    def alive(self, pidfile):
        for _ in range(50):
            if os.path.exists(pidfile) and open(pidfile).read().strip():
                break
            time.sleep(0.05)
        pid = int(open(pidfile).read())
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return False
        # a zombie is gone for our purposes
        try:
            return open(f"/proc/{pid}/stat").read().split(")")[1].split()[0] != "Z"
        except FileNotFoundError:
            return False

    def grandchild(self, then):
        pf = os.path.join(self.dir.name, "gc")
        return pf, ["sh", "-c", f"sleep 30 >/dev/null 2>&1 & echo $! >{pf}; {then}"]

    def test_run_limit_kills_the_tree_and_frees_the_slot(self):
        pf, cmd = self.grandchild("sleep 30")
        t0 = time.time()
        r = self.run_lock("-r", "ultimate", "-R", "1", "--", *cmd)
        self.assertEqual(r.returncode, 124)
        self.assertLess(time.time() - t0, 5)
        self.assertIn("run limit of 1s reached", r.stderr)
        self.assertFalse(self.alive(pf))
        # the inner with-lock still sweeps (fuser) after the outer flock exits: seconds on a loaded machine
        self.assertEqual(self.run_lock("-r", "ultimate", "-t", "15", "--", "true").returncode, 0)

    def test_leftovers_go_when_the_command_returns(self):
        pf, cmd = self.grandchild("exit 3")
        r = self.run_lock("-r", "ultimate", "-R", "60", "--", *cmd)
        self.assertEqual(r.returncode, 3)
        self.assertFalse(self.alive(pf))
        # the inner with-lock still sweeps (fuser) after the outer flock exits: seconds on a loaded machine
        self.assertEqual(self.run_lock("-r", "ultimate", "-t", "15", "--", "true").returncode, 0)

    def test_without_r_a_leftover_still_holds_a_vice_slot(self):
        env = dict(self.env, BREADBIN_VICE_SLOTS="1")
        pf, cmd = self.grandchild("exit 0")
        self.assertEqual(self.run_lock("--", *cmd, env=env).returncode, 0)
        self.assertTrue(self.alive(pf))
        self.assertEqual(self.run_lock("-t", "1", "--", "true", env=env).returncode, 75)
        os.kill(int(open(pf).read()), 15)

    def test_ultimate_release_kills_orphans_even_outside_the_group(self):
        # no -R: release still finds every process holding the lock file (fuser), setsid or not
        sf = os.path.join(self.dir.name, "sid")
        pf, cmd = self.grandchild(f"setsid sh -c 'trap \"\" TERM; echo $$ >{sf}; exec sleep 30' >/dev/null 2>&1 &"
                                  f" while [ ! -s {sf} ]; do sleep 0.05; done; exit 0")
        r = self.run_lock("-r", "ultimate", "--", *cmd)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertFalse(self.alive(pf))
        self.assertFalse(self.alive(sf))
        self.assertIn("killing leftover holders of 'ultimate'", r.stderr)
        self.assertIn("released 'ultimate' (fuser: none of this hold's left)", r.stderr)
        self.assertEqual(self.run_lock("-r", "ultimate", "-t", "1", "--", "true").returncode, 0)

    def test_ultimate_release_sees_orphans_below_a_nested_hold(self):
        # the hater's case: a vice slot (or -x) inside an ultimate hold gets a token of its own; it must extend ours
        env = dict(self.env, BREADBIN_VICE_SLOTS="2")
        sf = os.path.join(self.dir.name, "sid")
        r = self.run_lock("-r", "ultimate", "--", LOCK, "--", "sh", "-c",
                          f"setsid sh -c 'trap \"\" TERM; echo $$ >{sf}; exec sleep 30' >/dev/null 2>&1 </dev/null &"
                          f" while [ ! -s {sf} ]; do sleep 0.05; done", env=env)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertFalse(self.alive(sf))
        self.assertIn("killing leftover holders of 'ultimate'", r.stderr)
        self.assertEqual(self.run_lock("-r", "ultimate", "-t", "2", "--", "true", env=env).returncode, 0)

    def test_ultimate_release_sees_orphans_below_a_nested_exclusive_hold(self):
        sf = os.path.join(self.dir.name, "sid")
        r = self.run_lock("-r", "ultimate", "--", LOCK, "-x", "--emergency", "--", "sh", "-c",
                          f"setsid sh -c 'trap \"\" TERM; echo $$ >{sf}; exec sleep 30' >/dev/null 2>&1 </dev/null &"
                          f" while [ ! -s {sf} ]; do sleep 0.05; done")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertFalse(self.alive(sf))

    def test_ctrl_c_without_a_run_limit_still_releases_with_teeth(self):
        sf = os.path.join(self.dir.name, "sid")
        p = subprocess.Popen([LOCK, "-r", "ultimate", "--", "sh", "-c",
                              f"setsid sh -c 'trap \"\" TERM; echo $$ >{sf}; exec sleep 30' >/dev/null 2>&1 </dev/null &"
                              " exec sleep 30"], env=self.env, stderr=subprocess.PIPE, text=True,
                             start_new_session=True)
        self.assertTrue(self.alive(sf))
        os.killpg(p.pid, 2)
        err = p.communicate(timeout=20)[1]
        # the top of the chain is flock(1), which dies of the INT itself; the sweep is with-lock's, below it
        self.assertIn(p.returncode, (130, -2), err)
        self.assertFalse(self.alive(sf))
        self.assertIn("killing leftover holders of 'ultimate'", err)
        self.assertEqual(self.run_lock("-r", "ultimate", "-t", "2", "--", "true").returncode, 0)

    def test_a_signal_during_the_release_does_not_stop_it(self):
        sf, ef = (os.path.join(self.dir.name, n) for n in ("sid", "err"))
        with open(ef, "w") as err:
            p = subprocess.Popen([LOCK, "-r", "ultimate", "--", "sh", "-c",
                                  f"setsid sh -c 'trap \"\" TERM; echo $$ >{sf}; exec sleep 30' >/dev/null 2>&1 </dev/null &"
                                  f" while [ ! -s {sf} ]; do sleep 0.05; done"], env=self.env, stderr=err,
                                 start_new_session=True)
            for _ in range(200):
                if "killing leftover" in open(ef).read():
                    break
                time.sleep(0.02)
            os.killpg(p.pid, 15)      # mid-sweep: the orphan ignores TERM, so KILL is still to come
            p.wait(timeout=20)
        time.sleep(3)                 # the inner with-lock outlives the flock chain above it
        self.assertFalse(self.alive(sf), open(ef).read())
        self.assertEqual(self.run_lock("-r", "ultimate", "-t", "5", "--", "true").returncode, 0)

    def test_release_spares_a_process_of_another_hold(self):
        # another session's with-lock opens the slot files while it queues (a VICE waiter tries each slot
        # once a second), so fuser can see it at our release: only processes carrying this hold's token die.
        # A process outside the hold with the lock file open stands in for it, the race made certain.
        pf = os.path.join(self.dir.name, "other")
        lf = os.path.join(self.dir.name, "ultimate.lock")
        other = subprocess.Popen(["sh", "-c", f"exec 7>>{lf}; echo $$ >{pf}; exec sleep 30"],
                                 start_new_session=True)
        self.addCleanup(other.kill)
        self.assertTrue(self.alive(pf))
        r = self.run_lock("-r", "ultimate", "-R", "30", "--", "true")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertNotIn("killing leftover", r.stderr)
        self.assertTrue(self.alive(pf))

    def test_ultimate_release_kills_orphans_of_an_exclusive_chain_but_not_the_chain(self):
        env = dict(self.env, BREADBIN_VICE_SLOTS="3")
        pf, cmd = self.grandchild("exit 0")
        r = self.run_lock("-x", "--emergency", "-R", "30", "--", *cmd, env=env)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertFalse(self.alive(pf))
        self.assertIn("released 'vice' (fuser: none of this hold's left)", r.stderr)

    def test_a_signal_to_with_lock_kills_the_tree(self):
        # a plain slot: the pid is with-lock's own shell
        pf, cmd = self.grandchild("sleep 30")
        p = subprocess.Popen([LOCK, "-R", "60", "--", *cmd], env=self.env, stderr=subprocess.DEVNULL)
        self.assertTrue(self.alive(pf))
        p.send_signal(15)
        p.wait(timeout=5)
        self.assertFalse(self.alive(pf))

    def test_ctrl_c_on_an_exclusive_run_kills_the_tree(self):
        # -x and ultimate run under a chain of flock(1) processes: a terminal's Ctrl-C reaches
        # the whole foreground group, which is what this sends
        pf, cmd = self.grandchild("sleep 30")
        p = subprocess.Popen([LOCK, "-r", "ultimate", "-R", "60", "--", *cmd], env=self.env,
                             stderr=subprocess.DEVNULL, start_new_session=True)
        self.assertTrue(self.alive(pf))
        os.killpg(p.pid, 2)
        p.wait(timeout=5)
        self.assertFalse(self.alive(pf))
        # the inner with-lock still sweeps (fuser) after the outer flock exits: seconds on a loaded machine
        self.assertEqual(self.run_lock("-r", "ultimate", "-t", "15", "--", "true").returncode, 0)

    def test_run_limit_keeps_status_and_stdin(self):
        r = self.run_lock("-R", "10", "--", "sh", "-c", "read x; echo got $x; exit 4", input="hi\n")
        self.assertEqual((r.returncode, r.stdout.strip()), (4, "got hi"))
        r = self.run_lock("-x", "--emergency", "-R", "1", "--", "sleep", "5")
        self.assertEqual(r.returncode, 124)

    def test_run_limit_applies_when_passed_through(self):
        r = self.run_lock("-r", "ultimate", "--", LOCK, "-r", "ultimate", "-R", "1", "--", "sleep", "5")
        self.assertEqual(r.returncode, 124)

    def test_starting_line_and_the_hardware_notice(self):
        r = self.run_lock("-r", "ultimate", "--", "true")
        self.assertIn("with-lock: now starting under 'ultimate' (held from", r.stderr)
        self.assertIn("no run limit on a hardware run", r.stderr)
        r = self.run_lock("-r", "ultimate", "-R", "5", "--", "true")
        self.assertIn("run limit 5s): true", r.stderr)
        self.assertNotIn("no run limit", r.stderr)

    def test_run_limit_with_stdin_closed(self):
        r = subprocess.run([LOCK, "-R", "5", "--", "sh", "-c", "cat; echo ran"], env=self.env,
                           capture_output=True, text=True,
                           preexec_fn=lambda: os.close(0))
        self.assertEqual((r.returncode, r.stdout.strip()), (0, "ran"))

    def test_leftovers_that_ignore_term_are_killed(self):
        pf = os.path.join(self.dir.name, "gc")
        cmd = ["sh", "-c", f"(trap '' TERM; exec sleep 30) >/dev/null 2>&1 & echo $! >{pf}; exit 0"]
        self.assertEqual(self.run_lock("-r", "ultimate", "-R", "20", "--", *cmd).returncode, 0)
        self.assertFalse(self.alive(pf))
        # the inner with-lock still sweeps (fuser) after the outer flock exits: seconds on a loaded machine
        self.assertEqual(self.run_lock("-r", "ultimate", "-t", "15", "--", "true").returncode, 0)

    def test_nested_run_limits_leave_no_survivor(self):
        pf = os.path.join(self.dir.name, "gc")
        inner = ["sh", "-c", f"echo $$ >{pf}; trap '' TERM; while :; do sleep 0.2; done"]
        r = self.run_lock("-r", "ultimate", "-R", "1", "--", LOCK, "-r", "ultimate", "-R", "100", "--", *inner,
                          timeout=30)
        self.assertEqual(r.returncode, 137)     # timeout(1): the limit passed and it took KILL
        self.assertFalse(self.alive(pf))

    def test_a_command_exiting_124_is_not_called_a_timeout(self):
        r = self.run_lock("-R", "5", "--", "sh", "-c", "exit 124")
        self.assertEqual(r.returncode, 124)
        self.assertNotIn("run limit of", r.stderr)

    def test_bad_run_limit_is_refused(self):
        for bad in ("0", "1.5", "x"):
            r = self.run_lock("-R", bad, "--", "true")
            self.assertEqual(r.returncode, 2, bad)
            self.assertIn("-R takes whole seconds", r.stderr)

    # ultimate.require_lock: what a hardware harness calls before it touches the machine
    def check(self, *pre, env=None):
        code = "import sys; sys.path.insert(0, %r); import ultimate; ultimate.require_lock(); print('ok')" \
            % os.path.dirname(LOCK)
        return subprocess.run([*pre, sys.executable, "-c", code], env=env or self.env, capture_output=True, text=True)

    def test_a_harness_runs_under_the_lock(self):
        r = self.check(LOCK, "-r", "ultimate", "--")
        self.assertEqual(r.stdout.strip(), "ok", r.stderr)

    def test_a_harness_refuses_on_the_environment_alone(self):
        env = dict(self.env, BREADBIN_LOCK_HELD=" ultimate=x")
        r = self.check(env=env)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("refused:", r.stderr)

    def test_a_harness_refuses_while_its_lock_is_only_queued(self):
        # someone else holds the lock; our with-lock would still be waiting, but the env was set by hand
        held = self.start("-r", "ultimate", "--", "sleep", "3"); time.sleep(0.4)
        r = self.check(env=dict(self.env, BREADBIN_LOCK_HELD=" ultimate=x"))
        self.assertIn("not by this process or its ancestors", r.stderr + r.stdout)
        held.wait()


if __name__ == "__main__":
    unittest.main()
