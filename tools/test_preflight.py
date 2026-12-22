"""tools/hw/preflight.py against the fake Ultimate (no emulator, no hardware). The C64 and drive program itself
runs in experiments/gcr/test_preflight.py (VICE)."""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "hw"))
sys.path.insert(0, HERE)

import preflight  # noqa: E402
import ultimate  # noqa: E402


def image(errs=None):
    d = bytes((i * 31 + i // 256) & 255 for i in range(174848))
    return d + bytes(errs) if errs else d


class Expect(unittest.TestCase):
    def test_order_covers_every_sector_once(self):
        o = preflight.order()
        self.assertEqual(len(o), 683)
        self.assertEqual(len(set(o)), 683)
        self.assertEqual(o[:3], [(1, 0), (1, 1), (1, 2)])
        self.assertEqual(o[21], (2, 0))

    def test_sizes(self):
        with self.assertRaises(ValueError):
            preflight.expected(bytes(1000))
        self.assertEqual(len(preflight.expected(image())), 683)

    def test_error_table(self):
        errs = [1] * 683
        errs[5] = 5
        e = preflight.expected(image(errs))
        self.assertEqual(e[(1, 5)], (5, None, None))
        self.assertEqual(e[(1, 4)][0], 1)

    def test_parse(self):
        d = image()
        self.assertEqual(preflight.parse(preflight.fake_block(d), d)["passed"], True)
        r = preflight.parse(preflight.fake_block(d, [(19, 6, 5)]), d)
        self.assertEqual((r["complete"], r["passed"], r["bad"]), (True, False, [[19, 6, "23 READ ERROR (checksum)", "ok"]]))
        other = bytearray(d)
        other[256 * 3] ^= 1
        r = preflight.parse(preflight.fake_block(d), bytes(other))
        self.assertEqual([b[:2] for b in r["bad"]], [[1, 3]])
        self.assertIn("data differs", r["bad"][0][2])
        swapped = bytearray(d)                       # two bytes swapped: a plain sum would not see it
        swapped[0], swapped[1] = swapped[1], swapped[0]
        self.assertNotEqual(swapped[:2], d[:2])
        r = preflight.parse(preflight.fake_block(d), bytes(swapped))
        self.assertEqual([b[:2] for b in r["bad"]], [[1, 0]])

    def test_unfinished_and_errors(self):
        d = image()
        self.assertFalse(preflight.parse(bytes(preflight.RESN), d)["complete"])
        r = preflight.parse(preflight.fake_block(d, status=0x80 | 0x02), d)
        self.assertEqual((r["complete"], r["error"]), (False, "bus status $02"))


class Harness(unittest.TestCase):
    def go(self, bad=()):
        d = image()
        fake = preflight.fake_server(d, bad)
        self.addCleanup(fake.stop)
        slept, log = [], []
        u = ultimate.Ultimate(fake.host, port=fake.port)
        code, res = preflight.run(u, d, b"\x01\x08\x00", 300, log.append,
                                  sleep=lambda s: slept.append((s, len(fake.requests))))
        return fake, code, res, slept, log

    def test_pass_restores(self):
        fake, code, res, _, log = self.go()
        self.assertEqual((code, res["passed"], res["ok"]), (0, True, 683))
        self.assertEqual(fake.configs[preflight.loadkit.SOFTIEC], "UCI Only", log)

    def test_bad_sector(self):
        _, code, res, _, _ = self.go(bad=[(19, 6, 5)])
        self.assertEqual((code, [b[:2] for b in res["bad"]]), (1, [[19, 6]]))

    def test_no_contact_during_the_wait(self):
        fake, _, _, slept, _ = self.go()
        at = [n for s, n in slept if s == 300][0]
        self.assertIn("runners:run_prg", fake.requests[at - 1][1])
        self.assertIn("readmem", fake.requests[at][1])
        self.assertEqual(sum("readmem" in r[1] for r in fake.requests), 1, "results, once")
        writes = [i for i, r in enumerate(fake.requests) if "writemem" in r[1]]
        self.assertEqual(len(writes), 1, "one clear of the results, nothing else")
        self.assertLess(writes[0], at - 1, "the clear comes before run_prg")
        self.assertFalse(any("mount" in r[1] or "upload" in r[1] for r in fake.requests), "no media touched")

    def test_stale_results_cannot_pass(self):
        """The program never runs: what the host reads is its own cleared block, not an old pass."""
        d = image()
        fake = preflight.fake_server(d)
        self.addCleanup(fake.stop)
        fake.on_readmem = None
        fake.poke(preflight.RES, preflight.fake_block(d))        # an old run's pass in memory
        u = ultimate.Ultimate(fake.host, port=fake.port)
        code, res = preflight.run(u, d, b"\x01\x08\x00", 300, lambda m: None, sleep=lambda s: None)
        self.assertEqual((code, res["complete"]), (2, False))

    def test_harness_failure_is_exit_2(self):
        import tempfile
        with tempfile.NamedTemporaryFile(suffix=".d64") as f:
            f.write(bytes(1000))
            f.flush()
            self.assertEqual(preflight.main(["check", f.name, "--dry-run"]), 2)
        self.assertEqual(preflight.main(["check", "/nonexistent.d64", "--dry-run"]), 2)

    def test_options_either_side_of_the_image(self):
        import tempfile
        with tempfile.NamedTemporaryFile(suffix=".d64") as f:
            f.write(image())
            f.flush()
            self.assertEqual(preflight.main(["check", "--wait", "1", f.name, "--dry-run"]), 0)
            self.assertEqual(preflight.main(["check", f.name, "--wait", "1", "--dry-run"]), 0)

    def test_stale_tag_status(self):
        d = image()
        r = preflight.parse(preflight.fake_block(d, status=0x40), d)
        self.assertIn("did not run", r["error"])


if __name__ == "__main__":
    unittest.main()
