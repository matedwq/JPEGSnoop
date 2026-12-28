# N1.1 · Indexed, RGB555 and BITFIELDS BMP in 1.8.6.9.2

The development
identity is 1.8.6.9.2 (numeric PE fields 1.8.6.902). Release selection and the
[owner checks for the earlier RC](OWNER_DPI_CHECK_RU.md) remain separate.

## Scope

The existing Batch verifier can now obtain complete native pixel evidence for
uncompressed indexed BMP files with 1, 4 or 8 bits per pixel, RGB555 and
16/32-bit images with explicit channel masks. The carver,
repair decisions, both JPEG recovery engines and the selection of the original
verifier on incomplete native evidence are unchanged. The test executable is
excluded from the statically linked Win32 GUI build.

| DIB size in bytes | Palette and orientation |
| --- | --- |
| 12 | Full RGBTRIPLE table, bottom up |
| 40, 52, 56, 108, 124 | RGBQUAD table, either orientation, BI_RGB only |

Zero biClrUsed selects the full table. A positive count may shorten the table.
The table must fit between the header and bfOffBits. A gap adds no colors.
The first pixel occupies the high bit or high nibble. Each input row starts
on its next four-byte stride. The decoder ignores unused bits, padding and
the reserved palette byte. Output is top-down BGRA with opaque alpha.

The [N0.2 coverage contract](N0_2_VALIDATION_CONTRACT.md) still applies.
Check the input and raster budgets before allocation. A missing entry used
by a pixel, overlapping table or truncated raster fails validation. An absent
implicit palette retains its historical unsupported verdict. Conflicting
file or raster lengths, embedded V5 profiles and unsupported variants defer
to the original verifier. A zero biSizeImage is legal for BI_RGB. Trailing
bytes preclude complete coverage even when bfSize includes them.
Only complete evidence suppresses the original verification call.

## Direct color

For 16-bit BI_RGB, expand the low 15 bits as RGB555 and ignore bit 15.
BI_BITFIELDS (3) and BI_ALPHABITFIELDS (6) support 16- and 32-bit pixels.
BI_RGB with 24/32 bits continues to use the frozen upstream implementation.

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
informed the palette expansion in [IndexedBmp.h](../source/native_codecs/IndexedBmp.h)
and the channel validation and scaling in [BitfieldBmp.h](../source/native_codecs/BitfieldBmp.h).
The [MIT notice](../source/native_codecs/LICENSE)
is retained, copyright 2026 matedwq. The local adaptation requires explicit
source colors for every pixel and omits display recovery heuristics.
The original 24/32-bit upstream decoder and its provenance stay frozen.
Admission checks pin the revised adapter and both local headers by SHA-256.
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
Compare every raster byte of the two local expanders, both production digests,
all small fixture prefixes, exact and one-byte-short budgets, and fallback
counts. Retain the identities of all 175 inputs of the previous
[qualification](https://github.com/matedwq/JPEGSnoop/actions/runs/52226437156)
and the complete results of all 172 unaffected cases. In the 12-sample set,
rgb16-555, bitfields16-565 and bitfields32 now join the six supported samples.
RLE4, RLE8 and CORE 24-bit still defer.

For Windows Batch, embed two copies of each of 20 images. With repair on,
require 28 complete native calls and 12 invalid-index or invalid-mask failures
followed by the original verifier. With repair off, require zero verification requests.
Compare the 40 exports and all per-input reports in each mode against the
frozen product built from a3b71686340c479512bf4e1a47ba5fc873fcc6d7.
The independent job regenerates the fixtures and compares native evidence
across the scalar, AMD64 and ARM64 runs. The existing application integration
workflow independently covers recovery, Stop at 128 workers and the 5%
performance gate.

## Remaining work

Continue with RLE4/RLE8 and other admitted DIB variants.
GIF, PNG and APNG remain in N1.1. Native JPEG work follows in N1.2.
Keep external decoders until the [roadmap](FULL_NATIVE_ROADMAP.md) coverage
and release gates are satisfied.
