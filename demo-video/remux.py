"""Remuxes a fragmented MP4 (as Chrome's MediaRecorder writes it) into a
regular MP4 with a full sample index, so every player sees the whole length
and can seek. Stdlib only.

Usage: python remux.py <in.mp4> <out.mp4>
"""

import struct
import sys

CONTAINERS = {b"moov", b"trak", b"mdia", b"minf", b"stbl", b"edts", b"dinf", b"mvex",
              b"moof", b"traf"}


def parse(d, i=0, end=None):
    end = len(d) if end is None else end
    out = []
    while i < end:
        sz, t = struct.unpack(">I4s", d[i:i + 8])
        h = 8
        if sz == 1:
            sz = struct.unpack(">Q", d[i + 8:i + 16])[0]
            h = 16
        elif sz == 0:
            sz = end - i
        if t in CONTAINERS:
            out.append([t, parse(d, i + h, i + sz), i])
        else:
            out.append([t, d[i + h:i + sz], i])
        i += sz
    return out


def ser(boxes):
    b = b""
    for t, p, *_ in boxes:
        body = ser(p) if isinstance(p, list) else p
        b += struct.pack(">I4s", len(body) + 8, t) + body
    return b


def find(boxes, t):
    return [b for b in boxes if b[0] == t]


def u32(b, o):
    return struct.unpack(">I", b[o:o + 4])[0]


def main(src, dst):
    d = open(src, "rb").read()
    top = parse(d)
    moov = find(top, b"moov")[0][1]
    trex = {}
    for _, p, _ in find(find(moov, b"mvex")[0][1], b"trex"):
        tid = u32(p, 4)
        trex[tid] = (u32(p, 12), u32(p, 16), u32(p, 20))  # dur, size, flags

    tracks = {}  # tid -> list of runs: (abs_offset, [(dur, size, flags, cto)])
    for t, moof, off in top:
        if t != b"moof":
            continue
        for _, traf, _ in find(moof, b"traf"):
            tf = find(traf, b"tfhd")[0][1]
            fl = u32(tf, 0) & 0xFFFFFF
            tid = u32(tf, 4)
            o = 8
            base = off
            if fl & 0x1:
                base = struct.unpack(">Q", tf[o:o + 8])[0]
                o += 8
            if fl & 0x2:
                o += 4
            ddur, dsize, dflags = trex[tid]
            if fl & 0x8:
                ddur = u32(tf, o)
                o += 4
            if fl & 0x10:
                dsize = u32(tf, o)
                o += 4
            if fl & 0x20:
                dflags = u32(tf, o)
                o += 4
            for _, tr, _ in find(traf, b"trun"):
                vf = u32(tr, 0)
                ver, rf = vf >> 24, vf & 0xFFFFFF
                n = u32(tr, 4)
                o = 8
                doff = 0
                if rf & 0x1:
                    doff = struct.unpack(">i", tr[o:o + 4])[0]
                    o += 4
                first = None
                if rf & 0x4:
                    first = u32(tr, o)
                    o += 4
                samples = []
                for k in range(n):
                    dur, size, sfl, cto = ddur, dsize, dflags, 0
                    if rf & 0x100:
                        dur = u32(tr, o)
                        o += 4
                    if rf & 0x200:
                        size = u32(tr, o)
                        o += 4
                    if rf & 0x400:
                        sfl = u32(tr, o)
                        o += 4
                    elif k == 0 and first is not None:
                        sfl = first
                    if rf & 0x800:
                        cto = struct.unpack(">i" if ver else ">I", tr[o:o + 4])[0]
                        o += 4
                    samples.append((dur, size, sfl, cto))
                tracks.setdefault(tid, []).append((base + doff, samples))

    # Gather media data in file order and work out new chunk offsets.
    runs = sorted((off, tid, s) for tid, rs in tracks.items() for off, s in rs)
    mdat = bytearray()
    chunks = {tid: [] for tid in tracks}
    for off, tid, s in runs:
        size = sum(x[1] for x in s)
        chunks[tid].append((len(mdat), s))
        mdat += d[off:off + size]

    mvhd = find(moov, b"mvhd")[0][1]
    mts = u32(mvhd, 20) if mvhd[0] == 1 else u32(mvhd, 12)
    new_moov = [b for b in moov if b[0] not in (b"mvex",)]
    longest = 0
    pending = []
    for trak in find(new_moov, b"trak"):
        tk = trak[1]
        tkhd = find(tk, b"tkhd")[0][1]
        tid = u32(tkhd, 20) if tkhd[0] == 1 else u32(tkhd, 12)
        mdia = find(tk, b"mdia")[0][1]
        mdhd = find(mdia, b"mdhd")[0][1]
        ts = u32(mdhd, 20) if mdhd[0] == 1 else u32(mdhd, 12)
        stbl_box = find(find(mdia, b"minf")[0][1], b"stbl")[0]
        stsd = find(stbl_box[1], b"stsd")[0]
        allsamp = [x for _, s in chunks[tid] for x in s]
        total = sum(x[0] for x in allsamp)
        # stts
        stts = []
        for x in allsamp:
            if stts and stts[-1][1] == x[0]:
                stts[-1][0] += 1
            else:
                stts.append([1, x[0]])
        tables = [[b"stts", struct.pack(">II", 0, len(stts)) + b"".join(struct.pack(">II", *e) for e in stts)]]
        ctss = [x[3] for x in allsamp]
        if any(ctss):
            ent = []
            for c in ctss:
                if ent and ent[-1][1] == c:
                    ent[-1][0] += 1
                else:
                    ent.append([1, c])
            neg = any(c < 0 for c in ctss)
            tables.append([b"ctts", struct.pack(">II", (1 << 24) if neg else 0, len(ent)) + b"".join(
                struct.pack(">Ii" if neg else ">II", *e) for e in ent)])
        sync = [i + 1 for i, x in enumerate(allsamp) if not (x[2] & 0x10000)]
        if len(sync) != len(allsamp):
            tables.append([b"stss", struct.pack(">II", 0, len(sync)) + b"".join(struct.pack(">I", s) for s in sync)])
        stsc = []
        for ci, (_, s) in enumerate(chunks[tid]):
            if not stsc or stsc[-1][1] != len(s):
                stsc.append([ci + 1, len(s), 1])
        tables.append([b"stsc", struct.pack(">II", 0, len(stsc)) + b"".join(struct.pack(">III", *e) for e in stsc)])
        tables.append([b"stsz", struct.pack(">III", 0, 0, len(allsamp)) + b"".join(struct.pack(">I", x[1]) for x in allsamp)])
        co = [b"co64", None]
        tables.append(co)
        pending.append((co, chunks[tid]))
        stbl_box[1] = [stsd] + tables
        # durations
        md = bytearray(mdhd)
        if md[0] == 1:
            md[24:32] = struct.pack(">Q", total)
        else:
            md[16:20] = struct.pack(">I", total)
        find(mdia, b"mdhd")[0][1] = bytes(md)
        mdur = total * mts // ts
        longest = max(longest, mdur)
        th = bytearray(tkhd)
        if th[0] == 1:
            th[28:36] = struct.pack(">Q", mdur)
        else:
            th[20:24] = struct.pack(">I", mdur)
        find(tk, b"tkhd")[0][1] = bytes(th)
        trak[1] = [b for b in tk if b[0] != b"edts"]
    mv = bytearray(mvhd)
    if mv[0] == 1:
        mv[24:32] = struct.pack(">Q", longest)
    else:
        mv[16:20] = struct.pack(">I", longest)
    find(new_moov, b"mvhd")[0][1] = bytes(mv)

    ftyp = ser([[b"ftyp", b"isom\x00\x00\x02\x00isomiso2avc1mp41"]])
    for co, ch in pending:  # placeholder sizes first (co64 size is fixed)
        co[1] = struct.pack(">II", 0, len(ch)) + b"\x00" * 8 * len(ch)
    moov_len = len(ser([[b"moov", new_moov]]))
    data_start = len(ftyp) + moov_len + 16
    for co, ch in pending:
        co[1] = struct.pack(">II", 0, len(ch)) + b"".join(struct.pack(">Q", data_start + o) for o, _ in ch)
    out = ftyp + ser([[b"moov", new_moov]]) + struct.pack(">I4sQ", 1, b"mdat", len(mdat) + 16) + bytes(mdat)
    open(dst, "wb").write(out)
    print("tracks", {t: len([x for _, s in c for x in s]) for t, c in chunks.items()},
          "duration", round(longest / mts, 2), "s")


main(sys.argv[1], sys.argv[2])
