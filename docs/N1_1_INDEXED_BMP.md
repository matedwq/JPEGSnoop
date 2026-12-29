# N1.1 · Windows and OS/2 BMP in 1.8.6.9.2

The development identity is 1.8.6.9.2 (numeric PE fields 1.8.6.902). Release selection and the
[owner checks for the earlier RC](OWNER_DPI_CHECK_RU.md) remain separate.

## Scope

The existing Batch verifier can now obtain complete native pixel evidence for
indexed, direct-color and compressed BMP files. The carver,
repair decisions, both JPEG recovery engines and the selection of the original
verifier on incomplete native evidence are unchanged. The test executable is
excluded from the statically linked Win32 GUI build.

| DIB bytes | Header | Pixel layouts | Row order |
| --- | --- | --- | --- |
| 12 | BITMAPCOREHEADER | Full 1/4/8-bit RGBTRIPLE palette or BGR24 | Bottom up |
| 16 | Short OS/2 2.x | Full 1/4/8-bit RGBQUAD palette, RGB555, BGR24, BGRX32 | Bottom up |
| 40, 52, 56, 108, 124 | Windows INFO, V2, V3, V4, V5 | 1/4/8-bit RGBQUAD palette, RGB555, BGR24, BGRX32, masks, RLE4/8 | Either for raw rows, bottom up for RLE |
| 64 | OS/2 2.x | Same raw rows as short OS/2, explicit palette count, RLE4/8/24, Huffman 1D | Bottom up |

The file verifier expects a BM file header. Batch continues to carve only
the original 12 and 40–124 byte DIB range. Short OS/2 inputs exercise the
file service only. A bare DIB or a BA array has no new extraction route.
Unrecognized header lengths and unsupported compression/depth combinations
defer even when some fields resemble a Windows header.

Read only fields present in the DIB. CORE dimensions are unsigned 16-bit
values. CORE and short OS/2 have no compression, image size or color count
fields. OS/2 cbSize may equal the file header plus the DIB exactly when
the independently bounded pixel stream reaches the end of the input.
This alternative does not apply to Windows INFO and later headers.
Only the OS/2 metric units, default recording order and RGB encoding are
supported. Reject nonzero reserved layout fields and unknown rendering modes.

Zero biClrUsed selects the full table. A positive count may shorten the table.
The table must fit between the header and bfOffBits. A gap adds no colors.
The first pixel occupies the high bit or high nibble. Each uncompressed row starts
on its next four-byte stride. The decoder ignores unused bits, padding and
the reserved palette byte. Output is top-down BGRA with opaque alpha.

The [N0.2 coverage contract](N0_2_VALIDATION_CONTRACT.md) still applies.
Check the input and raster budgets before allocation. A missing entry used
by a pixel, overlapping table or truncated raster fails validation. An absent
implicit palette retains its historical unsupported verdict. Conflicting
file or raster lengths, embedded or linked V5 profiles and unsupported variants defer
to the original verifier. A zero biSizeImage is legal for BI_RGB. Trailing
bytes preclude complete coverage even when bfSize includes them.
Only complete evidence suppresses the original verification call.

## RLE4, RLE8 and OS/2 RLE24

Accept BI_RLE4 (2) with 4-bit indices and BI_RLE8 (1) with 8-bit indices.
Require positive height and a nonzero biSizeImage within the supplied input
and bfSize. Only this compressed slice is available to the command reader.
A marker in a following file cannot finish the stream.

The cursor starts at the lower left. Encoded runs repeat a byte or alternate
the high and low nibbles. Absolute runs count pixels and their packed payload
is padded to an even byte length. Each packet starts with its own high nibble.
Only used indices are checked. EOL advances to the next row and DELTA moves
relative to the current position. Skipped pixels use palette entry zero, even
when that color is neither black nor transparent. Each command consumes at
least two bytes and forward movement writes each output pixel at most once.

Require EOB and at least one explicit pixel. EOB may replace the final EOL
when the final row contains pixel data. Empty streams with only control
commands, early endings, top-down RLE and unspecified compressed sizes defer
to the original verifier. Invalid indices, truncated commands, missing EOB,
overlong runs and out-of-bounds moves fail validation. Bytes beyond EOB keep
a decoded raster at partial coverage even inside biSizeImage. All incomplete
results call the original verifier exactly once.

OS/2 compression 4 with 24-bit pixels uses the same cursor and escapes.
An encoded packet repeats a BGR triple. Absolute packets store one triple
per pixel followed by one pad byte for odd lengths. Skipped pixels are
opaque black. The Windows embedded JPEG interpretation is never used here.

## OS/2 Huffman 1D

For a 64-byte DIB, compression 3 at one bit per pixel identifies a CCITT
T.4 one-dimensional stream. Require two real RGBQUAD entries, a nonzero
bounded size and a width no greater than 262144. The existing native
CCITT reader checks MSB-first runs and EOLs. Require the six-EOL return
to control marker and zero padding to the next byte boundary. Expand the
tightly packed index rows with the supplied palette in bottom-up order.
Windows masks at the same compression value remain a separate layout.

## Direct color

For 16-bit BI_RGB, expand the low 15 bits as RGB555 and ignore bit 15.
BI_BITFIELDS (3) and BI_ALPHABITFIELDS (6) support 16- and 32-bit pixels.
For uncompressed BGR24 and BGRX32, emit alpha 255. Ignore the high byte
of a 32-bit pixel and the row padding. Require the complete four-byte stride,
including the last row. The frozen upstream implementation handles DIBs
of at least 40 bytes after the same preflight as the short headers. Bound
the covered extent by the raster end even if bfSize includes a suffix.

| DIB size | Channel masks |
| --- | --- |
| 40 | Three DWORDs after the DIB for compression 3, four for compression 6 |
| 52 | Three embedded RGB masks. Compression 6 lacks an alpha slot here |
| 56, 108, 124 | Embedded RGBA. Alpha is optional for compression 3 |

RGB masks must be present. Compression 6 requires a nonzero alpha mask.
Each present mask must be contiguous, fit the pixel word and share no bits
with any other channel. Unused bits, gaps before the raster and row padding
have no effect. A declared display palette must fit after the masks. Missing
alpha yields 255. Scale each supplied component to the nearest 8-bit value
using a 64-bit intermediate. Preserve straight alpha, including zero, without
changing the color components. Reject invalid masks before pixel allocation.

## Source and license

[Classic-Photo-Viewer-UI, src/bmp.cpp](https://github.com/matedwq/Classic-Photo-Viewer-UI/blob/d9b94a5743e81dd2880972b34c77945a0919f4ddc10cf23a8c25751b2654c06a/src/bmp.cpp)
informed the palette expansion in [IndexedBmp.h](../source/native_codecs/IndexedBmp.h),
channel scaling in [BitfieldBmp.h](../source/native_codecs/BitfieldBmp.h),
command semantics in [RleBmp.h](../source/native_codecs/RleBmp.h) and
short-header traversal in [Os2Bmp.h](../source/native_codecs/Os2Bmp.h).
The [MIT notice](../source/native_codecs/LICENSE)
is retained, copyright 2026 matedwq. The local adaptation requires explicit
source colors for every pixel and omits display recovery heuristics.
The original 24/32-bit upstream decoder and its provenance stay frozen.
The [CCITT reader](../source/native_codecs/upstream/tiff_fax.cpp) is also
unchanged. Admission checks pin the adapter and all four local headers by SHA-256.
The component suites require a fresh run for the current revision.

## Reproduce the checks

Run from a full checkout with Python 3.13, Pillow 11.3.0, CMake, Ninja and
a C++23 compiler. Use fresh output directories. For a portable build run

```sh
python tests/NativeCodecRevisionPreflight.py --out _evidence/guards.json
python tests/P51NativeCodecs.py --current-codec-revision --arch x64 --scalar --out _p51
python tests/P51NativeCodecs.py --current-codec-revision --verify _p51/report.json
cmake -G Ninja -S source/native_runtime -B _build -DCMAKE_BUILD_TYPE=Release -DJPEGSNOOP_CODEC_AVX2=OFF
cmake --build _build --target N11IndexedBmpTest
python tests/N11IndexedBmp.py run --build _build --lane portable --out _evidence
```

The [N1.1 workflow](../.github/workflows/n11-indexed-bmp.yml) instruments the
portable build with ASan and UBSan. Each Windows lane builds the product,
checks PE identity and imports, and runs the actual application service.
Expected pixels are derived before packing. Pillow independently checks the
12 original samples and six complete indexed Batch inputs. The direct-color
oracle reads labelled bit strings, independently of native shifts. It covers
every 16-bit word for RGB555, RGB565, ARGB1555 and ARGB4444, channel order,
gaps, wide and one-bit fields, straight alpha and both row directions.
RLE fixtures supply expected index rows separately from their packet streams.
They exercise encoded lengths 1–255 and absolute lengths 3–255 at both depths,
short lines, relative moves, word padding and unused nibbles. Test truncated
command streams directly as well as through the complete BMP file service.
Check BGR byte order and row directions from original coordinates, including
all four padding lengths, 65535-wide and 65535-tall CORE rasters. Check RLE24
against explicit colors and Huffman streams against manually specified T.4
codes and independent bit rows.

Compare every output byte of the local expanders, both production digests,
all small fixture prefixes, exact and one-byte-short budgets, and fallback
counts. Retain the 175 [indexed inputs](https://github.com/matedwq/JPEGSnoop/actions/runs/52226437156)
and 350 [BITFIELDS inputs](https://github.com/matedwq/JPEGSnoop/actions/runs/52247575008)
as well as all 508 [RLE inputs](https://github.com/matedwq/JPEGSnoop/actions/runs/52278311279).
Check the 168, 346 and 506 unchanged results respectively against those runs.
Only core12-bgr24 and unsupported-header (OS/2 64-byte indexed BMP) change
from the RLE run. Require full evidence on all twelve original samples.
The expanded corpus has 989 cases and 124850 truncated file prefixes.

For Windows Batch, embed two copies of each of 49 images. With repair on,
require 62 complete native calls, 26 malformed inputs, eight partial results
and two unsupported layouts. Require exactly 36 original verifier calls.
With repair off, require zero verification requests. Compare the 98 exports and all per-input
reports in each mode against the
frozen product built from a3b71686340c479512bf4e1a47ba5fc873fcc6d7.
The independent job regenerates the fixtures and compares native evidence
across the scalar, AMD64 and ARM64 runs. The existing application integration
workflow independently covers recovery, Stop at 128 workers and the 5%
performance gate.

## Remaining work

The [GIF frame checks](N1_1_GIF.md) retain all 989 DIB observations.
N1.1 also covers [PNG](N1_1_PNG.md) and [APNG](N1_1_APNG.md).
Native JPEG work follows in N1.2.
Profile interpretation, other color models and embedded JPEG/PNG payloads
are outside the qualified BMP raster matrix.
Keep external decoders until the [roadmap](FULL_NATIVE_ROADMAP.md) coverage
and release gates are satisfied.
