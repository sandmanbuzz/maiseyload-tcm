"""The boot stage (docs/design/release.md, "The boot stage"): the release disk with the stage
(release/stage.s) first and the hook PRG behind it at interleave 13, against a disk with the hook first,
loaded by the KERNAL ("today", the layout before the stage). VICE in the container, screen on, warp;
emulated time by the monitor's stopwatch.

Each disk is autostarted (VICE types LOAD"*",8,1, then RUN at READY). Points on the way:
  t_load   READY after the LOAD (BASIC's main loop, $A483)
  t_run    2061 entered (the RUN: the hook's installer today, the stage when staged)
  t_rcv    the stage's receiver (checks, M-W and M-E done; staged only)
  t_inst   2061 entered again (the hook's installer, after the transfer or the fallback; staged only)
  t_ready  READY again: the hook installed
PLAIN adds a third run, "plain": the staged disk, with the autostart's LOAD"*" turned into
LOAD"MAISEYLOAD/HOOK" (the hook PRG by the KERNAL, as a JiffyDOS user would), then RUN.
The installed hook (RAM $D000-$FFFF, $02A7-$02FF, $0330-$033B, and the PRG at $0801) is read after t_ready
and must be the same on both disks; then a LOAD of the hook's file through the installed hook must be
fast (rst 0, every block taken) and byte-exact.

  tools/ci/run.sh test-only T="experiments.gcr.test_hkboot.HkBoot experiments.gcr.test_hkboot.HkBootNtsc"
Faults (the stage's fallback to the KERNAL's LOAD of the hook): HkBootSig, HkBootBadCk, HkBootMoved (the
hook copied elsewhere: another file where the stage looks); HkBootIdle (the drive's motor off when RUN
comes)."""
import os
import re
import sys
import unittest

LAB = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(LAB))
sys.path.insert(0, LAB)
sys.path.insert(0, os.path.join(ROOT, "tools"))

from test_ldboot import Mon, PROMPT  # noqa: E402
import reldisk  # noqa: E402

NAME, FILE, HOOK, ON, NOTE, BUILD = "MAISEYLOAD", "MAISEYLOAD/TCM", "MAISEYLOAD/HOOK", "MANXLOAD/TCM", "MANX: SCREEN ON", "BUILD TEST"
ART = ["================", "IN MEMORY OF", " MOUSE", "================"]
# what an install leaves, read from RAM (bank ram) after READY
REGIONS = ((0x02a7, 0x02ff), (0x0330, 0x033b), (0xd000, 0xffff))
HOOKCFG = {k: int(v, 16) for k, v in re.findall(r"^(UT4|REC|DEST) += \$([0-9a-f]+)", open(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "hookcfg.inc")).read(), re.M)}
HOOKCFG["BUFP"] = HOOKCFG["DEST"] * 256


def pc(out):
    return int(PROMPT.search(out).group(1), 16)


RAM = ("-raminitrandomchance", "0")     # no random bits in RAM at power-on: unwritten RAM compares equal


class HkBoot(unittest.TestCase):
    EXTRA = RAM
    HZ = 985248.0
    FAULT = {}
    FLAG = 0                # the stage's fallback flag (reldisk.STFLAG) at the installer's entry
    IDLE = False            # 5.3 s between the stage's start and its work (lane D's LdBootIdle)
    ONLY_NEW = False
    FASTER = True           # staged must beat today (stock KERNAL; a fault or a delay is not timed)
    WAIT = 120
    AGAIN = False           # then the reinstall with the hook in (HkBootAgain)
    RESTORE = False         # the reinstall after RESTOR's vectors (HkBootRestore)
    DIAG = False           # print which check the reinstall's stage stops at
    PLAIN = True            # also the hook PRG by name from the staged disk (JiffyDOS users)
    DECLINE = False         # the installer declines (PAL-N): the reload is the ROM's
    MOVED = False           # the stage built for one layout, the hook elsewhere (a file copy)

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
                                       on=(ON, self.on, NOTE), hook=HOOK if staged else None, info=info,
                                       **(self.FAULT if staged else {}))
        if staged and self.MOVED:
            img, ents = self.moved(info)
        return img, ents, info

    def moved(self, info):
        """The stage built for the disk above, on a disk where another file (the screen-on PRG, 43 blocks) has
        the hook's old blocks and the hook was written after it: the chain ends a block early."""
        import d64lay
        import ldtool
        d = d64lay.Disk(name=reldisk.pet(NAME), ident=reldisk.ID)
        c = d.add(reldisk.pet(ON), self.on, reldisk.HOOKIL)
        self.assertEqual(c[0], info["chain"][0], "the other file where the stage looks")
        d.add(reldisk.pet(HOOK), self.hook["prg"], reldisk.HOOKIL)
        d.add(reldisk.pet(FILE), info["stage"])
        ldtool.dir_first(d, reldisk.pet(FILE))
        return bytes(d.img), reldisk.entries(d.img)

    def step(self, m, secs, what):
        try:
            return m.go(secs)
        except TimeoutError:
            try:
                print("hkboot diag (%s): c64 %s" % (what, " ".join(m.cmd("r").split()[-14:])), file=sys.stderr)
                for a, b in ((0xc000, 0xc07f), (0x0801, 0x0840), (0x00f8, 0x00ff), (reldisk.STFLAG, reldisk.STFLAG)):
                    print("hkboot diag: %04x: %s" % (a, m.mem(a, b - a + 1).hex()), file=sys.stderr)
            except Exception as e:     # diagnostics only
                print("hkboot diag failed: %r" % e, file=sys.stderr)
            self.fail("timed out: " + what)

    def reload(self, m, t, p, L, prg, staged):
        """A LOAD of the hook's file through the installed hook (,8: to $0801), fast and exact; bank ram on entry."""
        m.cmd("> %04x ee" % L["rst"])
        m.cmd("> 0801 00 00 00")
        m.cmd("bank cpu")
        m.cmd('keybuf load\\x22%s\\x22,8\\x0d' % (HOOK if staged else FILE).lower())
        m.cmd("break exec a483")
        self.step(m, self.WAIT, "READY after the reload")
        m.cmd("del")
        m.cmd("bank ram")
        t[p + "rst"] = m.mem(L["rst"], 1)[0]
        t[p + "nacc"] = m.mem(L["nacc"], 1)[0]
        m.cmd("bank cpu")
        t[p + "reload"] = m.mem(0x0801, len(prg) - 2) == prg[2:]

    def run_one(self, tag, staged, plain=False):
        """plain: the staged disk, the hook PRG by name (the stage not run)."""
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
            if plain:           # the autostart's LOAD"*" names the hook instead ($0340: the tape buffer)
                m.cmd("> 0340 " + " ".join("%02x" % b for b in HOOK.encode()))
                m.cmd("> 00b7 %02x" % len(HOOK))
                m.cmd("> 00bb 40 03")
            runs = staged and not plain     # the stage runs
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
            if runs:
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
                t["flag"] = m.mem(reldisk.STFLAG, 1)[0]
                t["at_inst"] = m.mem(0x0801, len(prg) - 2) == prg[2:]
                m.cmd("del")
            m.cmd("break exec a483")
            self.step(m, self.WAIT, "READY with the hook")
            t["t_ready"] = m.sw()
            m.cmd("del")
            m.cmd("bank ram")
            t["inst"] = {a: m.mem(a, b - a + 1) for a, b in self.regions()}   # $0801 up: the installer keeps
            t["vars"] = m.mem(0x002b, 8).hex()
            self.reload(m, t, "", L, prg, staged)
            t["iload"] = m.mem(0x0330, 2).hex()
            t["isave"] = m.mem(0x0332, 2).hex()
            t["blocks"] = [n for _, n, nm in ents if nm == (HOOK if staged else FILE).encode()][0]
            t["stage_blocks"] = [n for _, n, nm in ents if nm == FILE.encode()][0]
            if self.AGAIN:      # the README's reinstall: LOAD"MAISEYLOAD/TCM",8,1 and RUN with the hook in
                if self.RESTORE:    # or after RUN/STOP-RESTORE: RESTOR's ILOAD/ISAVE, the hook's QUIT-reset DOS
                    m.cmd("> 0330 a5 f4 ed f5")
                m.cmd("break exec ffd5")
                m.cmd('keybuf load\\x22%s\\x22,8,1\\x0d' % FILE.lower())
                self.step(m, self.WAIT, "the second LOAD")
                m.cmd("del")
                m.cmd("sw reset")
                m.cmd("break exec a483")
                self.step(m, self.WAIT, "READY after the second LOAD")
                t["a_load"] = m.sw()
                m.cmd("del")
                m.cmd("keybuf run\\x0d")
                m.cmd("break exec 080d")
                self.step(m, self.WAIT, "the second RUN")
                t["a_run"] = m.sw()
                m.cmd("del")
                if runs and self.DIAG:    # which check the reinstall's stage fails
                    sl = info["labels"]
                    for k in ("mr", "mw", "fb"):
                        m.cmd("break exec %04x" % sl[k])
                    hits = []
                    m.cmd("dev 8")
                    print("hkboot diag drive 12..17 %s 22 %s 1c00 %s" % (m.mem(0x12, 6).hex(), m.mem(0x22, 1).hex(), m.mem(0x1c00, 1).hex()),
                          file=sys.stderr)
                    m.cmd("dev c")
                    print("hkboot diag io dd00 %s d011 %s d015 %s 01 %s" % (m.mem(0xdd00, 16).hex(), m.mem(0xd011, 1).hex(),
                                                                         m.mem(0xd015, 1).hex(), m.mem(0x01, 1).hex()), file=sys.stderr)
                    for _ in range(8):
                        out = m.go(self.WAIT)
                        r = m.cmd("r")
                        hits.append((pc(out), r.strip().splitlines()[-2:] if r else ""))
                        if pc(out) == sl["fb"]:
                            break
                        if pc(out) == sl["mw"]:
                            m.cmd("del")
                            for k in ("tmo", "tmo1", "en"):
                                m.cmd("break exec %04x" % sl[k])
                            out = m.go(self.WAIT)
                            hits.append((pc(out), "sw %d nbk %d ck %02x fl %02x" % ((m.sw(),) + tuple(m.mem(0xfe, 1)) +
                                                                                    tuple(m.mem(0x02, 1)) + tuple(m.mem(0xfc, 1)))))
                            got = m.mem(0x0801, len(prg) - 2)
                            bad = [i for i in range(len(got)) if got[i] != prg[2 + i]]
                            hits.append((0, "%d bad, first %s, blocks %s" % (len(bad), bad[:4] and hex(bad[0]),
                                                                                  sorted({(i + 2) // 254 for i in bad})[:20])))
                            break
                    print("hkboot diag %s" % [("%04x" % a, q) for a, q in hits], file=sys.stderr)
                    print("hkboot diag status %02x" % m.mem(0x90, 1)[0], file=sys.stderr)
                    m.cmd("del")
                if runs:
                    m.cmd("break exec 080d")
                    self.step(m, self.WAIT, "the second install")
                    t["a_inst"] = m.sw()
                    t["a_flag"] = m.mem(reldisk.STFLAG, 1)[0]
                    m.cmd("del")
                m.cmd("break exec a483")
                self.step(m, self.WAIT, "READY after the reinstall")
                t["a_ready"] = m.sw()
                m.cmd("del")
                m.cmd("bank ram")
                t["inst2"] = {a: m.mem(a, b - a + 1) for a, b in self.regions()}
                t["vars2"] = m.mem(0x002b, 8).hex()
                self.reload(m, t, "a_", L, prg, staged)
        finally:
            m.close()
        return t, info

    def test_vs_today(self):
        sec = lambda c: c / self.HZ  # noqa: E731
        res = {}
        runs = (("staged", True, False),) + (() if self.ONLY_NEW else (("today", False, False),))
        runs += (("plain", True, True),) if self.PLAIN else ()
        for tag, staged, plain in runs:
            t, info = self.run_one(tag, staged, plain)
            staged = staged and not plain
            inst = t.pop("inst")
            inst2 = t.pop("inst2", None)
            print("hkboot %s %s: %s" % (self.__class__.__name__, tag, {k: (round(sec(v), 3) if k.startswith("t_") else v)
                                                                       for k, v in t.items()}), file=sys.stderr)
            if self.DECLINE:    # PAL-N: the installer leaves ILOAD the ROM's, and the ROM's LOAD is exact
                self.assertEqual(t["iload"], "a5f4", "%s: ILOAD after the install" % tag)
                self.assertEqual(t["isave"], "edf5", "%s: ISAVE after the install" % tag)
            else:
                self.assertEqual(t["rst"], 0, "%s: the reload declined (reason %d)" % (tag, t["rst"]))
                self.assertEqual(t["nacc"], t["blocks"], "%s: the reload's walk" % tag)
            self.assertTrue(t["reload"], "%s: the reload's bytes" % tag)
            if staged:
                self.assertEqual(t["flag"], self.FLAG, "the stage's fallback flag")
                self.assertTrue(t["at_inst"], "the hook PRG at the installer's entry")
            if staged and self.AGAIN:
                self.assertEqual(t["a_flag"], self.FLAG2, "the reinstall's fallback flag")
            if self.AGAIN:
                self.assertEqual((t["a_rst"], t["a_nacc"], t["a_reload"]), (0, t["blocks"], True),
                                 "%s: the reload after the reinstall" % tag)
            res[tag] = (t, inst, inst2)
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
        self.assertEqual(n["vars"], o["vars"], "BASIC's pointers $2B-$32 after the install")
        if self.AGAIN:
            self.assertEqual(n["vars2"], o["vars2"], "BASIC's pointers $2B-$32 after the reinstall")
        print("hkboot %s today: hook %d blocks; LOAD to READY %.3f s, RUN (typed) %.3f s, install to READY %.3f s; "
              "LOAD to installed %.3f s, without the RUN's typing %.3f s" % (
                  self.__class__.__name__, o["blocks"], sec(o["t_load"]), sec(o["t_run"] - o["t_load"]),
                  sec(o["t_ready"] - o["t_run"]), sec(o["t_ready"]), sec(o["t_ready"] - (o["t_run"] - o["t_load"]))),
              file=sys.stderr)
        a, b = sec(o["t_ready"] - (o["t_run"] - o["t_load"])), sec(n["t_ready"] - (n["t_run"] - n["t_load"]))
        print("hkboot %s: today %.3f s, staged %.3f s, saved %.3f s (%.2fx)" % (self.__class__.__name__, a, b, a - b, a / b),
              file=sys.stderr)
        if self.AGAIN:
            for tag in ("today", "staged"):
                t = res[tag][0]
                print("hkboot %s %s reinstall: LOAD to READY %.3f s, RUN (typed) %.3f s, LOAD to installed without "
                      "the typing %.3f s, flag %s" % (self.__class__.__name__, tag, sec(t["a_load"]), sec(t["a_run"] - t["a_load"]),
                                                      sec(t["a_ready"] - (t["a_run"] - t["a_load"])), t.get("a_flag")),
                      file=sys.stderr)
        if self.PLAIN:
            p = res["plain"][0]
            self.assertEqual(p["vars"], o["vars"], "plain: BASIC's pointers $2B-$32 after the install")
            print("hkboot %s plain: the hook PRG by name from the staged disk, LOAD to READY %.3f s, LOAD to installed "
                  "without the RUN's typing %.3f s (today %.3f, staged %.3f)" % (
                      self.__class__.__name__, sec(p["t_load"]), sec(p["t_ready"] - (p["t_run"] - p["t_load"])), a, b),
                  file=sys.stderr)
        cmp = [("staged", r, 1) for r in self.regions()] + [("staged", r, 2) for r in self.regions() if self.AGAIN]
        cmp += [("plain", r, 1) for r in self.regions() if self.PLAIN]
        for tag, (lo, hi), k in cmp:
            x, y = res["today"][k][lo], res[tag][k][lo]
            frm = self.hook["labels"]["frm"]       # the installer's frame measure: a few cycles of jitter
            # the reinstall: the hook's own run-time state (what its last LOADs left, v_wimg and the like)
            # is not the installer's; skip what today's reinstall changed against today's first install
            run = res["today"][1][lo] if k == 2 else x
            # and the LOAD's own scratch (UT4's next page: ld.s's per-LOAD arrays from l0, then hookcfg.inc's
            # REC, the records, up to BUFP's page, the last block): what the last LOAD left there, which the
            # reinstall's two LOADs (the stage's, then the hook's) leave otherwise than today's one (JiffyDOS
            # both: $FEE1)
            scr = range(HOOKCFG["UT4"] + 0x100, HOOKCFG["BUFP"] + 256) if k == 2 else ()
            diff = [lo + i for i in range(len(x)) if x[i] != y[i] and lo + i not in (frm, frm + 1) and run[i] == x[i]
                    and lo + i not in scr]
            for d in diff:
                near = max(((a, k) for k, a in self.hook["labels"].items() if a <= d), default=(0, "?"))
                print("hkboot diff %04x (%s+%d): today %02x %s %02x" % (d, near[1], d - near[0], x[d - lo], tag, y[d - lo]),
                      file=sys.stderr)
            self.assertEqual(diff, [], "%s: the installs differ at %s" % (tag, " ".join("%04x" % d for d in diff[:16])))
        if self.FASTER and "jiffy" not in os.environ.get("BREADBIN_VICE_ARGS", "").lower():
            self.assertLess(b, a)


class HkBootNtsc(HkBoot):
    EXTRA = RAM + ("-ntsc",)
    HZ = 1022727.0


class HkBootDrean(HkBoot):
    """PAL-N (65 cycles a line, 312 lines, 1.023 MHz): the installer declines by the frame's cycle count (hookins.s's
    clock; test_hkhammer.Drean was a silent misload with NTSC's timing), so the reload is the ROM's, exact."""
    EXTRA = RAM + ("-model", "drean")
    HZ = 1023440.0
    DECLINE = True
    ONLY_NEW = True
    PLAIN = False


class HkBootOldNtsc(HkBoot):
    """Old NTSC (64 cycles a line, 262 lines): line 255, where the frame is measured, is still there. The VIC
    alone (VICE's whole oldntsc model did not start in the container)."""
    EXTRA = RAM + ("-model", "ntsc", "-VICIImodel", "6567r56a")
    HZ = 1022727.0
    ONLY_NEW = True
    PLAIN = False


class HkBootAgain(HkBoot):
    """The reinstall with the hook in: the stage loads through the hook, then pulls the hook over the slow wire;
    today the hook loads itself fast."""
    AGAIN = True
    FASTER = False
    PLAIN = False
    FLAG2 = 2               # LOAD hooked: the stage hands the hook's LOAD of the payload over at once


class HkBootRestore(HkBootAgain):
    """The reinstall after RUN/STOP-RESTORE (hookins.s's header): ILOAD the ROM's again, the drive's DOS reset
    by the hook's QUIT; the stage's KERNAL LOAD initialises it, the wire runs."""
    RESTORE = True
    FLAG2 = 0


class HkBootSig(HkBoot):
    """The drive's ROM at $D586 is not the 1541's: the KERNAL's LOAD of the hook before any M-W."""
    FAULT = {"sig": b"\xa9\x80\xd1"}
    FLAG = 1
    FASTER = False
    PLAIN = False


class HkBootBadCk(HkBoot):
    """The XOR is not CK: the whole transfer, then the KERNAL's LOAD of the hook."""
    FAULT = {"ck_xor": 1}
    FLAG = 1
    FASTER = False
    PLAIN = False


class HkBootMoved(HkBoot):
    """The hook copied elsewhere (a file copy to another disk): another file's 43 blocks where the stage looks;
    the chain ends a block early, then the KERNAL's LOAD of the hook by name."""
    MOVED = True
    FLAG = 1
    FASTER = False
    PLAIN = False


class HkBootLost(HkBoot):
    """Only the stage copied (the hook's name not on the disk) and the wire refused (the signature): the
    KERNAL's LOAD fails, so NEW, BASIC's ?FILE NOT FOUND in direct mode and READY, $2B-$2E a bare program's."""
    FAULT = {"sig": b"\xa9\x80\xd1"}

    def test_vs_today(self):
        img, ents, info = self.disk(True)
        img = bytearray(img)
        name = reldisk.pet(HOOK).ljust(16, b"\xa0")
        i = img.index(name)
        img[i + len(HOOK) - 1] ^= 1                         # MAISEYLOAD/HOOK becomes MAISEYLOAD/HOOJ
        path = os.path.join(ROOT, "build", "hkb_lost.d64")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(img)
        m = Mon(path, self.EXTRA)
        try:
            m.cmd("break exec 080d")
            self.step(m, self.WAIT, "the RUN")
            m.cmd("del")
            m.cmd("break exec e0f9")
            self.step(m, self.WAIT, "BASIC's LOAD error")
            m.cmd("del")
            m.cmd("break exec a483")
            self.step(m, self.WAIT, "READY")
            m.cmd("del")
            scr = m.mem(0x0400, 1000)
            vars_ = m.mem(0x002b, 8).hex()
            prog = m.mem(0x0801, 2).hex()
            curl = m.mem(0x003a, 1)[0]
            flag = m.mem(reldisk.STFLAG, 1)[0]
        finally:
            m.close()
        text = "".join(chr(c + 64) if 1 <= c <= 26 else chr(c) if 32 <= c < 64 else "." for c in scr)
        print("hkboot HkBootLost: flag %d, $2B-$32 %s, $0801 %s, $3A %02x" % (flag, vars_, prog, curl), file=sys.stderr)
        self.assertEqual(flag, 1)
        self.assertIn("?FILE NOT FOUND  ERROR", text)
        self.assertNotIn("ERROR IN", text)
        self.assertEqual(prog, "0000")
        self.assertEqual(vars_[:8], "01080308", "$2B-$2E: TXTTAB $0801, VARTAB $0803")
        self.assertEqual(curl, 0xff, "direct mode")


class HkBootIdle(HkBoot):
    IDLE = True
    FASTER = False
    PLAIN = False


if __name__ == "__main__":
    unittest.main()
