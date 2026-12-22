"""tools/hw/restsoak.py against the fake Ultimate, with a private lock directory: probes answered,
a probe skipped while someone else holds the lock, and a dead server counted as failed."""
import json
import os
import subprocess
import sys
import tempfile
import unittest

TOOLS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, TOOLS)
sys.path.insert(0, os.path.join(TOOLS, "hw"))

import fake_ultimate  # noqa: E402
import restsoak  # noqa: E402


class RestSoak(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.log = os.path.join(self.tmp, "calls.jsonl")
        self.env = {k: os.environ.get(k) for k in ("BREADBIN_LOCKDIR", "BREADBIN_ULTIMATE", "BREADBIN_LOCK_HELD",
                                                "BREADBIN_ULTIMATE_CALLLOG")}
        os.environ["BREADBIN_LOCKDIR"] = os.path.join(self.tmp, "locks")
        os.environ.pop("BREADBIN_LOCK_HELD", None)

    def tearDown(self):
        for k, v in self.env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v

    def soak(self, n):
        return restsoak.main(["soak", self.log, "--hours", str(n * 0.2 / 3600), "--every", "0.2"])

    def test_answered(self):
        with fake_ultimate.FakeUltimate() as f:
            os.environ["BREADBIN_ULTIMATE"] = "%s:%d" % (f.host, f.port)
            self.assertEqual(self.soak(3), 0)
        s = restsoak.summary(self.log)
        self.assertGreaterEqual(s["probes"], 2)
        self.assertEqual((s["answered"], s["failed"], s["skipped"]), (s["probes"], 0, 0), s)

    def test_busy_lock_is_skipped(self):
        with fake_ultimate.FakeUltimate() as f:
            os.environ["BREADBIN_ULTIMATE"] = "%s:%d" % (f.host, f.port)
            holder = subprocess.Popen([os.path.join(TOOLS, "with-lock"), "-r", "ultimate", "--", "sleep", "8"],
                                      stderr=subprocess.DEVNULL)
            try:
                import time
                time.sleep(1)
                restsoak.main(["soak", self.log, "--hours", "0", "--every", "0.2"])
            finally:
                holder.wait()
        s = restsoak.summary(self.log)
        self.assertEqual((s["probes"], s["skipped"]), (0, 1), s)

    def test_dead_server_fails(self):
        with fake_ultimate.FakeUltimate() as f:
            addr = "%s:%d" % (f.host, f.port)
        os.environ["BREADBIN_ULTIMATE"] = addr          # stopped: connection refused
        restsoak.main(["soak", self.log, "--hours", "0", "--every", "0.2"])
        s = restsoak.summary(self.log)
        self.assertEqual((s["probes"], s["failed"]), (1, 1), s)
        self.assertIn("probe", s["failures"][0])

    def test_loaded_probes_alongside_the_job(self):
        with fake_ultimate.FakeUltimate() as f:
            os.environ["BREADBIN_ULTIMATE"] = "%s:%d" % (f.host, f.port)
            os.environ["BREADBIN_LOCK_HELD"] = " ultimate=x"
            job = [sys.executable, "-c", "import time, sys; time.sleep(1); sys.exit(3)"]
            self.assertEqual(restsoak.main(["loaded", self.log, "--every", "0.2", "--rounds", "2", "--"] + job), 0)
        s = restsoak.summary(self.log)
        self.assertGreaterEqual(s["probes"], 5, s)
        self.assertEqual((s["failed"], s["rounds_rc"]), (0, [3, 3]), s)


if __name__ == "__main__":
    unittest.main()
