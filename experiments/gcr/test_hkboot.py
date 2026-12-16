"""The boot-stage spike (docs/design/release.md, "Boot stage spike"): the release disk with lane D's stage
(ldb.s, unchanged) first and the hook PRG behind it at interleave 13, against today's release disk (the
hook first, loaded by the KERNAL). VICE in the container, screen on, warp; emulated time by the monitor's
stopwatch. Lab code.

Each disk is autostarted (VICE types LOAD"*",8,1, then RUN at READY). Points on the way:
  t_load   READY after the LOAD (BASIC's main loop, $A483)
  t_run    2061 entered (the RUN: the hook's installer today, the stage when staged)
  t_rcv    the stage's receiver (checks, M-W and M-E done; staged only)
  t_inst   2061 entered again (the hook's installer, after the transfer or the fallback; staged only)
  t_ready  READY again: the hook installed
The installed hook (RAM $D000-$FFFF, $02A7-$02FF, $0330-$033B, and the PRG at $0801) is read after t_ready
and must be the same on both disks; then a LOAD of the hook's file through the installed hook must be
fast (rst 0, every block taken) and byte-exact.

  tools/ci/run.sh test-only T="experiments.gcr.test_hkboot.HkBoot experiments.gcr.test_hkboot.HkBootNtsc"
Faults (the stage's fallback to the KERNAL's LOAD of the hook): HkBootSig, HkBootBadCk; HkBootIdle (the
drive's motor off when RUN comes)."""
import os
import re
import sys
import unittest

LAB = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(LAB))
sys.path.insert(0, LAB)
sys.path.insert(0, os.path.join(ROOT, "tools"))

from test_ldboot import Mon, PROMPT  # noqa: E402

NAME, FILE, HOOK, ON, NOTE, BUILD = "MAISEYLOAD", "MAISEYLOAD/TCM", "MAISEYLOAD/HOOK", "MANXLOAD/TCM", "MANX: SCREEN ON", "BUILD TEST"
ART = ["================", "IN MEMORY OF", " MOUSE", "================"]
# what an install leaves, read from RAM (bank ram) after READY
REGIONS = ((0x02a7, 0x02ff), (0x0330, 0x033b), (0xd000, 0xffff))


def pc(out):
    return int(PROMPT.search(out).group(1), 16)


RAM = ("-raminitrandomchance", "0")     # no random bits in RAM at power-on: unwritten RAM compares equal


class HkBoot(unittest.TestCase):
    EXTRA = RAM
    HZ = 985248.0
    FAULT = {}
    FLAG = 0                # the stage's fallback flag ($02A7) at the installer's entry
    IDLE = False            # 5.3 s between the stage's start and its work (lane D's LdBootIdle)
    ONLY_NEW = False
    FASTER = True           # staged must beat today (stock KERNAL; a fault or a delay is not timed)
    WAIT = 120

    @classmethod
    def setUpClass(cls):
        import reldisk
        cls.reldisk = reldisk
        cls.hook = reldisk.hook_build()
        cls.on = reldisk.hook_prg(scron=True)

    def regions(self):
        """REGIONS and the hook PRG at $0801 (its installer keeps its own variables there)."""
        return REGIONS + ((0x0801, 0x0801 + len(self.hook["prg"]) - 3),)

    def disk(self, staged):
        info = {}
        img, ents = self.reldisk.build(NAME, BUILD, self.hook["prg"], readme_text=b"HELLO\r", art=ART, file=FILE,
                                       on=(ON, self.on, NOTE), stage=HOOK if staged else None, info=info,
                                       **(self.FAULT if staged else {}))
        return img, ents, info

    def step(self, m, secs, what):
        try:
            return m.go(secs)
        except TimeoutError:
            try:
                print("hkboot diag (%s): c64 %s" % (what, " ".join(m.cmd("r").split()[-14:])), file=sys.stderr)
                for a, b in ((0xc000, 0xc07f), (0x0801, 0x0840), (0x00f8, 0x00ff), (0x02a7, 0x02a7)):
                    print("hkboot diag: %04x: %s" % (a, m.mem(a, b - a + 1).hex()), file=sys.stderr)
            except Exception as e:     # diagnostics only
                print("hkboot diag failed: %r" % e, file=sys.stderr)
            self.fail("timed out: " + what)

    def run_one(self, tag, staged):
        img, ents, info = self.disk(staged)
        path = os.path.join(ROOT, "build", "hkb_%s_%s.d64" % (tag, self.__class__.__name__.lower()))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(img)
        L = self.hook["labels"]
        prg = self.hook["prg"]
        m = Mon(path, self.EXTRA)
        t = {}
        try:
            m.cmd("break exec ffd5")
            out = m.go(120)
            self.assertIn("ffd5", out.lower(), "not stopped at the LOAD: %r" % out[-200:])
            m.cmd("del")
            m.cmd("sw reset")
            m.cmd("resourceset WarpMode 1")
            m.cmd("break exec a483")
            self.step(m, self.WAIT, "READY after the LOAD")
            t["t_load"] = m.sw()
            m.cmd("del")
            m.cmd("break exec 080d")
            self.step(m, self.WAIT, "the RUN")
            t["t_run"] = m.sw()
            m.cmd("del")
            if staged:
                if self.IDLE:       # lane D's delay loop at $CF00, then the stage again
                    m.cmd("> cf00 a0 00 a2 00 ca d0 fd 88 d0 f8 ce 20 cf d0 f1 4c 0d 08")
                    m.cmd("> cf20 10")
                    m.cmd("r pc = cf00")
                    m.cmd("break exec 080d")
                    self.step(m, 60, "the stage again")
                    t["t_idle"] = m.sw()
                    m.cmd("del")
                rcv = info["labels"]["rcv"]
                m.cmd("break exec %04x" % rcv)
                m.cmd("break exec 080d")
                out = self.step(m, self.WAIT, "the receiver or the installer")
                if pc(out) == rcv:
                    t["t_rcv"] = m.sw()
                    out = self.step(m, self.WAIT, "the installer")
                self.assertEqual(pc(out), 0x080d, "not at the installer")
                t["t_inst"] = m.sw()
                t["flag"] = m.mem(0x02a7, 1)[0]
                t["at_inst"] = m.mem(0x0801, len(prg) - 2) == prg[2:]
                m.cmd("del")
            m.cmd("break exec a483")
            self.step(m, self.WAIT, "READY with the hook")
            t["t_ready"] = m.sw()
            m.cmd("del")
            m.cmd("bank ram")
            t["inst"] = {a: m.mem(a, b - a + 1) for a, b in self.regions()}   # $0801 up: the installer keeps
            t["vars"] = m.mem(0x002b, 8).hex()
            # a LOAD of the hook's file through the installed hook (,8: to $0801), fast and exact
            m.cmd("> %04x ee" % L["rst"])
            m.cmd("> 0801 00 00 00")
            m.cmd("bank cpu")
            m.cmd('keybuf load\\x22%s\\x22,8\\x0d' % (HOOK if staged else FILE).lower())
            m.cmd("break exec a483")
            self.step(m, self.WAIT, "READY after the reload")
            m.cmd("del")
            m.cmd("bank ram")
            t["rst"] = m.mem(L["rst"], 1)[0]
            t["nacc"] = m.mem(L["nacc"], 1)[0]
            m.cmd("bank cpu")
            t["reload"] = m.mem(0x0801, len(prg) - 2) == prg[2:]
            t["iload"] = m.mem(0x0330, 2).hex()
            t["blocks"] = [n for _, n, nm in ents if nm == (HOOK if staged else FILE).encode()][0]
            t["stage_blocks"] = [n for _, n, nm in ents if nm == FILE.encode()][0]
        finally:
            m.close()
        return t, info

    def test_vs_today(self):
        sec = lambda c: c / self.HZ  # noqa: E731
        res = {}
        for tag, staged in (("staged", True),) + (() if self.ONLY_NEW else (("today", False),)):
            t, info = self.run_one(tag, staged)
            inst = t.pop("inst")
            print("hkboot %s %s: %s" % (self.__class__.__name__, tag, {k: (round(sec(v), 3) if k.startswith("t_") else v)
                                                                       for k, v in t.items()}), file=sys.stderr)
            self.assertEqual(t["rst"], 0, "%s: the reload declined (reason %d)" % (tag, t["rst"]))
            self.assertEqual(t["nacc"], t["blocks"], "%s: the reload's walk" % tag)
            self.assertTrue(t["reload"], "%s: the reload's bytes" % tag)
            if staged:
                self.assertEqual(t["flag"], self.FLAG, "the stage's fallback flag")
                self.assertTrue(t["at_inst"], "the hook PRG at the installer's entry")
            res[tag] = (t, inst)
        n = res["staged"][0]
        print("hkboot %s staged: stage %d blocks, hook %d blocks; LOAD to READY %.3f s, RUN (typed) %.3f s, "
              "stage to receiver %.3f s, transfer %.3f s (%.1f ms a block), install to READY %.3f s; "
              "LOAD to installed %.3f s, without the RUN's typing %.3f s" % (
                  self.__class__.__name__, n["stage_blocks"], n["blocks"], sec(n["t_load"]), sec(n["t_run"] - n["t_load"]),
                  sec(n.get("t_rcv", n["t_run"]) - n["t_run"]), sec(n["t_inst"] - n.get("t_rcv", n["t_run"])),
                  sec(n["t_inst"] - n.get("t_rcv", n["t_run"])) * 1000 / n["blocks"], sec(n["t_ready"] - n["t_inst"]),
                  sec(n["t_ready"]), sec(n["t_ready"] - (n["t_run"] - n["t_load"]))), file=sys.stderr)
        if self.ONLY_NEW:
            return
        o = res["today"][0]
        print("hkboot %s today: hook %d blocks; LOAD to READY %.3f s, RUN (typed) %.3f s, install to READY %.3f s; "
              "LOAD to installed %.3f s, without the RUN's typing %.3f s" % (
                  self.__class__.__name__, o["blocks"], sec(o["t_load"]), sec(o["t_run"] - o["t_load"]),
                  sec(o["t_ready"] - o["t_run"]), sec(o["t_ready"]), sec(o["t_ready"] - (o["t_run"] - o["t_load"]))),
              file=sys.stderr)
        a, b = sec(o["t_ready"] - (o["t_run"] - o["t_load"])), sec(n["t_ready"] - (n["t_run"] - n["t_load"]))
        print("hkboot %s: today %.3f s, staged %.3f s, saved %.3f s (%.2fx)" % (self.__class__.__name__, a, b, a - b, a / b),
              file=sys.stderr)
        for (lo, hi) in self.regions():
            x, y = res["today"][1][lo], res["staged"][1][lo]
            frm = self.hook["labels"]["frm"]       # the installer's frame measure: a few cycles of jitter
            diff = [lo + i for i in range(len(x)) if x[i] != y[i] and lo + i not in (frm, frm + 1)]
            for d in diff:
                near = max(((a, k) for k, a in self.hook["labels"].items() if a <= d), default=(0, "?"))
                print("hkboot diff %04x (%s+%d): today %02x staged %02x" % (d, near[1], d - near[0], x[d - lo], y[d - lo]),
                      file=sys.stderr)
            self.assertEqual(diff, [], "the installs differ at %s" % " ".join("%04x" % d for d in diff[:16]))
        if self.FASTER and "jiffy" not in os.environ.get("BREADBIN_VICE_ARGS", "").lower():
            self.assertLess(b, a)


class HkBootNtsc(HkBoot):
    EXTRA = RAM + ("-ntsc",)
    HZ = 1022727.0


class HkBootSig(HkBoot):
    """The drive's ROM at $D586 is not the 1541's: the KERNAL's LOAD of the hook before any M-W."""
    FAULT = {"sig": b"\xa9\x80\xd1"}
    FLAG = 1
    FASTER = False


class HkBootBadCk(HkBoot):
    """The XOR is not CK: the whole transfer, then the KERNAL's LOAD of the hook."""
    FAULT = {"ck_xor": 1}
    FLAG = 1
    FASTER = False


class HkBootIdle(HkBoot):
    IDLE = True
    FASTER = False


if __name__ == "__main__":
    unittest.main()
