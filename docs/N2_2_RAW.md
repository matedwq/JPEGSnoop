# DNG and camera RAW, development 1.8.6.9.4

CameraIndex reads the same open RandomAccessReader as the native document.
Ranges are 64-bit, relative to the beginning of that input, with lengths in
bytes. The structural result always stops at STRUCTURE_ONLY. Each embedded
JPEG has a separate, bounded pixel proof. A successful thumbnail cannot
establish the correctness of a sensor stream.

The camera IFD profile includes classic TIFF and BigTIFF, both byte orders,
DNGVersion, Make, Model, orientation, NextIFD, SubIFD, Exif, GPS and
interoperability pointers, strips, tiles, the CR2 raw IFD, both ORF magic
values, Panasonic's alternate raw offset and inline JPEG tag. Each value
has a source span. MakerNote is opaque. Shared directories are indexed once
and cycles are rejected. RAF declares three independent ranges for JPEG,
metadata and raw data. CR3 accepts bounded 32-bit and extended boxes,
Canon metadata and preview UUIDs and singleton JPEG tracks with an stsz
size and stco/co64 location. A track sample must lie within an mdat payload.
Unsupported tracks, an open-ended box or a missing decoder are never a
sensor decode. Keep the original Windows RAW validation while accepted
sensor and preview profiles remain under review.

Use a 4096-byte read cache, 8 MiB cumulative index reads and caps of 512
directories, 32768 entries, 4096 edges, 65536 ranges and 8192 CR3 boxes.
JPEG previews are limited to 16 distinct attempts, 32 MiB per stream,
64 MiB of cumulative compressed input and 64 MiB per BGRA image. The image
service supplies the process-wide decode permit. The largest verified
preview by pixel area is shown in encoded orientation. The status bar
identifies its byte offset and length. Forensic images retain priority.
No preview writes to the original, alters analysis reports or creates an
MCU map. Batch output spans continue to use the established recovery parsers.

The full and indexed scanners used to miss MM RW2 and the II 0x5352 form of
ORF even though the IFD parser accepted both. The two scanners share the
header check now. The regression cases require both copies at their exact
offsets with both scanners. This fixes recall for these layouts.

## Reproduction

Build N22RawTest and run
`python tests/N22Raw.py run --build _build --lane portable --out _evidence/raw`
on the instrumented Linux build, and the corresponding x64 and ARM64 lanes
on Windows. Replay by running `python tests/N22Raw.py cross _cross`.

The 338 inputs include DNG, NEF, CR2, ARW, ORF, RW2, PEF, SRW, RAF and CR3.
187 structural successes cover 483 directories and 3014 metadata spans.
108 damaged structures, 26 policy exclusions, 16 unidentified TIFFs and one
open-ended CR3 stay distinct. Of 265 JPEG attempts, 213 decode completely.
Check 122540 displayed pixels on 134 documents against the independently
generated progressive raster or constant libjpeg thumbnail. Test a virtual
co64 sample beyond 4 GiB and short reads. Replay 322 exact exports per scan
method, including names, sizes, bytes and input preservation. Large-file
filesystem tests remain separate from this virtual-reader check.
