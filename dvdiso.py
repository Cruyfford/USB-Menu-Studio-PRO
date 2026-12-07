"""Pure-Python DVD-Video ISO writer (ISO 9660 + UDF 1.02 bridge), no external programs.

Layout follows what DVD players expect:
- VIDEO_TS files stored contiguously in DVD order (IFO, menu VOB, title VOBs, BUP per title set),
  so readers that treat VTS_xx_1..9.VOB as one continuous stream work.
- ISO 9660 and UDF directory entries point at the same data sectors.
- Anchor Volume Descriptor Pointers at sector 256 and at the last sector.
"""
import os, re, struct, time
from pathlib import Path

SECTOR = 2048
APP = "USB MENU STUDIO PRO"
DVD5 = 2295104      # sectors on a single-layer DVD±R (4.7 GB)
DVD9 = 4173824      # sectors on a dual-layer DVD+R DL (8.5 GB)


# ---------------------------------------------------------------- helpers
def _crc_ccitt(data):
    crc = 0
    for b in data:
        crc ^= b << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021) & 0xFFFF if crc & 0x8000 else (crc << 1) & 0xFFFF
    return crc


def _both16(v): return struct.pack("<H", v) + struct.pack(">H", v)
def _both32(v): return struct.pack("<I", v) + struct.pack(">I", v)
def _pad(b, n, fill=b"\0"): return b[:n] + fill * (n - len(b[:n]))
def _sectors(n): return (n + SECTOR - 1) // SECTOR


def _tag(ident, body, location, serial=1):
    """ECMA-167 descriptor tag over `body` (which already reserves the 16 tag bytes)."""
    body = bytearray(body)
    crc_len = len(body) - 16
    struct.pack_into("<HHBBHHHI", body, 0, ident, 2, 0, 0, serial, _crc_ccitt(body[16:]), crc_len, location)
    body[4] = sum(body[0:4] + body[5:16]) & 0xFF
    return bytes(body)


def _charspec():
    return b"\0" + _pad(b"OSTA Compressed Unicode", 63)


def _dstring(text, size):
    if not text:
        return b"\0" * size
    raw = b"\x08" + text.encode("latin-1", "replace")[: size - 2]
    return _pad(raw, size - 1) + bytes([len(raw)])


def _d_name(text):
    return b"\x08" + text.encode("latin-1", "replace")


def _entity(ident, suffix=b""):
    return b"\0" + _pad(ident.encode(), 23) + _pad(suffix, 8)


UDF_REV = struct.pack("<H", 0x0102)
DOMAIN = _entity("*OSTA UDF Compliant", UDF_REV + b"\x03")   # hard+soft write-protect
IMPL = _entity("*" + APP[:22])
UDF_LV_INFO = _entity("*UDF LV Info", UDF_REV)


def _timestamp(t):
    tm = time.gmtime(t)
    return struct.pack("<HhBBBBBBBB", (1 << 12) | 0, tm.tm_year, tm.tm_mon, tm.tm_mday,
                       tm.tm_hour, tm.tm_min, tm.tm_sec, 0, 0, 0)


def _iso_date7(t):
    tm = time.gmtime(t)
    return bytes([tm.tm_year - 1900, tm.tm_mon, tm.tm_mday, tm.tm_hour, tm.tm_min, tm.tm_sec, 0])


def _iso_date17(t):
    return time.strftime("%Y%m%d%H%M%S00", time.gmtime(t)).encode() + b"\0"


def _short_ad(length, block): return struct.pack("<II", length, block)
def _long_ad(length, block, part=0): return struct.pack("<IIH", length, block, part) + b"\0" * 6


# ---------------------------------------------------------------- ordering
def dvd_order(name):
    """IFO, VOB(s), BUP per title set; VIDEO_TS first."""
    n = name.upper()
    if n.startswith("VIDEO_TS"):
        ts, part = 0, {"IFO": 0, "VOB": 1, "BUP": 9}.get(n[-3:], 5)
    else:
        m = re.match(r"VTS_(\d\d)_(\d)\.(IFO|VOB|BUP)$", n)
        if not m:
            return (1000, 0, n)
        ts = int(m[1])
        part = {"IFO": 0, "BUP": 20}.get(m[3], 1 + int(m[2]))
    return (ts, part, n)


# ---------------------------------------------------------------- writer
def build_iso(video_ts, iso_path, label="DVD_VIDEO", progress=None, cancel=None):
    """Write a DVD-Video ISO from a VIDEO_TS folder. Returns the image size in bytes."""
    video_ts = Path(video_ts)
    files = sorted((p for p in video_ts.iterdir() if p.is_file()), key=lambda p: dvd_order(p.name))
    if not any(p.name.upper() == "VIDEO_TS.IFO" for p in files):
        raise ValueError("VIDEO_TS.IFO not found in " + str(video_ts))
    for p in files:
        if not re.match(r"^[A-Z0-9_]{1,8}\.[A-Z0-9]{1,3}$", p.name.upper()):
            raise ValueError("Not a DVD-Video file name: " + p.name)
        if p.stat().st_size >= 1 << 30:
            raise ValueError("DVD files must be under 1 GB: " + p.name)
    label = re.sub(r"[^A-Z0-9_]", "_", label.upper())[:32] or "DVD_VIDEO"
    now = time.time()

    # --- fixed area -------------------------------------------------------
    MAIN_VDS, RESERVE_VDS, LVID_LOC, ISO_META = 32, 48, 64, 80
    AVDP1, PART_START = 256, 257

    # ISO 9660 directory/path-table sectors (in the free gap 80..255)
    iso_root, iso_video, iso_audio = ISO_META + 0, ISO_META + 1, ISO_META + 2
    l_table, m_table = ISO_META + 3, ISO_META + 4

    # UDF partition-relative blocks
    fsd, fsd_td = 0, 1
    root_fe, root_dir = 2, 3
    v_fe, a_fe = 4, 5
    a_dir = 6
    file_fes = list(range(7, 7 + len(files)))
    v_dir_len_est = 40 + sum(40 + ((38 + len(p.name) + 1 + 3) & ~3) for p in files)
    v_dir = 7 + len(files)
    v_dir_blocks = _sectors(v_dir_len_est)
    data_block = v_dir + v_dir_blocks
    data_block = (data_block + 15) & ~15          # align data to 32 KB like DVD ECC blocks

    extents = []
    blk = data_block
    for p in files:
        size = p.stat().st_size
        extents.append((p, size, blk))
        blk += _sectors(size)
    last_data = PART_START + blk                     # first sector after the data
    total = last_data + 1                            # + final AVDP
    if total < 2 * AVDP1:
        total = 2 * AVDP1 + 1                        # tiny images: keep AVDPs apart
    part_len = total - 1 - PART_START

    # --- ISO 9660 ---------------------------------------------------------
    def dir_record(name_id, loc, size, is_dir):
        n = len(name_id)
        rec = struct.pack("<BB", 0, 0) + _both32(loc) + _both32(size) + _iso_date7(now) + \
              bytes([2 if is_dir else 0, 0, 0]) + _both16(1) + bytes([n]) + name_id
        if n % 2 == 0:
            rec += b"\0"
        return bytes([len(rec)]) + rec[1:]

    def iso_dir(self_loc, parent_loc, entries):
        out = bytearray(dir_record(b"\0", self_loc, SECTOR, True) + dir_record(b"\1", parent_loc, SECTOR, True))
        for rec in entries:
            if len(out) % SECTOR + len(rec) > SECTOR:
                out += b"\0" * (SECTOR - len(out) % SECTOR)
            out += rec
        if len(out) > SECTOR:
            raise ValueError("Too many files for the ISO directory")
        return _pad(bytes(out), SECTOR)

    root_entries = [dir_record(b"AUDIO_TS", iso_audio, SECTOR, True), dir_record(b"VIDEO_TS", iso_video, SECTOR, True)]
    video_entries = [dir_record(p.name.upper().encode() + b";1", PART_START + b, size, False)
                     for p, size, b in sorted(extents, key=lambda e: e[0].name.upper())]

    def path_table(big):
        e = (lambda v: struct.pack(">I", v)) if big else (lambda v: struct.pack("<I", v))
        h = (lambda v: struct.pack(">H", v)) if big else (lambda v: struct.pack("<H", v))
        t = bytes([1, 0]) + e(iso_root) + h(1) + b"\0\0"
        for name, loc in ((b"AUDIO_TS", iso_audio), (b"VIDEO_TS", iso_video)):
            t += bytes([len(name), 0]) + e(loc) + h(1) + name
        return t
    pt_size = len(path_table(False))

    def iso_pvd():
        d = bytearray(SECTOR)
        d[0:7] = b"\x01CD001\x01"
        d[8:40] = _pad(b"", 32, b" ")
        d[40:72] = _pad(label.encode(), 32, b" ")
        d[80:88] = _both32(total)
        d[120:124] = _both16(1); d[124:128] = _both16(1); d[128:132] = _both16(SECTOR)
        d[132:140] = _both32(pt_size)
        d[140:144] = struct.pack("<I", l_table); d[148:152] = struct.pack(">I", m_table)
        d[156:190] = dir_record(b"\0", iso_root, SECTOR, True)
        d[190:318] = _pad(label.encode(), 128, b" ")
        for off in (318, 446):
            d[off:off + 128] = _pad(b"", 128, b" ")
        d[574:702] = _pad(APP.encode(), 128, b" ")
        for off in (702, 739, 776):
            d[off:off + 37] = _pad(b"", 37, b" ")
        d[813:830] = _iso_date17(now); d[830:847] = _iso_date17(now)
        d[847:864] = b"0" * 16 + b"\0"; d[864:881] = b"0" * 16 + b"\0"
        d[881] = 1
        return bytes(d)

    # --- UDF volume descriptors -------------------------------------------
    def pvd(loc):
        b = bytearray(512)
        struct.pack_into("<II", b, 16, 0, 0)
        b[24:56] = _dstring(label, 32)
        struct.pack_into("<HHHHII", b, 56, 1, 1, 2, 2, 1, 1)
        b[72:200] = _dstring(("%08X" % int(now)) + "USBMENUSTUDIO" + label, 128)
        b[200:264] = _charspec(); b[264:328] = _charspec()
        b[344:376] = _entity("*" + APP[:22]); b[376:388] = _timestamp(now); b[388:420] = IMPL
        return _tag(1, b, loc)

    def iuvd(loc):
        b = bytearray(512)
        struct.pack_into("<I", b, 16, 1)
        b[20:52] = UDF_LV_INFO
        b[52:116] = _charspec(); b[116:244] = _dstring(label, 128)
        b[352:384] = IMPL
        return _tag(4, b, loc)

    def pd(loc):
        b = bytearray(512)
        struct.pack_into("<IHH", b, 16, 2, 1, 0)
        b[24:56] = _entity("+NSR02")
        struct.pack_into("<III", b, 184, 1, PART_START, part_len)   # read-only
        b[196:228] = IMPL
        return _tag(5, b, loc)

    def lvd(loc):
        b = bytearray(446)
        struct.pack_into("<I", b, 16, 3)
        b[20:84] = _charspec(); b[84:212] = _dstring(label, 128)
        struct.pack_into("<I", b, 212, SECTOR)
        b[216:248] = DOMAIN
        b[248:264] = _long_ad(SECTOR, fsd)
        struct.pack_into("<II", b, 264, 6, 1)
        b[272:304] = IMPL
        struct.pack_into("<II", b, 432, 2 * SECTOR, LVID_LOC)
        b[440:446] = struct.pack("<BBHH", 1, 6, 1, 0)
        return _tag(6, b, loc)

    def usd(loc):
        b = bytearray(24)
        struct.pack_into("<II", b, 16, 4, 0)
        return _tag(7, b, loc)

    def td(loc):
        return _tag(8, bytearray(512), loc)

    def lvid(loc):
        b = bytearray(134)
        b[16:28] = _timestamp(now)
        struct.pack_into("<I", b, 28, 1)                         # close integrity
        struct.pack_into("<Q", b, 40, 16 + len(files) + 3)        # next unique id
        struct.pack_into("<IIII", b, 72, 1, 46, 0, part_len)
        b[88:120] = IMPL
        struct.pack_into("<IIHHH", b, 120, len(files), 3, 0x0102, 0x0102, 0x0102)
        return _tag(9, b, loc)

    def avdp(loc):
        b = bytearray(512)
        struct.pack_into("<IIII", b, 16, 16 * SECTOR, MAIN_VDS, 16 * SECTOR, RESERVE_VDS)
        return _tag(2, b, loc)

    # --- UDF file system (partition-relative) -----------------------------
    def fsd_desc():
        b = bytearray(512)
        b[16:28] = _timestamp(now)
        struct.pack_into("<HHIIII", b, 28, 3, 3, 1, 1, 0, 0)
        b[48:112] = _charspec(); b[112:240] = _dstring(label, 128)
        b[240:304] = _charspec(); b[304:336] = _dstring(label, 32)
        b[400:416] = _long_ad(SECTOR, root_fe)
        b[416:448] = DOMAIN
        return _tag(256, b, fsd)

    uid = [16]

    def fe(block, ftype, length, data_blk, links, unique=None):
        ad = _short_ad(length, data_blk) if length else b""
        b = bytearray(176 + len(ad))
        struct.pack_into("<IHHHBB", b, 16, 0, 4, 0, 1, 0, ftype)   # ICB tag: strategy 4
        struct.pack_into("<H", b, 34, 0)                            # short_ad
        struct.pack_into("<III", b, 36, 0xFFFFFFFF, 0xFFFFFFFF, 0x14A5)
        struct.pack_into("<HBBI", b, 48, links, 0, 0, 0)
        struct.pack_into("<QQ", b, 56, length, _sectors(length))
        for off in (72, 84, 96):
            b[off:off + 12] = _timestamp(now)
        struct.pack_into("<I", b, 108, 1)
        b[128:160] = IMPL
        if unique is None:
            unique = uid[0]; uid[0] += 1
        struct.pack_into("<QII", b, 160, unique, 0, len(ad))
        b[176:] = ad
        return _tag(261, b, block)

    def fid(block, name, icb_block, is_dir=False, parent=False):
        ident = b"" if parent else _d_name(name)
        size = (38 + len(ident) + 3) & ~3
        b = bytearray(size)
        struct.pack_into("<HBB", b, 16, 1, (0x02 if is_dir else 0) | (0x08 if parent else 0), len(ident))
        b[20:36] = _long_ad(SECTOR, icb_block)
        struct.pack_into("<H", b, 36, 0)
        b[38:38 + len(ident)] = ident
        return _tag(257, b, block)

    def dir_data(block, entries):
        out = bytearray()
        for e in entries:
            out += fid(block + len(out) // SECTOR, *e)
        return bytes(out)

    root_data = dir_data(root_dir, [("", root_fe, True, True), ("AUDIO_TS", a_fe, True), ("VIDEO_TS", v_fe, True)])
    audio_data = dir_data(a_dir, [("", root_fe, True, True)])
    video_data = dir_data(v_dir, [("", root_fe, True, True)] +
                          [(p.name.upper(), file_fes[i], False) for i, (p, _, _) in enumerate(extents)])
    if _sectors(len(video_data)) > v_dir_blocks:
        raise RuntimeError("internal: VIDEO_TS directory larger than reserved")

    # --- write ------------------------------------------------------------
    total_bytes = total * SECTOR
    written = [0]

    def put(f, sector, data):
        f.seek(sector * SECTOR); f.write(data)

    tmp = Path(str(iso_path) + ".part")
    try:
        with open(tmp, "wb") as f:
            f.truncate(total_bytes)
            put(f, 16, iso_pvd())
            put(f, 17, _pad(b"\xffCD001\x01", SECTOR))
            for i, ident in enumerate((b"BEA01", b"NSR02", b"TEA01")):
                put(f, 18 + i, _pad(b"\0" + ident + b"\x01", SECTOR))
            for base in (MAIN_VDS, RESERVE_VDS):
                for i, fn in enumerate((pvd, iuvd, pd, lvd, usd, td)):
                    put(f, base + i, _pad(fn(base + i), SECTOR))
            put(f, LVID_LOC, _pad(lvid(LVID_LOC), SECTOR)); put(f, LVID_LOC + 1, _pad(td(LVID_LOC + 1), SECTOR))
            put(f, iso_root, iso_dir(iso_root, iso_root, root_entries))
            put(f, iso_video, iso_dir(iso_video, iso_root, video_entries))
            put(f, iso_audio, iso_dir(iso_audio, iso_root, []))
            put(f, l_table, _pad(path_table(False), SECTOR)); put(f, m_table, _pad(path_table(True), SECTOR))
            put(f, AVDP1, _pad(avdp(AVDP1), SECTOR))
            P = PART_START
            put(f, P + fsd, _pad(fsd_desc(), SECTOR)); put(f, P + fsd_td, _pad(td(fsd_td), SECTOR))
            put(f, P + root_fe, _pad(fe(root_fe, 4, len(root_data), root_dir, 3, unique=0), SECTOR))
            put(f, P + root_dir, _pad(root_data, SECTOR))
            put(f, P + v_fe, _pad(fe(v_fe, 4, len(video_data), v_dir, 1), SECTOR))
            put(f, P + a_fe, _pad(fe(a_fe, 4, len(audio_data), a_dir, 1), SECTOR))
            put(f, P + a_dir, _pad(audio_data, SECTOR))
            put(f, P + v_dir, _pad(video_data, v_dir_blocks * SECTOR))
            for i, (p, size, b) in enumerate(extents):
                put(f, P + file_fes[i], _pad(fe(file_fes[i], 5, size, b, 1), SECTOR))
            for p, size, b in extents:
                f.seek((P + b) * SECTOR)
                with open(p, "rb") as src:
                    while True:
                        if cancel and cancel():
                            raise InterruptedError("Cancelled")
                        chunk = src.read(8 << 20)
                        if not chunk:
                            break
                        f.write(chunk); written[0] += len(chunk)
                        if progress:
                            progress(written[0], sum(e[1] for e in extents))
            put(f, total - 1, _pad(avdp(total - 1), SECTOR))
        os.replace(tmp, iso_path)
    except BaseException:
        try:
            tmp.unlink()
        except OSError:
            pass
        raise
    return total_bytes


def disc_fit(size_bytes):
    s = _sectors(size_bytes)
    return "DVD-5" if s <= DVD5 else "DVD-9" if s <= DVD9 else None
