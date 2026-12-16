"""G64 reader and a track scanner for the format lab: lists the headers and data blocks of one raw track the way a
drive would find them (sync = ten or more 1 bits, then a GCR header or data block). Lab code."""
import os
import struct
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "tools"))
import gcr  # noqa: E402


def read_g64(path):
    d = open(path, "rb").read()
    assert d[:8] == b"GCR-1541", "not a G64"
    ntr = d[9]
    offs = struct.unpack("<%dI" % ntr, d[12:12 + 4 * ntr])
    tracks = {}
    for i, o in enumerate(offs):
        if o and i % 2 == 0:
            n = struct.unpack("<H", d[o:o + 2])[0]
            tracks[i // 2 + 1] = d[o + 2:o + 2 + n]
    return tracks


def bits_of(raw):
    return [(b >> (7 - i)) & 1 for b in raw for i in range(8)]


def scan(raw):
    """-> list of dicts: kind 'hdr'/'data', bit position of the sync start, sync length in bits, decoded fields,
    ok flag. The track is a ring: the scan wraps once."""
    bits = bits_of(raw)
    n = len(bits)
    # the stored seam is arbitrary: rotate so that it falls at the start of a sync, never inside one
    run = 0
    for i in range(2 * n):
        run = run + 1 if bits[i % n] else 0
        if run >= 10 and not bits[(i + 1) % n]:
            e = (i + 1 - run) % n
            bits = bits[e:] + bits[:e]
            break
    ring = bits + bits[:4000]
    out = []
    i = 0
    run = 0
    start = 0
    while i < n:
        if ring[i]:
            if run == 0:
                start = i
            run += 1
            i += 1
            continue
        if run >= 10:
            body = i
            def byte_at(p):
                return int("".join(map(str, ring[p:p + 8])), 2)
            # the first GCR byte of a block is $52 (header) or $55 (data, $07 ...): decode five bytes and look
            g5 = bytes(byte_at(body + 8 * k) for k in range(5))
            try:
                first = gcr.decode(g5)
            except ValueError:
                first = None
            rec = {"sync_at": start, "sync_bits": run, "pos": body}
            if first and first[0] == 8:
                g = bytes(byte_at(body + 8 * k) for k in range(10))
                r = gcr.decode(g)
                rec.update(kind="hdr", cs_ok=(r[1] == r[2] ^ r[3] ^ r[4] ^ r[5]), sector=r[2], track=r[3], id2=r[4],
                           id1=r[5], tail=r[6:8], end=body + 80)
            elif first and first[0] == 7:
                g = bytes(byte_at(body + 8 * k) for k in range(325))
                try:
                    data, ok = gcr.read_datablock(g)
                    rec.update(kind="data", cs_ok=ok, data=data, end=body + 8 * 325)
                except ValueError as e:
                    # a block the DOS wrote: the write-off cuts its last byte (the two trailing off-bytes are not data):
                    # accept it when it decodes with those 20 bits taken as zero bytes and the checksum holds
                    last = int.from_bytes(g[-5:], "big") >> 20 << 20 | 0b01010010100101001010
                    try:
                        data, ok = gcr.read_datablock(g[:-5] + last.to_bytes(5, "big"))
                        rec.update(kind="data", cs_ok=ok, data=data, end=body + 8 * 325, cut=True)
                    except ValueError:
                        rec.update(kind="baddata", err=str(e), last=g[-10:].hex(), end=body + 8 * 325)
            else:
                rec.update(kind="junk", end=body)
            if start < n:
                out.append(rec)
            i = rec["end"]
            run = 0
            continue
        run = 0
        i += 1
    return out, n


def summarize(raw, track):
    recs, nbits = scan(raw)
    hdrs = [r for r in recs if r["kind"] == "hdr"]
    data = [r for r in recs if r["kind"] == "data"]
    return {"track": track, "bytes": len(raw), "hdrs": len(hdrs), "data": len(data), "junk": sum(r["kind"] in ("junk", "baddata") for r in recs),
            "sectors": sorted(r["sector"] for r in hdrs), "phys": [r["sector"] for r in hdrs], "hdr_ok": all(r["cs_ok"] for r in hdrs),
            "data_ok": all(r["cs_ok"] for r in data), "nbits": nbits, "recs": recs}
