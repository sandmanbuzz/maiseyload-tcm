"""Where each sector header sits on a G64, as a fraction of a revolution from the stored track start (VICE keeps
the angle across a track change, so the stored start is the same angle on every track). Lab code.
Usage: python3 experiments/fmt/skew.py IMG [--from T/S --to T/S]
Prints JSON: the angle of --to's header after the end of --from's data block, in revolutions and in ms at 300 rpm."""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import g64  # noqa: E402


def headers(raw):
    """-> {sector: (header bit position, data block end bit position)}, positions from the stored start."""
    bits = g64.bits_of(raw)
    n = len(bits)
    ring = bits + bits[:8 * 400]
    out, run, i = {}, 0, 0
    hdr_at, cur = {}, None
    while i < n:
        if ring[i]:
            run += 1
            i += 1
            continue
        if run >= 10:
            def byte_at(p):
                return int("".join(map(str, ring[p:p + 8])), 2)
            try:
                r = g64.gcr.decode(bytes(byte_at(i + 8 * k) for k in range(10)))
            except ValueError:
                r = None
            if r and r[0] == 8:
                hdr_at[r[2]], cur = i, r[2]
                i += 80
            elif r and r[0] == 7:
                if cur is not None and cur not in out:
                    out[cur] = (hdr_at[cur], (i + 8 * 325) % n)
                i += 8 * 325
            run = 0
            continue
        run = 0
        i += 1
    return {s: (hdr_at[s] / n, out.get(s, (0, hdr_at[s]))[1] / n) for s in hdr_at}


def main():
    a = argparse.ArgumentParser()
    a.add_argument("img")
    a.add_argument("--from", dest="src", default="18/1")
    a.add_argument("--to", default="17/0")
    o = a.parse_args()
    tr = g64.read_g64(o.img)
    (ft, fs), (tt, ts) = (map(int, x.split("/")) for x in (o.src, o.to))
    hf, ht = headers(tr[ft]), headers(tr[tt])
    gap = (ht[ts][0] - hf[fs][1]) % 1.0
    print(json.dumps({"img": os.path.basename(o.img), "from": o.src, "to": o.to,
                      "from_hdr": round(hf[fs][0], 4), "from_end": round(hf[fs][1], 4), "to_hdr": round(ht[ts][0], 4),
                      "rev_after_end": round(gap, 4), "ms_at_300rpm": round(gap * 200, 1)}))


if __name__ == "__main__":
    main()
