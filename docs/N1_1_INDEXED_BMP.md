# N1.1 · Indexed BMP in 1.8.6.9.2

This is the first raster change after the 1.8.6.9.1 candidate. The development
identity is 1.8.6.9.2 (numeric PE fields 1.8.6.902). Release selection and the
[owner checks for the earlier RC](OWNER_DPI_CHECK_RU.md) remain separate.

## Scope

The existing Batch verifier can now obtain complete native pixel evidence for
uncompressed indexed BMP files with 1, 4 or 8 bits per pixel. The carver,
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

## Source and license

[Classic-Photo-Viewer-UI, src/bmp.cpp](https://github.com/matedwq/Classic-Photo-Viewer-UI/blob/d9b94a5743e81dd2880972b34c77945a0919f4ddc10cf23a8c25751b2654c06a/src/bmp.cpp)
informed the palette layout and packed row expansion in
[IndexedBmp.h](../source/native_codecs/IndexedBmp.h). The [MIT notice](../source/native_codecs/LICENSE)
is retained, copyright 2026 matedwq. The local adaptation requires explicit
source colors for every pixel and omits display recovery heuristics.
The original 24/32-bit upstream decoder and its provenance stay frozen.
Admission checks pin both the revised adapter and the new header by SHA-256.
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
12 original samples and six complete Batch inputs. Compare each indexed
raster byte, both production digests, all short-file prefixes, exact and
one-byte-short budgets, and fallback counts. In the 12-sample set, the three
new complete cases are palette1, palette4 and palette8. Six still defer.

For Windows Batch, embed two copies of each of nine images. With repair on,
require 12 complete native calls and six invalid-index failures followed by
the original verifier. With repair off, require zero verification requests.
Compare the 18 exports and all per-input reports in each mode against the
frozen product built from a3b71686340c479512bf4e1a47ba5fc873fcc6d7.
The independent job regenerates the fixtures and compares native evidence
across the scalar, AMD64 and ARM64 runs. The existing application integration
workflow independently covers recovery, Stop at 128 workers and the 5%
performance gate.

## Remaining work

Continue with RGB555 and BITFIELDS, RLE4/RLE8 and other admitted DIB variants.
GIF, PNG and APNG remain in N1.1. Native JPEG work follows in N1.2.
Keep external decoders until the [roadmap](FULL_NATIVE_ROADMAP.md) coverage
and release gates are satisfied.
