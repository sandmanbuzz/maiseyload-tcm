#!/usr/bin/env python3
# /// block
# name = "readme-pages"
# summary = "README TEXT as the typer pages it: expanded @KEY@s, 24-line pages, lines near the 39-column limit."
# effects = "write-workspace"
# example = ["--path", "release/readme.txt", "--out", "build/readme-pages.txt"]
#
# [returns]
# keys = ["pages", "lines", "error", "tight", "last_page_lines", "out"]
# doc = "pages: how many pages the typer shows; lines: lines after expansion; error: reldisk.story's refusal (a line over 39 columns, a key not given) or null; tight: lines at --tight columns or more after expansion, with page, row, cols and the text; last_page_lines: lines on the last page; out: the preview written (each line with page:row and its columns), or null"
#
# [params]
# path = { type = "path", default = "release/readme.txt", help = "the README source (reldisk.story's input)" }
# out = { type = "path", default = "", help = "write the paged preview here" }
# rows = { type = "int", default = 24, help = "lines a page (release/typer.s ROWS)" }
# tight = { type = "int", default = 37, help = "report lines at this many columns or more" }
# sub = { type = "str", default = "", help = "KEY=VALUE,... over the defaults (NAME MAISEYLOAD, BUILD 'BUILD 1E3F7A2', RATIO 20, LOAD 8,174, SAVE 3,079, ONFILE MANXLOAD/TCM); give the longest a field can be" }
#
# [provenance]
# created = "2026-12-16"
# ///
"""Lay README TEXT out the way the typer shows it, so a wording pass can see the page breaks and the
widths after @KEY@ expansion (the KRILL notice is several lines). Values are worst cases by default: the
build line as long as a git short hash makes it."""
import argparse
import json
import os
import sys

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path[:0] = [os.path.join(ROOT, "tools"), os.path.join(ROOT, "experiments", "gcr")]

SUBS = {"NAME": "MAISEYLOAD", "BUILD": "BUILD 1E3F7A2", "RATIO": "20", "LOAD": "8,174", "SAVE": "3,079",
        "ONFILE": "MANXLOAD/TCM"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--path", default=os.path.join(ROOT, "release", "readme.txt"))
    ap.add_argument("--out", default="")
    ap.add_argument("--rows", type=int, default=24)
    ap.add_argument("--tight", type=int, default=37)
    ap.add_argument("--sub", default="")
    a = ap.parse_args()
    import reldisk
    subs = dict(SUBS)
    for kv in filter(None, a.sub.split(",")):
        k, _, v = kv.partition("=")
        subs[k.strip().upper()] = v
    error = None
    try:
        lines = reldisk.ascii_of(reldisk.story(subs, a.path)).split("\r")[:-1]
    except (ValueError, OSError) as e:
        error = str(e)
        lines = []
    tight, outl = [], []
    for i, ln in enumerate(lines):
        pg, row = i // a.rows + 1, i % a.rows + 1
        w = len(ln)
        outl.append("%2d:%02d %2d |%s" % (pg, row, w, ln))
        if w >= a.tight:
            tight.append({"page": pg, "row": row, "cols": w, "text": ln[:40]})
        if row == a.rows:
            outl.append("-" * 50)
    if a.out:
        os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
        with open(a.out, "w") as f:
            f.write("\n".join(outl) + "\n")
    n = len(lines)
    print(json.dumps({"pages": -(-n // a.rows) if n else 0, "lines": n, "error": error, "tight": tight[:20],
                      "last_page_lines": (n - 1) % a.rows + 1 if n else 0, "out": a.out or None}))
    return 1 if error else 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as e:  # noqa: BLE001
        print(json.dumps({"error": "%s: %s" % (type(e).__name__, e)}))
        sys.exit(2)
