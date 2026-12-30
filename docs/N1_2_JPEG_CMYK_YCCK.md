# N1.2 · Native CMYK and YCCK JPEG in 1.8.6.9.2

## Scope

[`codecs::decode_cmyk_jpeg`](../source/native_codecs/CmykJpeg.h) accepts
immutable four-component, 8-bit Huffman JPEG streams. It covers baseline
sequential (SOF0), extended sequential (SOF1) and progressive (SOF2).
The result contains the shared validator evidence. A complete document
also returns the scan count and one top-down opaque BGRA8 raster.
Structure-only requests, partial coverage, unsupported profiles, limits
and failed decodes return zero scans and an empty buffer. The specialized
[Baseline](N1_2_JPEG_BASELINE.md) and [Progressive](N1_2_JPEG_PROGRESSIVE.md)
entry points keep their one- and three-component contracts.

The pinned Classic-Photo-Viewer-UI implementation already decoded four
planes. Its original source, MIT license, updated patch and hashes remain
available for review. This step fixes color interpretation, SOF1 validation
and error reporting and exposes the resulting pixels to callers.

## Color interpretation

| Signal | Meaning | RGB conversion |
| --- | --- | --- |
| No Adobe APP14 and frame IDs C, M, Y, K in that order | Straight ink amounts | Multiply each complemented ink by complemented K |
| Adobe APP14 transform 0 | Inverted Adobe CMYK | Multiply each stored color channel by stored K |
| Adobe APP14 transform 2 | Adobe YCCK | Convert YCbCr to CMY, complement those ink values and multiply by stored K |

Products are divided by 255 and rounded to nearest. The YCCK path uses
16.16 weights for the libjpeg YCbCr conversion. Add both green chroma
terms before rounding, then clamp to 0 through 255. This fixes one-level
differences in green, including half steps. K never becomes alpha.
This is device-color conversion without ICC color management.
TIFF Separated keeps its own straight-ink interpretation.

A recognizable truncated Adobe header or contradictory transform values
are malformed. Repeated consistent declarations are allowed. A first
Adobe declaration after the first scan, an unknown transform or unlabeled
four-plane data without a recognized layout is outside this profile.
Other application segments retain their existing handling. The decoder
checks four-component SOF1 table precision, component order, signed 11-bit
DC predictors and the ten-block interleaved MCU limit. Separate scans
contain one block per MCU. SOF1 still permits Huffman destinations 2 and 3.
Input, combined memory and scan limits stay in effect.

## Independent verification

The [workflow](../.github/workflows/n11-indexed-bmp.yml) retains every
previous raster suite and pins the full Progressive log from run
52568470818 alongside the Baseline log from 52525478843. Build
`N12JpegTest` under `source/native_runtime` to run the portable suite.

```sh
python tests/N12Cmyk.py run --build _build --lane portable --out _evidence/cmyk
```

- 329 inputs cover 239 complete images, 67 malformed inputs, 15 unsupported
  cases, five limits and three partial documents. Check 128,324 truncated
  prefixes, exact budgets and budgets one byte short.
- Compare all 2,489,238 pixels and 2,441 scan observations. The complete
  images comprise 37 straight CMYK, 50 Adobe CMYK and 152 YCCK streams,
  with 69 SOF0, 58 SOF1 and 112 SOF2 frames.
- The analytical fixtures use known coefficients, an independent direct
  inverse transform and centered interpolation. Include all AC positions
  on each plane, separate K, changing restart intervals, partial MCUs,
  component grouping and odd dimensions.
- Check 2,213,952 pixels in 67 streams directly with Pillow/libjpeg. Two
  1024 by 1024 images cover every pair of 8-bit C and K samples or Cb and
  Cr samples. Exactly representable AC4 patterns separate color rounding
  from differences between inverse transform implementations.
- A separate Linux replay decodes all 155,916 blocks with libjpeg,
  verifies the color model and component quantizers, and reconstructs
  each raster independently. Any warning or byte difference fails the
  check. The system library is only used by tests.

```sh
python tests/N12Cmyk.py cross _cross
g++ -std=c++23 -O2 -Wall -Wextra -Werror tests/N12ProgressiveCoefficients.cpp -ljpeg -o _coefficients
python tests/N12CmykReference.py _cross ./_coefficients
```

Each Windows Batch mode uses eight carriers with two distinct JPEG
streams each. The modern and legacy engines must each recover 16 files at
the exact offsets, matching reference names, sizes, hashes and report bytes.
Repair mode retains the established integrity checks. The separate
integration workflow keeps Stop at one and 128 workers, full replay and
both 5% performance limits. No new runtime dependency is added.

The [roadmap](FULL_NATIVE_ROADMAP.md) keeps the broader profile review,
preview integration and repair verification open. The existing WIC and
other external codec routes stay in place pending full coverage.
