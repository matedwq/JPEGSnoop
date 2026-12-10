"""Byte-exact fixture tests for modern camera RAW container carving.

g++ -std=c++14 -O2 source/CameraRawRecovery.cpp tests/CameraRawRecoveryCli.cpp -o /tmp/raw_cli
python3 tests/CameraRawRecoveryRealSmoke.py /tmp/raw_cli --low-stack --large
"""
import pathlib
import struct
import subprocess
import sys
import tempfile


ALL = ["NEF", "CR2", "ARW", "RAF", "ORF", "RW2", "PEF", "SRW", "CR3"]


def tiff_raw(kind, *, damaged=False, dng=False, plain=False,
             rw2_alternate=False, cyclic_next=False):
    """Small TIFF-like RAWs with actual IFD/strip/maker references."""
    make = {
        "NEF": b"NIKON\0", "CR2": b"Canon\0", "ARW": b"SONY\0",
        "PEF": b"PENTAX\0", "SRW": b"SAMSUNG\0",
        "ORF": b"OLYMPUS\0", "RW2": b"Panasonic\0",
    }.get(kind, b"Generic\0")
    magic = b"II\x2a\x00"
    start = 8
    if kind == "ORF": magic = b"IIRO"
    if kind == "RW2": magic = b"IIU\0"
    if kind == "CR2": start = 16
    compression = {"NEF": 34713, "ARW": 32767,
                   "PEF": 65535, "SRW": 32770}.get(kind, 1)
    raw = bytes((i * 19 + 7) % 256 for i in range(12 * 10 * 2))
    tags = [
        (256, 4, 1, 12), (257, 4, 1, 10),
        (259, 3, 1, compression),
        (262, 3, 1, 1 if plain else 32803),
        (271, 2, len(make), 0),
        (273, 4, 1, 0), (279, 4, 1, len(raw)),
    ]
    if kind == "RW2" and rw2_alternate:
        tags = [e for e in tags if e[0] != 273]
        tags.append((0x118, 4, 1, 0))
    if dng: tags.append((50706, 1, 4, bytes((1, 7, 1, 0))))
    tags.sort()
    table_end = start + 2 + len(tags) * 12 + 4
    maker_start = table_end
    pixel_start = maker_start + len(make)
    result = bytearray(magic + struct.pack("<I", start))
    if kind == "CR2":
        result += b"CR\x02\x00" + struct.pack("<I", start)
    result += struct.pack("<H", len(tags))
    for tag, typ, count, value in tags:
        if tag == 271: value = maker_start
        if tag in (273, 0x118): value = pixel_start
        result += struct.pack("<HHI", tag, typ, count)
        if isinstance(value, bytes):
            result += value
        elif typ == 3:
            result += struct.pack("<H", value) + b"\0\0"
        else:
            result += struct.pack("<I", value)
    result += struct.pack("<I", 0xfffffff0 if damaged else
                          (start if cyclic_next else 0))
    assert len(result) == table_end
    result += make + raw
    return bytes(result)


def raf_raw():
    h = bytearray(108)
    h[:16] = b"FUJIFILMCCD-RAW "
    h[16:20] = b"0201"
    h[28:36] = b"FUJI-X10"
    jpeg = b"\xff\xd8\xff\xd9"
    meta = b"\0\0\0\0"
    raw = bytes((i * 7) % 256 for i in range(280))
    joff = 108
    moff = joff + len(jpeg)
    roff = moff + len(meta)
    for pos, v in zip((84, 88, 92, 96, 100, 104),
                      (joff, len(jpeg), moff, len(meta), roff, len(raw))):
        h[pos:pos+4] = struct.pack(">I", v)
    return bytes(h) + jpeg + meta + raw


def cr3_raw():
    def box(name, body):
        return struct.pack(">I", len(body) + 8) + name.encode() + body
    return (box("ftyp", b"crx \0\0\0\x01crx isom") +
            box("moov", box("free", b"12345678")) +
            box("mdat", bytes((i * 9) % 256 for i in range(700))))


def invoke(exe, source, root, label, formats=ALL, low_stack=False):
    folder = root / label
    for kind in ALL:
        (folder / kind).mkdir(parents=True, exist_ok=True)
    before = None
    if low_stack and sys.platform != "win32":
        import resource

        def small_stack():
            resource.setrlimit(resource.RLIMIT_STACK, (256 * 1024, 256 * 1024))
        before = small_stack
    result = subprocess.run(
        [str(exe), str(source), str(folder / "origin"),
         str(folder / "input.raw.txt"), str(folder / "NEF" / "repair"), *formats],
        text=True, capture_output=True, check=True, preexec_fn=before,
    )
    originals, repairs = [], []
    for line in result.stdout.splitlines():
        values = line.split()
        if values[0] == "original":
            originals.append((pathlib.Path(values[1]), values[2], values[3], int(values[4])))
        if values[0] == "repaired":
            repairs.append((pathlib.Path(values[1]), values[2], values[3]))
    return originals, repairs


def main(exe, large=False, low_stack=False):
    fixtures = [
        ("NEF", tiff_raw("NEF")),
        ("CR2", tiff_raw("CR2")),
        ("ARW", tiff_raw("ARW")),
        ("RAF", raf_raw()),
        ("ORF", tiff_raw("ORF")),
        ("RW2", tiff_raw("RW2")),
        ("PEF", tiff_raw("PEF")),
        ("SRW", tiff_raw("SRW")),
        ("CR3", cr3_raw()),
    ]
    with tempfile.TemporaryDirectory(prefix="camera_raw_test_") as temp:
        root = pathlib.Path(temp)
        raw = root / "disk.bin"
        raw.write_bytes(b"unallocated\x00" + b"\xf1\xf2\xf3".join(v for _, v in fixtures))
        originals, repairs = invoke(exe, raw, root, "all")
        assert len(originals) == len(fixtures), originals
        for (path, kind, verdict, at), (expected_kind, data) in zip(originals, fixtures):
            assert kind == expected_kind, (kind, expected_kind)
            assert path.read_bytes() == data, (kind, path)
            assert ".export." in path.name and path.suffix.lower() == "." + kind.lower()
            assert verdict in ("STRUCTURE_OK", "CONTAINER_OK"), (kind, verdict)
        assert not repairs

        repeat, _ = invoke(exe, raw, root, "all")
        assert all(a[0] != b[0] and a[0].read_bytes() == b[0].read_bytes()
                   for a, b in zip(originals, repeat))
        only_nef, _ = invoke(exe, raw, root, "only_nef", ["NEF"])
        assert len(only_nef) == 1 and only_nef[0][1] == "NEF"

        damaged = root / "damaged.bin"
        broken = tiff_raw("NEF", damaged=True)
        truncated = tiff_raw("ARW")[:-23]
        damaged.write_bytes(b"\0\0\0" + broken + b"\x00" * 17 + truncated)
        partial, repaired = invoke(exe, damaged, root, "damaged")
        assert len(partial) == 2, partial
        assert partial[0][1:3] == ("NEF", "BAD_NEXT_IFD")
        assert partial[1][1:3] == ("ARW", "PARTIAL_RAW")
        assert partial[0][0].read_bytes() == broken
        assert partial[1][0].read_bytes() == truncated
        assert len(repaired) == 1 and repaired[0][1] in (
            "REPAIRED_STRUCTURE_ONLY", "REPAIRED")
        assert repaired[0][0].read_bytes() == tiff_raw("NEF")

        # Another common IFD corruption: NextIFD points back to itself.
        # The raw data are unchanged; only the cyclic trailing link is
        # eliminated in the newly validated recovered copy.
        cycle_source = root / "cyclic_ifd.bin"
        cycle_bytes = tiff_raw("CR2", cyclic_next=True)
        cycle_source.write_bytes(cycle_bytes)
        cycle_original, cycle_repaired = invoke(exe, cycle_source, root,
                                               "cyclic_cr2", ["CR2"])
        assert len(cycle_original) == 1 and cycle_original[0][0].read_bytes() == cycle_bytes
        assert cycle_original[0][2] == "BAD_NEXT_IFD"
        assert len(cycle_repaired) == 1 and cycle_repaired[0][2] == "ZERO_DANGLING_NEXT_IFD"
        assert cycle_repaired[0][0].read_bytes() == tiff_raw("CR2")

        # A truncated Fuji RAF has a preserved header, JPEG preview and
        # metadata, but its raw-data length still describes missing bytes.
        # Keep the damaged source exact and patch only the 32-bit length in
        # an additional version, without inventing any missing raw pixels.
        raf_source = root / "truncated_raf.bin"
        raf_broken = raf_raw()[:-31]
        raf_source.write_bytes(b"HEAD" + raf_broken)
        raf_originals, raf_repairs = invoke(exe, raf_source, root, "raf_length", ["RAF"])
        assert len(raf_originals) == 1, raf_originals
        assert raf_originals[0][0].read_bytes() == raf_broken
        assert raf_originals[0][2] == "BAD_RAF_RAW_LENGTH"
        assert len(raf_repairs) == 1, raf_repairs
        assert raf_repairs[0][1] in ("REPAIRED_STRUCTURE_ONLY", "REPAIRED")
        assert raf_repairs[0][2] == "TRIM_RAF_LENGTH_TO_SURVIVING_DATA"
        expected_raf = bytearray(raf_broken)
        struct.pack_into(">I", expected_raf, 104, len(raf_broken) -
                         struct.unpack_from(">I", raf_broken, 100)[0])
        assert raf_repairs[0][0].read_bytes() == bytes(expected_raf)

        # A second run creates its own copy instead of overwriting.
        raf_again, repaired_again = invoke(exe, raf_source, root, "raf_length", ["RAF"])
        assert raf_again[0][0] != raf_originals[0][0]
        assert repaired_again[0][0] != raf_repairs[0][0]
        assert repaired_again[0][0].read_bytes() == bytes(expected_raf)

        false_data = root / "plain_or_dng.bin"
        false_data.write_bytes(tiff_raw("NEF", plain=True) +
                               tiff_raw("NEF", dng=True))
        false_positives, _ = invoke(exe, false_data, root, "not_raw")
        # The vendor-specific Nikon Compression tag identifies NEF even when
        # its PhotometricInterpretation is not CFA; DNG stays with DNG scanner.
        assert len(false_positives) == 1, false_positives

        panasonic = root / "panasonic.bin"
        panasonic.write_bytes(tiff_raw("RW2", rw2_alternate=True))
        rw2, _ = invoke(exe, panasonic, root, "rw2_offset", ["RW2"])
        assert len(rw2) == 1 and rw2[0][0].read_bytes() == panasonic.read_bytes()

        malformed = root / "malformed.bin"
        malformed.write_bytes(
            b"\x00" * 47 + b"II*\0\xff\xff\xff\xff" +
            b"\x11" * 35 + b"FUJIFILMCCD-RAW " + b"\x00" * 108 +
            b"\0\0\0\x18ftypcrx \0\0\0\x01crx isom" + b"\x00" * 70
        )
        rejected, _ = invoke(exe, malformed, root, "malformed")
        assert not rejected, rejected

        boundary = root / "boundary.bin"
        boundary.write_bytes(b"\0" * (1024 * 1024 - 6) + fixtures[0][1])
        crossing, _ = invoke(exe, boundary, root, "boundary")
        assert len(crossing) == 1 and crossing[0][0].read_bytes() == fixtures[0][1]

        # R3.1: exact CR3 boundaries with printable garbage, concatenated
        # containers, valid vendor boxes and genuinely truncated media.
        def crbox(name, data):
            return struct.pack(">I",len(data)+8)+name+data
        body=cr3_raw()+crbox(b"free",b"padding"*10)
        other=cr3_raw()
        tail=b"TAIL"*7
        gap=b"GAP"*11
        unknown=crbox(b"zzzz",b"valid vendor extension")
        cases=[
            ("printable_tail",body+tail,[(0,body,"CONTAINER_OK")]),
            ("adjacent",body+other,[(0,body,"CONTAINER_OK"),(len(body),other,"CONTAINER_OK")]),
            ("gap",body+gap+other+tail,[(0,body,"CONTAINER_OK"),(len(body)+len(gap),other,"CONTAINER_OK")]),
            ("unknown_complete_box",body+unknown+tail,[(0,body+unknown,"CONTAINER_OK")]),
            ("truncated_mdat",other[:-31],[(0,other[:-31],"PARTIAL_RAW")]),
            ("truncated_known_tail",body+struct.pack(">I",100)+b"uuid"+b"\x97"*12,
                [(0,body+struct.pack(">I",100)+b"uuid"+b"\x97"*12,"PARTIAL_RAW")]),
            ("truncated_unknown_tail",body+struct.pack(">I",100)+b"zzzz"+b"\x97"*12,
                [(0,body+struct.pack(">I",100)+b"zzzz"+b"\x97"*12,"PARTIAL_RAW")]),
            ("truncated_unknown_extended",body+struct.pack(">I4sQ",1,b"zzzz",200)+b"\x97"*12,
                [(0,body+struct.pack(">I4sQ",1,b"zzzz",200)+b"\x97"*12,"PARTIAL_RAW")]),
        ]
        for name,data,expected in cases:
            path=root/("cr3_"+name+".bin")
            path.write_bytes(data)
            actual,_=invoke(exe,path,root,"cr3_"+name,["CR3"])
            assert [(at,p.read_bytes(),verdict) for p,kind,verdict,at in actual]==expected,(name,actual)
        print("CR3 exact boundaries: 8 targeted cases passed")

        if low_stack and sys.platform != "win32":
            small, _ = invoke(exe, raw, root, "small_stack", low_stack=True)
            assert [p.read_bytes() for p, _, _, _ in small] == [d for _, d in fixtures]
            print("Camera RAW 256 KiB worker stack: passed")

        print("Camera RAW: 9 exact originals, selective, partial, repair, no overwrite and fake DNG rejection passed")
        if large:
            sparse = root / "after_4GiB.bin"
            with sparse.open("wb") as f:
                f.seek((4 << 30) + 4096)
                f.write(fixtures[1][1])
            big, _ = invoke(exe, sparse, root, "big", ["CR2"])
            assert len(big) == 1 and big[0][0].read_bytes() == fixtures[1][1]
            assert big[0][3] == (4 << 30) + 4096
            print("Camera RAW after 4 GiB: exact CR2 and 64-bit offset passed")


if __name__ == "__main__":
    main(sys.argv[1], "--large" in sys.argv[2:], "--low-stack" in sys.argv[2:])
